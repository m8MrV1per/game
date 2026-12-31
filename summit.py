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
from services import device, owner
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
    if owner.enabled():
        return device.trusted()
    return (local() and session.get("admin")) or device.trusted()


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


def lan_addresses():
    import ipaddress
    try:
        candidates = set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        return []
    valid = []
    for address in candidates:
        ip = ipaddress.ip_address(address)
        if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
            continue
        try:
            with socket.socket() as probe:
                probe.bind((address, 0))
            valid.append(address)
        except OSError:
            continue
    return sorted(valid, key=lambda a: (not a.startswith("192.168."), a))


def addresses():
    port=request.host.rsplit(":",1)[-1]
    port=port if port.isdecimal() else "80"
    ips=["127.0.0.1"]
    if os.getenv("WORLD_LAN")=="1" and not current_app.config.get("DEMO"):
        ips=lan_addresses() or ips
    return ["http://"+ip+":"+port for ip in ips]


def host_panel():
    return render_template("summit.html",kind="host",manager=True,flags=FLAGS,colors=COLORS,
            modes=w.MODES,roles=w.ROLES,templates=w.TEMPLATES,cards=CARDS)


@summit.get("/display")
@summit.get("/summit")
@summit.get("/host")
def page():
    if request.path=="/display" and not local():
        session.setdefault("tv_id", secrets.token_hex(16))
    if request.path=="/host":
        return redirect("/admin/?pair=1" if request.args.get("pair")=="1" else "/admin/")
    session.setdefault("csrf",secrets.token_hex())
    return render_template("summit.html",kind=request.path[1:],manager=host(),flags=FLAGS,colors=COLORS,
            modes=w.MODES,roles=w.ROLES,templates=w.TEMPLATES,cards=CARDS)


@summit.get("/winter/qr")
def qr():
    path="/summit"
    if request.args.get("organizer"):
        require(owner.enabled() and owner.local(),403)
        path="/admin/"
    if request.args.get("invite"):
        item=active_ticket()
        require(tv_allowed() and item and item[3]==request.args["invite"],403)
        return qr_image("/summit#ticket="+item[0],item[4])
    if request.args.get("host"):
        require(local() and session.get("admin"),403)
        require(device.status()["qr"],409)
        path="/admin/?pair=1#"+current_app.extensions.get("pair_code","")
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
    require(not owner.enabled(),403)
    csrf()
    body=request.get_json()
    require(isinstance(body,dict),400)
    return device.claim(body.get("code"))


