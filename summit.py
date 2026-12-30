import io
import os
import random
import secrets
import socket
import time
from functools import wraps
from threading import Thread
from urllib.request import build_opener, ProxyHandler, Request
import json

from flask import Blueprint, current_app, session, request, abort, render_template, Response, redirect
from sqlalchemy.exc import IntegrityError
from core.game_engine import tick
from database import db
from models import State,Player,GameWorld
from services.identity import valid_name
from services import winter as w
from players import identify
from threading import Lock

summit=Blueprint("summit",__name__)
FLAGS=["✦","❄","☀","☾","♛","⚓","◆","✿"]
COLORS=["#efc979","#78e5d9","#ff959e","#b8b2ff","#a3d8ff","#bde78c"]
CARDS=["Северная звезда","Снежный шар","Золотая ёлка","Серебряный олень"]


def local():
    return request.remote_addr in ("127.0.0.1","::1")


def host():
    return (local() and session.get("admin")) or (session.get("winter_host",0)>time.time()
        and session.get("host_key")==current_app.extensions.get("host_key","-"))


def csrf():
    token=request.headers.get("X-CSRF","")
    if not token or not secrets.compare_digest(token.encode(),session.get("csrf","").encode()):
        abort(403)


def require(ok,code=409):
    if not ok:
        abort(code)


def text(value,n=180):
    require(isinstance(value,str) and 0<len(value.strip())<=n,400)
    return value.strip()


def number(value,lo,hi):
    require(type(value)==int and lo<=value<=hi,400)
    return value


def addresses():
    port=request.host.rsplit(":",1)[-1]
    port=port if port.isdecimal() else "80"
    ips=["127.0.0.1"]
    if os.getenv("WORLD_LAN")=="1" and not current_app.config.get("DEMO"):
        ips=sorted(set(socket.gethostbyname_ex(socket.gethostname())[2]),key=lambda v:not v.startswith("192.168.")) or ips
    return ["http://"+ip+":"+port for ip in ips]


def host_panel():
    return render_template("summit.html",kind="host",manager=True,flags=FLAGS,colors=COLORS,
            modes=w.MODES,roles=w.ROLES,templates=w.TEMPLATES,cards=CARDS)


@summit.get("/display")
@summit.get("/summit")
@summit.get("/host")
def page():
    if request.path=="/host" and local() and session.get("admin"):
        return redirect("/admin/")
    if request.path=="/host" and not host() and local() and request.args.get("pair")!="1":
        return redirect("/admin/login")
    session.setdefault("csrf",secrets.token_hex())
    return render_template("summit.html",kind=request.path[1:],manager=host(),flags=FLAGS,colors=COLORS,
            modes=w.MODES,roles=w.ROLES,templates=w.TEMPLATES,cards=CARDS)


@summit.get("/winter/qr")
def qr():
    path="/summit"
    if request.args.get("host"):
        require(local() and session.get("admin"),403)
        path="/host?pair=1#"+current_app.extensions.get("pair_code","")
    return qr_image(path,request.args.get("i",0,type=int))


def qr_image(path,index):
    import qrcode
    from qrcode.image.svg import SvgPathImage
    urls=addresses()
    require(0<=index<len(urls),400)
    output=io.BytesIO()
    qrcode.make(urls[index]+path,image_factory=SvgPathImage,box_size=8).save(output)
    return Response(output.getvalue(),mimetype="image/svg+xml")


@summit.post("/winter/pair")
def pair():
    csrf()
    app=current_app.extensions
    code=app.get("pair_code")
    require(code and app["pair_until"]>time.time() and request.json.get("code")==code,403)
    require(app.pop("pair_code",None)==code,403)
    session.update(winter_host=time.time()+12*3600,host_key=app["host_key"])
    return {"ok":True}


def country():
    pid=session.get("player_id")
    p=db.session.get(Player,pid) if pid else None
    return State.query.filter_by(player_id=pid).first() if p and not p.banned else None


