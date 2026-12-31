"""WORLD 2027. Persistent real-time programme, independent of simulation speed."""
import random
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from flask import current_app
from database import db
from models import State


class Festival(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    data = db.Column(db.JSON, nullable=False)


def ranking(d):
    from models import Relation
    if "finalRanking" in d:
        return d["finalRanking"]
    ids=[int(k) for k in d["people"]]
    partners={i:0 for i in ids}
    for r in Relation.query.filter(Relation.left.in_(ids),Relation.right.in_(ids),
                                   Relation.status.in_(("alliance","pact","pledge"))):
        points=10 if r.status=="alliance" else 5
        partners[r.left]+=points
        partners[r.right]+=points
    rows=[]
    for s in State.query.filter(State.id.in_(ids)):
        k=str(s.id)
        record=d["people"][k].get("influence",{})
        economy=4*s.factories+2*(s.roads+s.industry)+max(0,s.treasury-10000)//1000
        diplomacy=sum(len(record.get(kind,[])) for kind in ("aid","peace"))*5
        points=[economy,diplomacy,5*sum(s.tech.values()),partners[s.id],10*len(record.get("victory",[]))]
        parts=[min(20,int(p)) for p in points]
        rows.append(dict(id=k,name=s.name,parts=parts,total=sum(parts)))
    rows.sort(key=lambda r:(-r["total"],r["name"]))
    for i,r in enumerate(rows):
        r["place"]=i+1 if not i or rows[i-1]["total"]!=r["total"] else rows[i-1]["place"]
    return rows


def credit(d,actor,other,kind):
    p=d["people"].get(str(actor.id))
    if not p or str(other.id) not in d["people"]:
        return
    seen=p.setdefault("influence",{}).setdefault(kind,[])
    if other.id not in seen:
        seen.append(other.id)


def victory(winner,other):
    d=read()
    if d["enabled"] and "finalRanking" not in d:
        credit(d,winner,other,"victory")
        save(d)


MODES = ["Активная игра", "Свободное общение", "Праздничный перерыв",
         "Международный саммит", "Глобальное событие", "Финальная церемония"]
ROLES = ["Дипломат", "Журналист", "Организатор", "Загадочный гость", "Праздничный ведущий"]
GREET = "С Новым 2027 годом! Пусть между нашими странами всегда будет один шаг, а за этим столом всегда найдётся место для друзей."
TASKS = ["Обратитесь к миру от имени своей страны", "Придумайте смешной девиз",
         "Договоритесь с соседом об общей традиции", "Представьте зимний обычай страны",
         "Вместе назовите новый союз", "Предложите шуточный закон",
         "Угадайте, какой календарный месяц самый короткий",
         "Поздравьте все государства одним предложением", "Объясните символику своего флага",
         "Вместе решите загадку. Два отца и два сына поделили три мандарина поровну. Как?"]
MISSIONS = ["Заключите соглашение", "Отправьте подарок", "Поддержите общий проект",
            "Помогите другой стране", "Выступите с обращением", "Предложите девиз в комнате"]
TITLES = ["Лучший дипломат", "Главный миротворец", "Самый щедрый президент",
          "Главный генератор идей", "Самый креативный лидер", "Архитектор будущего",
          "Душа новогоднего саммита", "Хранитель праздничного настроения"]
PERKS = {25:"Золотая звезда",50:"Серебряный мост",75:"Северное сияние",100:"Мировая ёлка"}
TEMPLATES = []
for category, lines in [
    ("Дипломатия",[
        "Саммит президентов|Что объединит страны?|Общий парк|Общий оркестр",
        "Столица праздника|Выберите страну вечера|Голосовать|Воздержаться",
        "Праздничный фонд|На что направить общий фонд?|Библиотека|Каток",
        "Договор о сотрудничестве|С чего начать дружбу?|Обмен открытками|Общий фестиваль",
        "Девиз 2027|Какие слова напишем на площади?|Вместе теплее|С мечтой вперёд"]),
    ("Юмор",[
        "Дефицит мандаринов|Как спасти праздник?|Разделить поровну|Вырастить мандариновый лес",
        "Конвенция оливье|Что добавить в салат?|Яблоко|Ещё горошка",
        "Подарки пропали|Кто займётся поиском?|Снежные совы|Отряд снеговиков",
        "Битва девизов|Какой стиль выбираем?|В рифму|В трёх словах",
        "Нелепые законы|Что разрешить повсеместно?|Пижамы на саммите|Поющие светофоры",
        "АРГО перегрелся|Чем помочь?|Снежный вентилятор|Отпуск на льдине"]),
    ("Экономика",[
        "Зимняя ярмарка|Что откроем первым?|Пряничную|Мастерскую игрушек",
        "Добро без границ|Что передадим соседям?|Тёплые вещи|Книги",
        "Экономический подъём|Чему дать развитие?|Науке|Транспорту",
        "Большая стройка|Что построим вместе?|Обсерваторию|Мост"]),
    ("Вместе",[
        "Мировая ёлка|Чем украсим главную площадь?|Гирляндами|Звёздами",
        "Глобальный праздник|Как открыть вечер?|Общим приветствием|Парадом флагов",
        "Фонд подарков|Что положить в мешок?|Открытки|Сюрпризы",
        "Энергосовет|Кому в первую очередь вернуть свет?|Больницам|Жилым кварталам",
        "Капсула времени|Что оставим в будущем?|Мечту|Семейную традицию"]) ]:
    for line in lines:
        title,body,*options=line.split("|")
        TEMPLATES.append(dict(title=title,body=body,options=options,category=category))
TEMPLATES.extend(dict(title="В кругу друзей · "+str(i+1),body=t,options=[],category="В комнате")
                 for i,t in enumerate(TASKS))


for title,body,left,right,category in [
    ("Семейный архив","Как сохранить историю семьи?","Записать голоса","Собрать фотоальбом","Семья"),
    ("Мост поколений","Кто сегодня кого учит?","Младшие объясняют мем","Старшие показывают игру детства","Семья"),
    ("Первая традиция","Что стоит повторить через год?","Общее фото","Письмо в будущее","Семья"),
    ("Общий свет","Один жетон можно оставить своей столице или передать на общую иллюминацию. Решение откроет новые события.","Оставить жетон","Зажечь общий свет","Выбор"),
    ("Доверие","Если хотя бы половина проголосовавших доверится соседям, общая шкала получит 10%.","Довериться","Подождать","Выбор"),
    ("Свободное место","В поезде одно место. Кому его отдать?","Тому, кто ждал дольше","Тому, кому дальше ехать","Выбор"),
    ("Зимняя почта","Отправить виртуальный подарок случайному соседу? За каждый подарок сосед получит единицу товаров.","Пропустить","Отправить","Выбор"),
    ("Бюджет площади","Как поделить общий бюджет на украшения?","Всем поровну","Сначала маленьким столицам","Выбор")]:
    TEMPLATES.append(dict(title=title,body=body,options=[left,right],category=category))


def now():
    return current_app.config["CLOCK"]()/1000000


def target(offset):
    return datetime(2027,1,1,tzinfo=timezone(timedelta(minutes=offset))).timestamp()


def deadline(d):
    return d["target"] if current_app.config.get("REHEARSAL") else d["target"]-3600


def plan(d,t):
    start=deadline(d)-4*3600
    d.update(startAt=start if start>t else 0,planned=True)


def fresh():
    offset=int(datetime.now().astimezone().utcoffset().total_seconds()/60)
    return dict(enabled=False,mode=0,spirit=0,people={},news=[],history=[],queue=[],event=None,
                role=0,screen="auto",santa="off",pairs={},gifts={},offset=offset,target=target(offset),
                greeting=GREET,midnight=False,show=0,test=0,interval=25,remaining=1500,
                last=0,announcement="",sequence=0,unlocked=[],prior=False)


def read():
    row=db.session.get(Festival,1)
    d=deepcopy(row.data) if row else fresh()
    for person in d["people"].values():
        person.pop("mission",None)
        person.pop("done",None)
    return d


def save(d):
    d.pop("gridResult",None)
    row=db.session.get(Festival,1)
    if row:
        row.data=d
    else:
        db.session.add(Festival(id=1,data=d))


def say(d,text):
    d["news"].insert(0,dict(at=int(now()),text=text))
    del d["news"][300:]


def enroll(d,s,flag="✦",color="#efc979"):
    k=str(s.id)
    if k not in d["people"]:
        d["people"][k]=dict(name=s.name,flag=flag,color=color,stars=0,badges=[],
            acts={})
    return d["people"][k]


def reward(d,k,kind,amount=1):
    p=d["people"][k]
    p["stars"]+=amount
    p["acts"][kind]=p["acts"].get(kind,0)+1
    illuminate(d,amount*2)


def illuminate(d,points):
    d["spirit"]=min(100,d["spirit"]+points)
    for level,title in PERKS.items():
        if d["spirit"]>=level and level not in d["unlocked"]:
            d["unlocked"].append(level)
            say(d,"Открыта награда • "+title)
            for person in d["people"].values():
                person["badges"].append(title)
            d["queue"].append(dict(TEMPLATES[{25:11,50:14,75:16,100:15}[level]],minutes=8 if d.get("family") else 5))


def diplomacy(s,kind,text,partner):
    row=db.session.get(Festival,1)
    if not row or not row.data["enabled"] or row.data["mode"]==5:
        return
    d=deepcopy(row.data)
    enroll(d,s)
    if kind in ("aid","peace"):
        credit(d,s,partner,kind)
        if kind=="peace":
            credit(d,partner,s,kind)
    reward(d,str(s.id),"peace" if kind=="peace" else MISSIONS[0 if kind=="accept" else 3],2)
    say(d,text)
    save(d)


def finish(d):
    e=d["event"]
    if not e:
        return
    counts=[list(e["votes"].values()).count(i) for i in range(len(e["options"]))]
    if e["category"]=="Выбор" and sum(counts):
        extra=0
        if e["title"]=="Общий свет":
            extra=3*counts[1]
            for k,choice in e["votes"].items():
                if choice==0:
                    state=db.session.get(State,int(k))
                    if state:
                        state.goods+=1
        elif e["title"]=="Доверие" and counts[0]*2>=sum(counts):
            extra=10
        elif e["title"]=="Зимняя почта":
            for k,choice in e["votes"].items():
                others=[v for v in d["people"] if v!=k]
                if choice and others:
                    dest=db.session.get(State,int(random.choice(others)))
                    if dest:
                        dest.goods+=1
        if extra:
            illuminate(d,extra)
            say(d,"Совместное решение принято")
    if d.get("auto", True) and not current_app.config.get("REHEARSAL"):
        responses=sum(counts)+len(e["approved"])
        if not responses:
            d["remaining"]=max(d["remaining"],(d["interval"]+10)*60)
        elif responses>=max(2,len(d["people"])*.8):
            d["remaining"]=max(60,min(d["remaining"],max(1,d["interval"]-5)*60))
    if counts and max(counts):
        winner=", ".join(v for i,v in enumerate(e["options"]) if counts[i]==max(counts))
        say(d,e["title"]+" • Лидирует "+winner)
    else:
        say(d,"Завершено • "+e["title"])
    if d.get("family") and d.get("auto",True) and d["mode"] in (0,3,4):
        d["rounds"]=d.get("rounds",0)+1
        if d["rounds"]>=9:
            d["mode"]=1
            say(d,"Девять раундов завершены • в 23:00 объявим мирового лидера")
        else:
            d.update(mode=2,breakUntil=now()+60*d.get("rest",21))
            say(d,"Перерыв • телефоны можно отложить")
    e["status"]="Завершено"
    d["history"].insert(0,e)
    d["event"]=None


def start(d,item):
    d["sequence"]+=1
    e=dict(item,id=d["sequence"],votes={},approved=[],status="Идёт",left=item["minutes"]*60)
    if e["title"]=="Столица праздника":
        e["options"]=[p["name"] for p in d["people"].values()] or e["options"]
    d["event"]=e
    d["remaining"]=d["interval"]*60
    say(d,"Начинается • "+e["title"])


def midnight(d,t):
    if d["midnight"]:
        return
    d.update(midnight=True,show=t,test=0)
    for k,p in d["people"].items():
        p["badges"].append("Первопроходец 2027")
        if d["mode"]!=5:
            p["stars"]+=5
    say(d,d["greeting"])


def next_round(d):
    order=[30,33,31,34,5,36,32,35,15,37,0,19]
    item=d["queue"].pop(0) if d["queue"] else dict(TEMPLATES[order[d["sequence"]%len(order)]],minutes=8)
    start(d,item)


def begin(d,t):
    d.update(lobby=False,startAt=0,last=t,mode=0,quietUntil=0,remaining=d["interval"]*60,rounds=0,breakUntil=0)
    say(d,"Мировое лидерство • наберите больше всех очков влияния к 23:00")
    if not d["event"] and running(d,t):
        if d["queue"]:
            start(d,d["queue"].pop(0))
        elif d.get("auto",True):
            start(d,dict(TEMPLATES[30],minutes=8))


def running(d,t):
    return (d["enabled"] and "finalRanking" not in d and t<deadline(d) and not d.get("lobby") and d["mode"] in (0,3,4) and
            (d["midnight"] or t<d["target"]-(15 if current_app.config.get("REHEARSAL") else 600)) and not (d["show"] and t<d["show"]+35))


def sync(d,world,t):
    world.paused=d["prior"] if not d["enabled"] else not running(d,t)


def heartbeat(world,startup=False):
    row=db.session.get(Festival,1)
    if not row or not row.data["enabled"]:
        return
    d=deepcopy(row.data)
    t=now()
    if not current_app.config.get("REHEARSAL") and "finalRanking" not in d:
        for s in State.query.filter(State.region.is_not(None)):
            enroll(d,s)
    elapsed=0 if startup else max(0,t-d["last"])
    rehearsal=current_app.config.get("REHEARSAL")
    if d.get("lobby") and d.get("family") and not d.get("startAt") and "planned" not in d:
        plan(d,t)
    launched=bool(d.get("lobby") and d.get("startAt") and t>=d["startAt"])
    if launched:
        begin(d,t)
        elapsed=0
    if d.get("quietUntil",0)>0 and t>=d["quietUntil"]:
        d.update(mode=0,quietUntil=0)
        elapsed=0
        d["last"]=t
    if d.get("breakUntil") and t>=d["breakUntil"] and d["mode"]==2:
        d.update(mode=0,breakUntil=0,remaining=0)
        elapsed=0
        if running(d,t) and d.get("auto",True) and not d["event"]:
            next_round(d)
    if rehearsal and t>=d["target"]+60 and d["mode"]!=5:
        finish(d)
        d["mode"]=5
    if not d.get("lobby") and not d["midnight"] and t>=d["target"]:
        midnight(d,t)
    if not d.get("lobby") and t>=deadline(d) and "finalRanking" not in d:
        finish(d)
        d.update(mode=5,quietUntil=0,breakUntil=0)
        d["finalRanking"]=ranking(d)
        winners=[r["name"] for r in d["finalRanking"] if r["place"]==1]
        if winners:
            say(d,"Мировое лидерство • "+", ".join(winners))
    if running(d,t) and not startup:
        if d.get("auto",True) and (d.get("family") or not d["midnight"]):
            d["remaining"]=max(0,d["remaining"]-elapsed)
        if d["event"]:
            event=d["event"]
            if rehearsal and event["options"]:
                for i,k in enumerate(d["people"]):
                    if event["left"]<56-i*5 and k not in event["votes"]:
                        event["votes"][k]=(i+event["id"])%len(event["options"])
                        reward(d,k,"vote")
            d["event"]["left"]-=elapsed
            if d["event"]["left"]<=0:
                finish(d)
        if running(d,t) and d.get("auto",True) and not d["event"] and d["remaining"]<=0 and (not d["midnight"] or d.get("family")):
            order=[30,33,31,34,5,36,32,35,15,37,0,19]
            if not rehearsal and len(d["people"])<2:
                d["remaining"]=120
            elif not rehearsal and not d["midnight"] and d["target"]-t<900:
                d["remaining"]=600
            else:
                item=d["queue"].pop(0) if d["queue"] else dict(TEMPLATES[order[d["sequence"]%len(order)]],minutes=8 if d.get("family") else 5)
                if rehearsal:
                    item=dict(item,minutes=1)
                start(d,item)
    sync(d,world,t)
    if ("finalRanking" in d and "finalRanking" not in row.data) or launched or startup or d["mode"]!=row.data["mode"] or elapsed>=1 or d["midnight"]!=row.data["midnight"] or len(d["people"])!=len(row.data["people"]):
        d["last"]=t
        save(d)


def honors(d):
    categories=[
        ("peace","Миротворец","Мирных договоров"),
        
        (MISSIONS[3],"Щедрый сосед","Отправлений помощи"),
        (MISSIONS[0],"Дипломат","Принято договоров"),
        (MISSIONS[1],"Тайный Санта","Подарков"),
        (MISSIONS[2],"Архитектор будущего","Общих проектов"),
        (MISSIONS[4],"Голос саммита","Обращений"),
        (MISSIONS[5],"Автор девиза","Девизов"),
        ("room","Душа компании","Заданий за столом"),
        ("vote","Голос народа","Голосований")]
    result={}
    for key,title,label in categories:
        candidates=[(p["acts"].get(key,0),p["stars"],k) for k,p in d["people"].items() if k not in result]
        if candidates:
            count,stars,k=max(candidates)
            if count:
                result[k]=(title,f"{label} · {count}  /  {stars} ★")
    for k,p in d["people"].items():
        if k not in result:
            count,label=max((p["acts"].get(key,0),label) for key,_,label in categories)
            reason=f"{label} · {count}" if count else "Участие в саммите"
            result[k]=("Посол праздника · "+p["name"],f'{reason}  /  {p["stars"]} ★')
    return result


def awards(d):
    return {k:v[0] for k,v in honors(d).items()}


def reasons(d):
    return {k:v[1] for k,v in honors(d).items()}