@summit.get("/winter/paired")
def paired():
    return {"ready":device.trusted()}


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
    stamp=time.monotonic()
    seen=current_app.extensions.setdefault("winter_seen",{})
    if role=="display" and tv_allowed():
        seen["tv"]=stamp
        if request.args.get("sound")=="1":
            seen["sound"]=stamp
    data={k:d[k] for k in ("enabled","mode","spirit","target","test","show","greeting",
         "announcement","screen","midnight","santa","unlocked","sequence")}
    data.update(deadline=w.deadline(d),ranking=w.ranking(d),settled="finalRanking" in d,now=w.now(),urls=addresses(),modeName=w.MODES[d["mode"]],news=d["news"][:12])
    from models import Relation, Bulletin
    from game_time import calendar
    data.update(gameClock=calendar(db.session.get(GameWorld,1).game_us),epoch=d.get("epoch",""),
        rest=d.get("rest",21),breakUntil=d.get("breakUntil",0),rounds=d.get("rounds",0),
        family=d.get("family",False),ai=getattr(current_app.extensions.get("advisor"),"status","Автономно"))
    if role=="display":
        data["regions"]={str(i):r for i,r in db.session.query(State.id,State.region) if r is not None}
        data["relations"]=[[str(r.left),str(r.right),r.status] for r in Relation.query.filter(Relation.status.in_(("war","alliance","pact","sanction","pledge")))]
        data["reports"]=[dict(id=r.id,text=r.body) for r in Bulletin.query.filter_by(sender=None,recipient=None).order_by(Bulletin.id.desc()).limit(50)]
    data.update(lobby=bool(d.get("lobby")),startAt=d.get("startAt",0),canPlay=w.running(d,w.now()))
    if data["lobby"]:
        data["modeName"]="Сбор гостей"
    data.update(quietUntil=d.get("quietUntil",0),rehearsal=bool(current_app.config.get("REHEARSAL")))
    data["people"]={k:{f:p[f] for f in ("name","flag","color","stars","badges")} for k,p in d["people"].items()}
    if role=="display" or admin:
        if role=="display" and not tv_allowed() and session.get("tv_id"):
            data["tvPin"]=screen_pin()
        item=active_ticket()
        if item and (admin or tv_allowed()):
            data["invite"]=dict(name=item[2]["name"],key=item[3])
    def public(e):
        if not e:
            return None
        hidden=e["category"] in ("Выбор","Семья") and e["status"]=="Идёт"
        return dict(hidden=hidden,title=e["title"],body=e["body"],id=e["id"],options=e["options"],left=e["left"],
                    category=e["category"],status=e["status"],approved=len(e["approved"]),
                    counts=[] if hidden else [list(e["votes"].values()).count(i) for i in range(len(e["options"]))])
    data.update(event=public(d["event"]),last=public(d["history"][0]) if d["history"] else None)
    if role=="summit":
        s=country()
        k=str(s.id) if s else ""
        p=d["people"].get(k)
        if p:
            seen[k]=stamp
            data["wish"]=d.get("capsule",{}).get(k,"")
            dest=d["pairs"].get(k)
            data["me"]=dict(p,id=k,recipient=d["people"][dest]["name"] if dest else None,
                            sent=k in d["gifts"],vote=d["event"]["votes"].get(k) if d["event"] else None)
    if d["santa"]=="revealed":
        data["gifts"]=[dict(sender=d["people"][k]["name"],recipient=d["people"][d["pairs"][k]]["name"],**v)
                       for k,v in d["gifts"].items()]
    if d["mode"]==5:
        data["capsule"]=[dict(name=d["people"][k]["name"],text=msg) for k,msg in d.get("capsule",{}).items() if k in d["people"]]
        data.update(awards=w.awards(d),reasons=w.reasons(d),
                    news=d["news"],history=[public(e) for e in d["history"]])
    if admin:
        if owner.enabled() or (local() and session.get("admin")):
            data["device"]=device.status()
        data.update(auto=d.get("auto",True),online=[k for k in d["people"] if stamp-seen.get(k,-100)<15],
                    tvReady=stamp-seen.get("tv",-100)<8,soundReady=stamp-seen.get("sound",-100)<4)
        data["confirmed"]=d["event"]["approved"] if d["event"] else []
        data.update(people=d["people"],queue=d["queue"],offset=d["offset"],role=d["role"],
                    interval=d["interval"],remaining=d["remaining"],giftCount=len(d["gifts"]),
                    draft=current_app.extensions.get("draft",""),local=local() and bool(session.get("admin")))
    return data


def create_guest(body):
    name=valid_name(body.get("name"))
    require(name and body.get("flag") in FLAGS and body.get("color") in COLORS,400)
    result=[]
    def create(world):
        d=w.read()
        require(d["enabled"] and d["mode"]!=5 and not country() and not current_app.config.get("DEMO"))
        require(len(d["people"])<30)
        require(not State.query.filter_by(name_key=name.casefold()).first())
        pin=make_pin()
        user=Player(name=name,login_key="guest:"+secrets.token_hex(16),password_hash=pin_digest(pin))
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
        if d["santa"]=="active":
            # Pair two late arrivals without changing anyone else's recipient.
            late=[k for k in d["people"] if k not in d["pairs"]]
            if len(late)==2:
                d["pairs"][late[0]]=late[1]
                d["pairs"][late[1]]=late[0]
        w.say(d,"Добро пожаловать • "+name)
        w.save(d)
        result.append((user.id,pin))
    try:
        tick(create)
    except IntegrityError:
        abort(409)
    pid,pin=result[0]
    identify(pid)
    return {"ok":True,"pin":pin,"csrf":session["csrf"]}