@summit.get("/winter/state")
def state():
    d=w.read()
    role=request.args.get("view","display")
    admin=role=="host"
    if admin:
        require(host(),403)
    if not d["enabled"] and not admin:
        return dict(enabled=False)
    data={k:d[k] for k in ("enabled","mode","spirit","target","test","show","greeting",
         "announcement","screen","midnight","santa","unlocked","sequence")}
    data.update(now=w.now(),urls=addresses(),modeName=w.MODES[d["mode"]],news=d["news"][:12])
    data["people"]={k:{f:p[f] for f in ("name","flag","color","stars","badges")} for k,p in d["people"].items()}
    def public(e):
        if not e:
            return None
        return dict(title=e["title"],body=e["body"],id=e["id"],options=e["options"],left=e["left"],
                    category=e["category"],status=e["status"],approved=len(e["approved"]),
                    counts=[list(e["votes"].values()).count(i) for i in range(len(e["options"]))])
    data.update(event=public(d["event"]),last=public(d["history"][0]) if d["history"] else None)
    if role=="summit":
        s=country()
        k=str(s.id) if s else ""
        p=d["people"].get(k)
        if p:
            dest=d["pairs"].get(k)
            data["me"]=dict(p,id=k,recipient=d["people"][dest]["name"] if dest else None,
                            sent=k in d["gifts"],vote=d["event"]["votes"].get(k) if d["event"] else None)
    if d["santa"]=="revealed":
        data["gifts"]=[dict(sender=d["people"][k]["name"],recipient=d["people"][d["pairs"][k]]["name"],**v)
                       for k,v in d["gifts"].items()]
    if d["mode"]==5:
        data.update(awards=w.awards(d),missions=[p["name"]+" · "+p["mission"] for p in d["people"].values() if p["done"]],
                    news=d["news"],history=[public(e) for e in d["history"]])
    if admin:
        data["confirmed"]=d["event"]["approved"] if d["event"] else []
        data.update(people=d["people"],queue=d["queue"],offset=d["offset"],role=d["role"],
                    interval=d["interval"],remaining=d["remaining"],giftCount=len(d["gifts"]),
                    draft=current_app.extensions.get("draft",""),local=local() and bool(session.get("admin")))
    return data


@summit.post("/winter/join")
def join():
    csrf()
    body=request.get_json()
    require(isinstance(body,dict),400)
    require(not host() and not session.get("player_id"),403)
    return create_guest(body)


def create_guest(body):
    name=valid_name(body.get("name"))
    require(name and body.get("flag") in FLAGS and body.get("color") in COLORS,400)
    result=[]
    def create(world):
        d=w.read()
        require(d["enabled"] and d["mode"]!=5 and not country() and not current_app.config.get("DEMO"))
        require(len(d["people"])<30)
        require(not State.query.filter_by(name_key=name.casefold()).first())
        user=Player(name=name,login_key="guest:"+secrets.token_hex(16))
        db.session.add(user)
        db.session.flush()
        regions=set(db.session.scalars(db.select(State.region)))
        from services.control import SCENARIOS,rules
        treasury,food,goods=SCENARIOS[rules().scenario][1] or (10000,120,60)
        s=State(name=name,name_key=name.casefold(),player_id=user.id,region=next(i for i in range(31) if i not in regions),
                treasury=treasury,food=food,goods=goods)
        db.session.add(s)
        db.session.flush()
        w.enroll(d,s,body["flag"],body["color"])
        w.say(d,"Добро пожаловать • "+name)
        w.save(d)
        result.append(user.id)
    try:
        tick(create)
    except IntegrityError:
        abort(409)
    identify(result[0])
    return {"ok":True}


@summit.post("/winter/play")
def play():
    csrf()
    b=request.json
    require(isinstance(b,dict),400)
    def command(world):
        d=w.read()
        s=country()
        require(s and w.running(d,w.now()))
        k=str(s.id)
        p=w.enroll(d,s)
        if b.get("action")=="gift":
            require(d["santa"]=="active" and k in d["pairs"] and k not in d["gifts"])
            n=number(b.get("goods",0),0,10)
            require(n<=s.goods and b.get("card") in CARDS)
            s.goods-=n
            d["gifts"][k]=dict(card=b["card"],goods=n,message=text(b.get("message"),120))
            w.reward(d,k,w.MISSIONS[1],2)
        elif b.get("action")=="vote":
            e=d["event"]
            require(e and e["id"]==b.get("id") and k not in e["votes"])
            i=number(b.get("option"),0,len(e["options"])-1)
            e["votes"][k]=i
            w.reward(d,k,w.MISSIONS[2] if e["category"]=="Вместе" else "vote")
        else:
            abort(400)
        w.save(d)
    tick(command)
    return {"ok":True}


