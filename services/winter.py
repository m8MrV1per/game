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
        "Праздничный рекорд|Соберём 100% настроения?|Поддержать|Пригласить друзей",
        "Капсула времени|Что оставим в будущем?|Мечту|Семейную традицию"]) ]:
    for line in lines:
        title,body,*options=line.split("|")
        TEMPLATES.append(dict(title=title,body=body,options=options,category=category))
TEMPLATES.extend(dict(title="В кругу друзей · "+str(i+1),body=t,options=[],category="В комнате")
                 for i,t in enumerate(TASKS))


def now():
    return current_app.config["CLOCK"]()/1000000


def target(offset):
    return datetime(2027,1,1,tzinfo=timezone(timedelta(minutes=offset))).timestamp()


def fresh():
    offset=int(datetime.now().astimezone().utcoffset().total_seconds()/60)
    return dict(enabled=False,mode=0,spirit=0,people={},news=[],history=[],queue=[],event=None,
                role=0,screen="auto",santa="off",pairs={},gifts={},offset=offset,target=target(offset),
                greeting=GREET,midnight=False,show=0,test=0,interval=25,remaining=1500,
                last=0,announcement="",sequence=0,unlocked=[],prior=False)


def read():
    row=db.session.get(Festival,1)
    return deepcopy(row.data) if row else fresh()


def save(d):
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
            mission=MISSIONS[len(d["people"])%len(MISSIONS)],done=False,acts={})
    return d["people"][k]


def reward(d,k,kind,amount=1):
    p=d["people"][k]
    p["stars"]+=amount
    p["acts"][kind]=p["acts"].get(kind,0)+1
    if not p["done"] and kind in ("mission",*MISSIONS) and kind in ("mission",p["mission"]):
        p["done"]=True
        p["stars"]+=3
    d["spirit"]=min(100,d["spirit"]+amount*2)
    for level,title in PERKS.items():
        if d["spirit"]>=level and level not in d["unlocked"]:
            d["unlocked"].append(level)
            say(d,"Открыта награда • "+title)
            for person in d["people"].values():
                person["badges"].append(title)
            d["queue"].append(dict(TEMPLATES[{25:11,50:14,75:16,100:15}[level]],minutes=5))


def diplomacy(s,kind,text):
    row=db.session.get(Festival,1)
    if not row or not row.data["enabled"] or row.data["mode"]==5:
        return
    d=deepcopy(row.data)
    enroll(d,s)
    reward(d,str(s.id),MISSIONS[0 if kind=="accept" else 3],2)
    say(d,text)
    save(d)


def finish(d):
    e=d["event"]
    if not e:
        return
    counts=[list(e["votes"].values()).count(i) for i in range(len(e["options"]))]
    if counts and max(counts):
        winner=", ".join(v for i,v in enumerate(e["options"]) if counts[i]==max(counts))
        say(d,e["title"]+" • Лидирует "+winner)
    else:
        say(d,"Завершено • "+e["title"])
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
        reward(d,k,"Полночь",5)
    say(d,d["greeting"])


def running(d,t):
    return (d["enabled"] and d["mode"] in (0,3,4) and
            (d["midnight"] or t<d["target"]-300) and not (d["show"] and t<d["show"]+35))


def sync(d,world,t):
    world.paused=d["prior"] if not d["enabled"] else not running(d,t)


def heartbeat(world,startup=False):
    row=db.session.get(Festival,1)
    if not row or not row.data["enabled"]:
        return
    d=deepcopy(row.data)
    t=now()
    if not current_app.config.get("REHEARSAL"):
        for s in State.query.filter(State.region.is_not(None)):
            enroll(d,s)
    elapsed=0 if startup else max(0,t-d["last"])
    if not d["midnight"] and t>=d["target"] and d["mode"]!=5:
        midnight(d,t)
    if running(d,t) and not startup:
        d["remaining"]-=elapsed
        if d["event"]:
            d["event"]["left"]-=elapsed
            if d["event"]["left"]<=0:
                finish(d)
        if not d["event"] and d["remaining"]<=0:
            item=d["queue"].pop(0) if d["queue"] else dict(TEMPLATES[d["sequence"]%20],minutes=5)
            start(d,item)
    sync(d,world,t)
    if startup or elapsed>=1 or d["midnight"]!=row.data["midnight"] or len(d["people"])!=len(row.data["people"]):
        d["last"]=t
        save(d)


def awards(d):
    categories=[MISSIONS[0],MISSIONS[3],MISSIONS[1],"vote","room",MISSIONS[2],"mission","Полночь"]
    available=set(range(8))
    result={}
    for k,p in sorted(d["people"].items(),key=lambda x:-x[1]["stars"]):
        scores=[p["acts"].get(c,0) for c in categories]
        scores[4]+=p["acts"].get(MISSIONS[5],0)
        scores[6]+=int(p["done"])
        scores[7]+=1
        i=max(available or range(8),key=lambda j:scores[j])
        available.discard(i)
        result[k]=TITLES[i] if scores[i] else "Посол доброй воли · "+p["name"]
    return result