@summit.post("/winter/play")
def play():
    csrf()
    b=request.json
    require(isinstance(b,dict),400)
    def command(world):
        d=w.read()
        s=country()
        require(s and d["enabled"])
        if b.get("action")=="wish":
            k=str(s.id)
            require(k in d["people"] and d["mode"]!=5)
            if b.get("message")=="":
                d.setdefault("capsule",{}).pop(k,None)
            else:
                d.setdefault("capsule",{})[k]=text(b.get("message"),220)
            w.save(d)
            return
        require(w.running(d,w.now()))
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
              "У саммита "+str(len(d["people"]))+" делегаций. Обсудите расстановку сил перед полуночью.",
              "Предлагаю вместе придумать название зимнего союза.",
              "Загадка вечера. Что зимой растёт вниз головой? Сосулька!",w.GREET][d["role"]]
    require(not app.extensions.get("writing"))
    app.extensions["draft"]=fallback
    if not app.config.get("OLLAMA_URL"):
        return
    generation=app.extensions.get("epoch")
    app.extensions["writing"]=True
    def worker():
        try:
            payload=dict(model=os.getenv("WORLD_MODEL","qwen3:8b"),stream=False,think=False,
                options=dict(num_predict=95),prompt="Ты "+w.ROLES[d["role"]]+". Напиши две короткие добрые фразы по-русски для семейного праздника без чувствительных тем, критики и оскорблений. Только текст. "+fallback+" Событие: "+title)
            req=Request(app.config["OLLAMA_URL"]+"/api/generate",json.dumps(payload).encode(),{"Content-Type":"application/json"})
            with build_opener(ProxyHandler({})).open(req,timeout=40) as response:
                value=json.load(response)["response"]
                if generation==app.extensions.get("epoch") and isinstance(value,str) and 0<len(value.strip())<=350:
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
    if a in ("pair","confirm-device","revoke"):
        require(not owner.enabled(),403)
        require(local() and session.get("admin"),403)
        if a=="pair":
            device.issue()
        elif a=="confirm-device":
            device.confirm(v)
        else:
            device.revoke()
        return {"ok":True}
    if a=="reset":
        require(v=="СБРОС" and not current_app.config.get("DEMO"),400)
        return reset_evening(b.get("epoch"))
    if a=="draft":
        draft(w.read())
        return {"ok":True}
    def command(world):
        d=w.read()
        require(b.get("epoch",d.get("epoch",""))==d.get("epoch",""))
        t=w.now()
        if "finalRanking" in d and (a in ("mode","quiet","start","next","begin","schedule","lobby") or (a=="enable" and v)):
            abort(409)
        if a in ("enable","lobby"):
            if a=="lobby":
                require(v is True)
            require(type(v)==bool and v!=d["enabled"])
            if v:
                d.update(lobby=a=="lobby",startAt=0,quietUntil=0,mode=0)
                if a=="lobby":
                    d.update(family=True,breakUntil=0,rounds=0)
                    w.plan(d,t)
                d["prior"]=world.paused
                d["last"]=t
                for s in State.query.filter(State.region.is_not(None)).limit(current_app.config.get("GUESTS",6) if current_app.config.get("REHEARSAL") else None):
                    w.enroll(d,s)
                w.say(d,"Делегации собираются на саммит")
            if not v:
                w.finish(d)
                d.update(mode=0,breakUntil=0)
            d["enabled"]=v
            if not v:
                d.update(lobby=False,startAt=0,quietUntil=0,test=0)
        elif not d["enabled"]:
            abort(409)
        elif a=="begin":
            require(d.get("lobby"))
            require(t<w.deadline(d))
            w.begin(d,t)
        elif a=="schedule":
            require(d.get("lobby"))
            require(type(v)==int and (v==0 or t+2<v<=t+7*86400 and v<w.deadline(d)),400)
            d.update(startAt=v,planned=False)
        elif d.get("lobby") and a in ("mode","quiet","start","next","approve","award","midnight"):
            abort(409)
        elif a=="rest":
            d["rest"]=number(v,15,25)
            if d.get("breakUntil"):
                d["breakUntil"]=t+60*v
        elif a=="auto":
            require(type(v)==bool,400)
            d["auto"]=v
            if not v:
                d["breakUntil"]=0
        elif a=="quiet":
            require(v in (15,30,60,-1) and d["mode"]!=5)
            d.update(mode=2,breakUntil=0,quietUntil=t+60*v if v>0 else -1)
        elif a=="mode":
            auto_break=d.get("breakUntil")
            d.update(quietUntil=0,breakUntil=0)
            d["mode"]=number(v,0,5)
            if auto_break and v==0 and d.get("auto") and not d["event"] and w.running(d,t):
                w.next_round(d)
            if v==5:
                w.finish(d)
        elif a=="clear-message":
            d["announcement"]=""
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
            if d.get("lobby") and d.get("planned"):
                w.plan(d,t)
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
        elif a in ("approve","award"):
            require(isinstance(v,str) and v in d["people"] and w.running(d,t))
            p=d["people"][v]
            if a=="approve":
                e=d["event"]
                require(e and e["id"]==b.get("id") and not e["options"] and v not in e["approved"])
                e["approved"].append(v)
                kind={w.TASKS[0]:w.MISSIONS[4],w.TASKS[1]:w.MISSIONS[5]}.get(e["body"],"room")
                w.reward(d,v,kind,3)
                w.say(d,p["name"]+" • Задание выполнено")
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
    if a in ("enable","lobby") or (a=="mode" and v==5):
        current_app.extensions.pop("guest_ticket",None)
    return {"ok":True}