def draft(d):
    app=current_app._get_current_object()
    title=d["event"]["title"] if d["event"] else "Новогодний саммит"
    fallback=["Приветствуем делегации! Предложите соседям общий проект.",
              "У саммита "+str(len(d["people"]))+" делегаций. Праздничное настроение уже "+str(d["spirit"])+"%!",
              "Предлагаю вместе придумать название зимнего союза.",
              "Загадка вечера. Что зимой растёт вниз головой? Сосулька!",w.GREET][d["role"]]
    require(not app.extensions.get("writing"))
    app.extensions["draft"]=fallback
    if not app.config.get("OLLAMA_URL"):
        return
    app.extensions["writing"]=True
    def worker():
        try:
            payload=dict(model=os.getenv("WORLD_MODEL","qwen3:8b"),stream=False,think=False,
                options=dict(num_predict=95),prompt="Ты "+w.ROLES[d["role"]]+". Напиши две короткие добрые фразы по-русски для семейного праздника без чувствительных тем, критики и оскорблений. Только текст. "+fallback+" Событие: "+title)
            req=Request(app.config["OLLAMA_URL"]+"/api/generate",json.dumps(payload).encode(),{"Content-Type":"application/json"})
            with build_opener(ProxyHandler({})).open(req,timeout=40) as response:
                value=json.load(response)["response"]
                if isinstance(value,str) and 0<len(value.strip())<=350:
                    app.extensions["draft"]=value.strip()
        except Exception:
            pass
        finally:
            app.extensions["writing"]=False
    Thread(target=worker,daemon=True).start()


@summit.post("/winter/manage")
def manage():
    require(host(),403)
    csrf()
    b=request.json
    require(isinstance(b,dict),400)
    a=b.get("action")
    v=b.get("value")
    if a=="pair":
        require(local() and session.get("admin"),403)
        current_app.extensions.update(pair_code=secrets.token_urlsafe(24),pair_until=time.time()+120,host_key=secrets.token_hex())
        return {"ok":True}
    if a=="revoke":
        require(local() and session.get("admin"),403)
        current_app.extensions.pop("pair_code",None)
        current_app.extensions.pop("host_key",None)
        return {"ok":True}
    if a=="draft":
        draft(w.read())
        return {"ok":True}
    def command(world):
        d=w.read()
        t=w.now()
        if a=="enable":
            require(type(v)==bool and v!=d["enabled"])
            if v:
                d["prior"]=world.paused
                d["last"]=t
                for s in State.query.filter(State.region.is_not(None)).limit(8 if current_app.config.get("REHEARSAL") else None):
                    w.enroll(d,s)
                w.say(d,"Делегации собираются на саммит")
            d["enabled"]=v
        elif not d["enabled"]:
            abort(409)
        elif a=="mode":
            d["mode"]=number(v,0,5)
            if v==5:
                w.finish(d)
        elif a=="screen":
            require(v in ("auto","news","people","event","qr"))
            d["screen"]=v
        elif a=="interval":
            d["interval"]=number(v,1,180)
            d["remaining"]=v*60
        elif a=="clock":
            offset=number(v,-720,840)
            require(not d["midnight"])
            d["offset"]=offset
            d["target"]=w.target(offset)
        elif a=="test":
            d["test"]=t+10
        elif a=="midnight":
            w.midnight(d,t)
        elif a=="role":
            d["role"]=number(v,0,4)
        elif a in ("announcement","greeting","publish"):
            msg=text(v,350)
            if a!="publish":
                d[a]=msg
            if a!="greeting":
                w.say(d,msg)
        elif a in ("start","queue"):
            if v==-1:
                body=text(b.get("body"))
                item=dict(title=text(b.get("title"),64),body=body,category="В комнате" if b.get("room") else "Саммит",
                          options=[] if b.get("room") else [text(b.get(k),50) for k in ("first","second")])
            else:
                item=dict(w.TEMPLATES[number(v,0,len(w.TEMPLATES)-1)])
            item["minutes"]=number(b.get("minutes"),1,90)
            if a=="start":
                require(w.running(d,t) and not d["event"])
                w.start(d,item)
            else:
                require(len(d["queue"])<60)
                d["queue"].append(item)
        elif a=="remove":
            d["queue"].pop(number(v,0,len(d["queue"])-1))
        elif a=="next":
            require(w.running(d,t) and not d["event"] and d["queue"])
            w.start(d,d["queue"].pop(0))
        elif a=="end":
            require(d["event"] and v==d["event"]["id"])
            w.finish(d)
        elif a in ("approve","mission","award"):
            require(isinstance(v,str) and v in d["people"] and w.running(d,t))
            p=d["people"][v]
            if a=="approve":
                e=d["event"]
                require(e and e["id"]==b.get("id") and not e["options"] and v not in e["approved"])
                e["approved"].append(v)
                kind={w.TASKS[0]:w.MISSIONS[4],w.TASKS[1]:w.MISSIONS[5]}.get(e["body"],"room")
                w.reward(d,v,kind,3)
                w.say(d,p["name"]+" • Задание выполнено")
            elif a=="mission":
                require(not p["done"])
                w.reward(d,v,"mission")
            else:
                require("Звезда ведущего" not in p["badges"])
                p["badges"].append("Звезда ведущего")
                w.reward(d,v,"bonus",2)
        elif a=="santa":
            if v=="active":
                ids=list(d["people"])
                require(len(ids)>=2 and d["santa"]=="off")
                random.SystemRandom().shuffle(ids)
                d["pairs"]=dict(zip(ids,ids[1:]+ids[:1]))
            elif v=="closed":
                require(d["santa"]=="active")
            elif v=="revealed":
                require(d["santa"] in ("closed","active"))
                for k,g in d["gifts"].items():
                    db.session.get(State,int(d["pairs"][k])).goods+=g["goods"]
                w.say(d,"Тайный Санта • Подарки раскрыты")
            else:
                abort(400)
            d["santa"]=v
        else:
            abort(400)
        w.sync(d,world,t)
        w.save(d)
    tick(command)
    return {"ok":True}


