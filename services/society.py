"""Public civic records. Never store account data or diplomatic messages here."""
from flask import Blueprint, abort, request, session

from database import db
from game_time import DAY, calendar
from models import GameWorld, Player, State, Relation
from services.diplomacy import publish

society = Blueprint("society", __name__)


class Record(db.Model):
    __tablename__ = "civic_record"
    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.Integer, nullable=False, index=True)
    kind = db.Column(db.String(24), nullable=False, index=True)
    country = db.Column(db.Integer, index=True)
    body = db.Column(db.Text, nullable=False)
    data = db.Column(db.JSON, nullable=False)


GROUPS = ["Рабочие", "Предприниматели", "Учёные", "Военные", "Фермеры", "Студенты", "Служащие"]
NEEDS = ["Жильё и заводы", "Низкие налоги и дороги", "Школы и технологии",
         "Оборона без потерь", "Запасы еды и дороги", "Школы и жильё", "Реформы и полная казна"]
PROJECTS = [("Зерновой резерв", "food", 45, "45 еды"),
            ("Общие мастерские", "goods", 30, "30 товаров"),
            ("Гражданские центры", "stability", 6, "6 стабильности")]
# Each option is (caption, treasury cost, food cost, stability, group deltas).
CASES = [
    ("После шторма сотни семей лишились жилья. Как распределить резерв?", [
        ("Открыть временные приюты", 300, 10, 4, [9,-3,0,0,-3,7,2]),
        ("Дать заказы местным мастерским", 180, 0, 1, [4,9,0,0,0,-4,1]),
        ("Сохранить резерв", 0, 0, -2, [-6,2,0,0,0,-5,4])]),
    ("Сельские школы теряют преподавателей. Чей проект поддержать?", [
        ("Стипендии для выпускников", 250, 0, 2, [0,-2,8,0,2,10,0]),
        ("Школьное питание", 0, 18, 3, [2,0,0,0,6,6,-3]),
        ("Отложить программу", 0, 0, -1, [0,2,-5,0,-3,-5,4])]),
    ("Предприятия просят продлить рабочий день ради срочных поставок.", [
        ("Оплатить дополнительные смены", 200, 0, 2, [8,6,0,2,0,0,-3]),
        ("Сохранить график", 0, 0, 0, [5,-6,0,-2,0,4,0]),
        ("Расширить смены без доплат", -150, 0, -3, [-10,7,0,3,0,-4,0])]),
    ("Региональная больница просит открыть отделение в отдалённом посёлке.", [
        ("Открыть отделение", 320, 0, 3, [5,-3,6,0,9,2,-2]),
        ("Отправлять выездные бригады", 110, 4, 1, [2,0,2,0,4,0,1]),
        ("Оставить всё в столице", 0, 0, -1, [0,4,0,0,-8,0,3])]),
    ("Студенты предлагают превратить пустующее здание в библиотеку.", [
        ("Открыть библиотеку", 180, 0, 2, [1,-2,7,0,0,10,0]),
        ("Сдать здание в аренду", -80, 0, 0, [0,5,-3,0,0,-5,2]),
        ("Разместить центр помощи", 70, 8, 2, [6,0,0,2,4,-3,0])]),
    ("Сильная засуха. Как помочь небольшим фермам?", [
        ("Выдать зерно из резерва", 0, 25, 3, [1,0,0,0,12,0,-3]),
        ("Оплатить полив", 260, 0, 2, [4,4,2,0,7,0,-1]),
        ("Не вмешиваться", 0, 0, -1, [-2,3,0,0,-9,0,2])]),
    ("Газета требует опубликовать расходы правительства.", [
        ("Открытый аудит", 150, 0, 3, [4,3,4,0,3,5,-4]),
        ("Обсуждение в парламенте", 50, 0, 1, [0,2,0,0,0,-2,4]),
        ("Оставить отчёт закрытым", 0, 0, -2, [-4,-3,-5,2,0,-6,3])])
]


def record(day, kind, state, body, **data):
    db.session.add(Record(day=day, kind=kind, country=state.id if state else None,
                          body=body, data=data))


def clamp(n):
    return min(100, max(0, n))