_ticket_lock = Lock()


def active_ticket():
    item=current_app.extensions.get("guest_ticket")
    return item if item and item[1]>time.monotonic() else None


def screen_pin():
    app=current_app.extensions
    now=time.monotonic()
    with _ticket_lock:
        screens=app.setdefault("tv_waiting",{})
        for pin,(key,until) in list(screens.items()):
            if until<=now:
                screens.pop(pin)
            elif key==session["tv_id"]:
                return pin
        require(len(screens)<64,429)
        pin=secrets.token_hex(3).upper()
        screens[pin]=(session["tv_id"],now+300)
        return pin


def tv_allowed():
    return local() or (session.get("tv_id") and session["tv_id"]==current_app.extensions.get("active_tv"))


@summit.post("/winter/screen")
def screen():
    csrf()
    require(host(),403)
    body=request.get_json()
    require(isinstance(body,dict),400)
    pin=text(body.get("pin"),6).upper()
    with _ticket_lock:
        item=current_app.extensions.get("tv_waiting",{}).pop(pin,None)
        require(item and item[1]>time.monotonic(),400)
        current_app.extensions["active_tv"]=item[0]
    return {"ok":True}


@summit.post("/winter/ticket")
def ticket():
    csrf()
    require(host(),403)
    d=w.read()
    require(d["enabled"] and not current_app.config.get("DEMO"))
    body=request.get_json()
    require(isinstance(body,dict),400)
    with _ticket_lock:
        if body.get("hide") is True:
            current_app.extensions.pop("guest_ticket",None)
            return {"ok":True}
        name=valid_name(body.get("name"))
        require(name and d["mode"]!=5,400)
        require(not State.query.filter_by(name_key=name.casefold()).first())
        target=dict(name=name,flag=secrets.choice(FLAGS),color=secrets.choice(COLORS))
        index=number(body.get("i",0),0,len(addresses())-1)
        current_app.extensions["guest_ticket"]=(secrets.token_urlsafe(24),time.monotonic()+120,
            target,secrets.token_hex(8),index)
    return {"ok":True}


def pin_digest(pin):
    import hmac
    key=current_app.secret_key
    if isinstance(key,str):
        key=key.encode()
    return "summit:"+hmac.digest(key,b"guest-pin:"+pin.encode(),"sha256").hex()


def make_pin():
    while True:
        pin=f"{secrets.randbelow(100000000):08d}"
        if not Player.query.filter_by(password_hash=pin_digest(pin)).first():
            return pin