_ticket_lock = Lock()


@summit.post("/winter/ticket")
def ticket():
    csrf()
    require(host(),403)
    d=w.read()
    require(d["enabled"] and not current_app.config.get("DEMO"))
    body=request.get_json()
    require(isinstance(body,dict),400)
    k=body.get("id")
    if k is not None:
        require(isinstance(k,str) and k in d["people"],400)
        s=db.session.get(State,int(k))
        p=db.session.get(Player,s.player_id) if s and s.player_id else None
        require(p and not p.banned and (p.login_key or "").startswith("guest:"),403)
        target=p.login_key
    else:
        name=valid_name(body.get("name"))
        require(name and d["mode"]!=5,400)
        require(not State.query.filter_by(name_key=name.casefold()).first())
        target=dict(name=name,flag=secrets.choice(FLAGS),color=secrets.choice(COLORS))
    code=secrets.token_urlsafe(24)
    image=qr_image("/summit#ticket="+code,number(body.get("i",0),0,100))
    with _ticket_lock:
        current_app.extensions["guest_ticket"]=(code,time.monotonic()+120,target)
    return image


@summit.post("/winter/claim")
def claim():
    csrf()
    require(not host() and not session.get("player_id"),403)
    body=request.get_json()
    require(isinstance(body,dict) and isinstance(body.get("code"),str),400)
    require(w.read()["enabled"] and not current_app.config.get("DEMO"))
    with _ticket_lock:
        item=current_app.extensions.get("guest_ticket")
        require(item and item[1]>time.monotonic() and secrets.compare_digest(
            item[0].encode(),body["code"].encode()),403)
        current_app.extensions.pop("guest_ticket")
    target=item[2]
    if isinstance(target,dict):
        return create_guest(target)
    p=Player.query.filter_by(login_key=target).first()
    require(p and not p.banned,403)
    s=State.query.filter_by(player_id=p.id).first()
    require(s and str(s.id) in w.read()["people"],403)
    identify(p.id)
    return {"ok":True}