def opinion(s, decisions):
    base = 24 + s.stability // 2
    values = [5*s.housing + 3*s.factories - max(0,s.tax-20),
              20-s.tax + 3*s.roads, 6*s.schools + 2*len(s.tech)-8,
              s.forces//5 + s.forts*3 - min(20,s.losses//2)-6,
              min(10,s.food//15) + 2*s.roads-7, 5*s.schools + 3*s.housing-8,
              4*s.reforms + min(8,s.treasury//1000)-6]
    return [clamp(base + min(22,v) + sum(r.data["delta"][i] for r in decisions if r.country==s.id))
            for i,v in enumerate(values)]


def week_info(day):
    start = day//7*7
    rows = Record.query.filter(Record.day>=start, Record.day<=day,
                               Record.kind.in_(("vote","pledge","paid","platform"))).all()
    votes = [r.data["yes"] for r in rows if r.kind=="vote"]
    yes, no = sum(votes), len(votes)-sum(votes)
    accepted = day-start>=4 and yes>=2 and yes>no
    return rows, dict(yes=yes, no=no, accepted=accepted,
                      pledged=sum(r.kind=="pledge" for r in rows),
                      paid=sum(r.kind=="paid" for r in rows))


def daily(states, day):
    if day%7 not in (0,4):
        return
    rows, info = week_info(day-1)
    title, resource, amount, benefit = PROJECTS[((day-1)//7)%len(PROJECTS)]
    if day%7==4:
        result = "принят" if info["yes"]>=2 and info["yes"]>info["no"] else "отклонён"
        msg = f"Совет • {title} — проект {result}. За {info['yes']}, против {info['no']}."
        record(day,"motion",None,msg)
        publish(day*DAY,msg)
        return
    if info["accepted"]:
        paid = {r.country for r in rows if r.kind=="paid"}
        for s in states:
            if s.id in paid:
                record(day,"kept",s,f"{s.name} выполнила обязательство.")
            elif any(r.country==s.id and r.kind=="pledge" for r in rows):
                record(day,"broken",s,f"{s.name} пропустила обещанный взнос.")
            if len(paid)>=2:
                value = getattr(s,resource)+amount
                setattr(s,resource,clamp(value) if resource=="stability" else value)
        outcome = f"каждая страна получает {benefit}" if len(paid)>=2 else "не хватило взносов"
        msg = f"{title} • Взносов {len(paid)}, {outcome}."
        record(day,"project",None,msg)
        publish(day*DAY,msg)
    choices = Record.query.filter(Record.day>=day-7, Record.kind=="choice").all()
    for s in states:
        scores = opinion(s,choices)
        support = sum(scores)//7
        plan = next((r.data["plan"] for r in rows if r.country==s.id and r.kind=="platform"),None)
        if plan:
            won = support>=55
            bonus = {"food":("food",25,"25 еды"),"jobs":("goods",15,"15 товаров")}[plan]
            if won:
                setattr(s,bonus[0],getattr(s,bonus[0])+bonus[1])
            s.stability=clamp(s.stability+(2 if won else -2))
            result = "мандат получен, +2 стабильности и "+bonus[2] if won else "оппозиция победила, −2 стабильности"
            record(day,"election",s,f"{s.name} • Поддержка {support}%. {result}.")
    if day%28==0:
        msg = summary(day-28,day)
        record(day,"season",None,msg)
        publish(day*DAY,msg)


def summary(start,end):
    closing = Record.kind.in_(("kept","broken","election","project"))
    counts = dict(db.session.query(Record.kind,db.func.count(Record.id)).filter(
        db.or_(db.and_(closing,Record.day>start,Record.day<=end),
               db.and_(~closing,Record.day>=start,Record.day<end))).group_by(Record.kind).all())
    return (f"АРГО • За дни {start+1}–{end} страны приняли {counts.get('choice',0)} решений. "
            f"Помощь отправляли {counts.get('aid',0)} раз, войну объявляли {counts.get('war',0)} раз. "
            f"Выполнено обещаний {counts.get('kept',0)}, пропущено {counts.get('broken',0)}. "
            f"Выборов состоялось {counts.get('election',0)}.")


def owner():
    pid=session.get("player_id")
    p=db.session.get(Player,pid) if pid else None
    return State.query.filter_by(player_id=pid).first() if p and not p.banned else None


@society.post("/society")
def act():
    from core.game_engine import tick
    data=request.get_json()
    if not isinstance(data,dict) or set(data)!={"day","kind","value"} or type(data["day"])!=int or not all(
            isinstance(data[k],str) for k in ("kind","value")):
        abort(400)
    kind,value=data["kind"],data["value"]
    def command(world):
        s=owner()
        if not s:
            abort(403)
        d=world.game_us//DAY
        if world.paused or data["day"]!=d:
            abort(409)
        rows,info=week_info(d)
        if any(r.kind==kind and r.country==s.id for r in rows):
            abort(409)
        details={}
        if kind=="choice" and value in ("0","1","2"):
            if Record.query.filter_by(day=d,kind=kind,country=s.id).first():
                abort(409)
            label,cost,food,change,delta=CASES[d%len(CASES)][1][int(value)]
            if s.treasury<cost or s.food<food:
                abort(409)
            s.treasury-=cost
            s.food-=food
            s.stability=clamp(s.stability+change)
            details=dict(delta=delta)
            label+=f" · казна {-cost:+}, еда {-food:+}, стабильность {change:+}"
        elif kind=="vote" and d%7<4 and value in ("yes","no"):
            details=dict(yes=value=="yes")
            label="за проект" if value=="yes" else "против проекта"
        elif kind=="pledge" and d%7<4 and value=="yes":
            label="обещан взнос 300"
        elif kind=="paid" and value=="yes" and info["accepted"] and s.treasury>=300 and any(
                r.country==s.id and r.kind=="pledge" for r in rows):
            s.treasury-=300
            label="внесено 300 в общий проект"
        elif kind=="platform" and value in ("food","jobs"):
            details=dict(plan=value)
            label="выборы • программа "+("Продовольствие" if value=="food" else "Рабочие места")
        else:
            abort(409)
        record(d,kind,s,s.name+" · "+label,**details)
    tick(command)
    return {"ok":True}


@society.get("/society")
def report():
    world=db.session.get(GameWorld,1)
    d=world.game_us//DAY
    s=owner()
    rows,info=week_info(d)
    states=State.query.filter(State.region.is_not(None)).all()
    decisions=Record.query.filter(Record.day>=d//7*7,Record.kind=="choice").all()
    question,options=CASES[d%len(CASES)]
    title,_,_,benefit=PROJECTS[d//7%len(PROJECTS)]
    own=[r.kind for r in rows if s and r.country==s.id]
    if any(r.day==d and s and r.country==s.id for r in decisions):
        own.append("choice")
    reputation={a.id:[0,0,0] for a in states}
    for cid,k,count in db.session.query(Record.country,Record.kind,db.func.count(Record.id)).filter(
            Record.kind.in_(("kept","broken","aid"))).group_by(Record.country,Record.kind):
        if cid in reputation:
            reputation[cid][["kept","broken","aid"].index(k)]=count
    table=[dict(name=a.name,region=a.region,trust=sum(opinion(a,decisions))//7,rep=reputation[a.id]) for a in states]
    relations=Relation.query.all()
    wealth=sorted(max(0,a.treasury) for a in states)
    gini=round(100*sum((2*i+1-len(wealth))*x for i,x in enumerate(wealth))/
               max(1,len(wealth)*sum(wealth)))
    previous=[r.body for r in Record.query.filter_by(kind="season").order_by(Record.id.desc()).limit(6)]
    headlines=[r.body for r in Record.query.filter(Record.kind.in_(
        ("motion","project","election","aid","war","accept","season","reset"))).order_by(Record.id.desc()).limit(5)]
    from services.control import rules
    population = [dict(day=row["day"], **row["demography"]) for row in s.ledger[-7:]
                  if "demography" in row] if s else []
    return dict(demography=population,living=rules().living,gini=gini,headlines=headlines,previous=previous,day=d,paused=world.paused,own=own,info=info,question=question,options=options,
                groups=GROUPS,needs=NEEDS,ratings=opinion(s,decisions) if s else [],
                project=title,benefit=benefit,table=table,
                stats=[len(states),sum(r.status=="alliance" for r in relations),
                       sum(r.status=="war" for r in relations),sum(v[2] for v in reputation.values())],
                season=summary(d//28*28,d+1),deadline=calendar((d//7*7+(4 if d%7<4 else 7))*DAY))


@society.get("/history")
def history():
    day=request.args.get("day",type=int)
    current=db.session.get(GameWorld,1).game_us//DAY
    q=Record.query.filter(Record.day<=max(0,min(current,day if day is not None else current)))
    before=request.args.get("before",type=int)
    if before is not None:
        q=q.filter(Record.id<max(0,min(before,2**63-1)))
    rows=q.order_by(Record.id.desc()).limit(60).all()
    regions=dict(db.session.query(State.id, State.region).all())
    return dict(items=[dict(id=r.id,day=r.day,kind=r.kind,text=r.body,region=regions.get(r.country)) for r in rows])