@summit.post("/winter/reset-pin")
def reset_pin():
    csrf()
    require(host(),403)
    body=request.get_json()
    require(isinstance(body,dict),400)
    k=text(body.get("id"),12)
    result=[]
    def change(world):
        d=w.read()
        require(d["enabled"] and k in d["people"])
        s=db.session.get(State,int(k))
        p=db.session.get(Player,s.player_id) if s and s.player_id else None
        require(p and not p.banned and (p.login_key or "").startswith("guest:"),403)
        pin=make_pin()
        p.password_hash=pin_digest(pin)
        result.append(pin)
    tick(change)
    return {"pin":result[0]}


@summit.post("/winter/claim")
def claim():
    csrf()
    require(not host() and not session.get("player_id"),403)
    body=request.get_json()
    require(isinstance(body,dict) and isinstance(body.get("code"),str),400)
    require(w.read()["enabled"] and not current_app.config.get("DEMO"))
    with _ticket_lock:
        item=active_ticket()
        require(item and secrets.compare_digest(item[0].encode(),body["code"].encode()),403)
        current_app.extensions.pop("guest_ticket")
    return create_guest(item[2])


@summit.post("/winter/return")
def return_guest():
    csrf()
    require(not host() and not session.get("player_id"),403)
    body=request.get_json()
    require(isinstance(body,dict),400)
    pin=text(body.get("pin"),8)
    require(len(pin)==8 and pin.isascii() and pin.isdigit(),400)
    d=w.read()
    require(d["enabled"] and not current_app.config.get("DEMO"))
    with _ticket_lock:
        attempts=current_app.extensions.setdefault("pin_attempts",{})
        ip=request.remote_addr
        now=time.monotonic()
        recent=[t for t in attempts.get(ip,[]) if t>now-60]
        require(len(recent)<6,429)
        p=Player.query.filter_by(password_hash=pin_digest(pin)).first()
        if not p or p.banned or not (p.login_key or "").startswith("guest:"):
            attempts[ip]=recent+[now]
            abort(403)
        s=State.query.filter_by(player_id=p.id).first()
        require(s and str(s.id) in d["people"],403)
        identify(p.id)
    return {"ok":True}


@summit.get("/winter/notifications")
def notifications():
    from models import Bulletin
    s=country()
    if not s:
        return {"items":[]}
    d=w.read()
    rows=Bulletin.query.filter(
        ((Bulletin.sender.is_(None)) & (Bulletin.recipient.is_(None))) |
        (Bulletin.recipient==s.id)
    ).order_by(Bulletin.id.desc()).limit(30).all()
    from services.diplomacy import desk
    info=desk(s) if request.args.get("desk")=="1" else {}
    return dict(player=s.id,partners=info.get("partners",[]),labels=info.get("labels",{}),muted=bool(d["enabled"] and d.get("quietUntil")),
                items=[dict(id=r.id,body=r.body,private=r.recipient is not None) for r in rows],
                news=d["news"][:12] if d["enabled"] else [])


def reset_evening(previous):
    from database import transaction
    from services.control import backup,Rules
    from services.intelligence import initial
    from models import Intelligence
    epoch=secrets.token_hex(16)
    app=current_app.extensions
    with _ticket_lock:
        with transaction():
            require(previous==w.read().get("epoch",""))
            name=backup()
            for table in reversed(db.metadata.sorted_tables):
                if table is not Rules.__table__:
                    db.session.execute(table.delete())
            db.session.expunge_all()
            db.session.add(GameWorld(id=1,name="World Simulation",anchor_us=current_app.config["CLOCK"](),paused=True))
            db.session.add(Intelligence(id=1,memory=initial()))
            d=w.fresh()
            d.update(epoch=epoch,enabled=True,lobby=True,family=True,prior=False,last=w.now())
            w.plan(d,w.now())
            db.session.add(w.Festival(id=1,data=d))
        app["epoch"]=epoch
        for key in ("guest_ticket","draft","winter_seen","pin_attempts"):
            app.pop(key,None)
        if app.get("advisor"):
            app["advisor"].reset()
        clients,lock=app["presence"]
        with lock:
            clients.clear()
    return {"ok":True,"backup":name}
