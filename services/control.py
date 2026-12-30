"""Server controls and daily history for the local administrator."""
import csv
import io
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from flask import abort, current_app, Response
from database import db
from game_time import DAY
from models import State, Relation, ScheduledEvent
from services.event_service import log

SPEEDS = (1, 2, 5, 10, 25, 50, 100)
SCENARIOS = {
    "classic": ("Обычный мир", None),
    "equal": ("Равный старт", (10000, 120, 60)),
    "scarce": ("Дефицит", (4500, 40, 20)),
    "plenty": ("Изобилие", (18000, 300, 150)),
}
EVENTS = {"drought": "Засуха · −10% еды", "harvest": "Урожай · +25 еды",
          "discovery": "Открытие · +15 товаров"}


class Rules(db.Model):
    __tablename__ = "world_rules"
    id = db.Column(db.Integer, primary_key=True)
    speed = db.Column(db.Integer, nullable=False, default=1)
    scenario = db.Column(db.String(16), nullable=False, default="classic")
    living = db.Column(db.Boolean, nullable=False, default=False)


class Trend(db.Model):
    __tablename__ = "daily_trend"
    day = db.Column(db.Integer, primary_key=True, autoincrement=False)
    values_json = db.Column(db.JSON, nullable=False)


def rules():
    row = db.session.get(Rules, 1)
    if row is None:
        row = Rules(id=1, speed=1, scenario="classic", living=False)
        db.session.add(row)
        db.session.flush()
    return row


def totals(states,day):
    from services.society import opinion, Record
    decisions = Record.query.filter(Record.kind=="choice",Record.day>=day//7*7,Record.day<=day).all()
    return dict(population=sum(s.population for s in states), treasury=sum(s.treasury for s in states),
                trust=sum(sum(opinion(s,decisions)) for s in states)//max(1,7*len(states)),
                wars=Relation.query.filter_by(status="war").count())


def close_day(states, day):
    changes = {}
    if rules().living:
        for s in states:
            # Game rates per 100,000 residents per turn.
            scale = s.population / 100000
            births = round(scale * (22 + min(8, s.housing*2) + min(6, s.schools)))
            mortality = 22 - (s.stability-60)//3 - min(5, s.tech.get("medicine",0))
            risks = []
            if not s.food:
                mortality += 40
                risks.append("нет еды")
            if not s.goods:
                mortality += 10
                risks.append("нет товаров")
            if s.stability < 60:
                risks.append("низкая стабильность")
            deaths = round(scale * mortality)
            total = s.population + births - deaths
            s.population = max(1000, min(100000000, total))
            changes[s.id] = dict(births=births, deaths=deaths, arrivals=0, departures=0,
                                 adjustment=s.population-total, risks=risks)
        if day%7==0 and len(states)>1:
            ranked=sorted(states,key=lambda s:(s.stability,s.id))
            low,high=ranked[0],ranked[-1]
            if high.stability-low.stability>=20:
                n=min(low.population//1000,high.housing*500,max(0,low.population-1000),
                      max(0,100000000-high.population))
                if n:
                    from services.society import record
                    changes[low.id]["departures"]=n
                    changes[high.id]["arrivals"]=n
                    low.population-=n
                    high.population+=n
                    record(day,"migration",low,f"{low.name} → {high.name} · Переехали {n} жителей")
    db.session.add(Trend(day=day,values_json=totals(states,day-1)))
    if day%30==0:
        Trend.query.filter(Trend.day<=day-365).delete(synchronize_session=False)


    return changes

def change(world, action, data):
    if not isinstance(data,dict):
        abort(400)
    row=rules()
    value=data.get("value")
    if action=="speed":
        if type(value)!=int or value not in SPEEDS:
            abort(400)
        row.speed=value
        log(f"Скорость мира ×{value}")
    elif action=="scenario":
        if not isinstance(value,str) or value not in SCENARIOS:
            abort(400)
        if State.query.first():
            abort(409)
        row.scenario=value
        log("Сценарий • "+SCENARIOS[value][0])
    elif action=="living":
        if type(value)!=bool:
            abort(400)
        row.living=value
        log("Демография • "+("включена" if value else "выключена"))
    elif action=="phenomenon":
        from game_time import HOUR
        hours=data.get("hours")
        if not isinstance(value,str) or value not in EVENTS or type(hours)!=int or not 1<=hours<=8760:
            abort(400)
        db.session.add(ScheduledEvent(kind="phenomenon",due_us=world.game_us+hours*HOUR,
                                      payload={"effect":value,"message":EVENTS[value]}))
        log("Запланировано • "+EVENTS[value])


def trigger(event):
    from services.society import record
    from services.diplomacy import publish
    effect=event.payload["effect"]
    title=EVENTS[effect]
    for s in State.query.all():
        if effect=="drought":
            s.food-=s.food//10
        elif effect=="harvest":
            s.food+=25
        else:
            s.goods+=15
    record(event.due_us//DAY,"phenomenon",None,title)
    publish(event.due_us,title)
    log(title)


def trends(limit=60):
    return [dict(day=t.day,**t.values_json) for t in reversed(
        Trend.query.order_by(Trend.day.desc()).limit(limit).all())]


def export():
    stream=io.StringIO()
    writer=csv.writer(stream,delimiter=";")
    writer.writerow(["День","Население","Казна","Доверие (%)","Войны"])
    for row in trends(365):
        writer.writerow([row[k] for k in ("day","population","treasury","trust","wars")])
    return Response(stream.getvalue().encode("utf-8-sig"),mimetype="text/csv",
                    headers={"Content-Disposition":"attachment; filename=world.csv"})


def backup():
    if current_app.config.get("DEMO"):
        abort(409)
    path=Path(db.engine.url.database).resolve()
    if not path.is_file():
        abort(409)
    dest=path.parent/"backups"
    dest.mkdir(exist_ok=True)
    name=datetime.now().strftime("manual-%Y%m%d-%H%M%S-%f.db")
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as src:
        with closing(sqlite3.connect(dest/name)) as out:
            src.backup(out)
            if out.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                abort(500)
    return name
