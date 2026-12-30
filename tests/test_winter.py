import re
from app import create_app
from models import State, GameWorld
from database import db
from core.game_engine import tick
from services import winter as w


def new(app,admin=False):
    c=app.test_client()
    with c.session_transaction() as s:
        s.update(desktop=app.extensions["organizer"]["desktop"],admin=admin,csrf="secure")
    c.environ_base["HTTP_X_CSRF"]="secure"
    return c


def command(h,action,value=None,code=200,**extra):
    r=h.post("/winter/manage",json=dict(action=action,value=value,**extra))
    assert r.status_code==code,(action,r.data)


def enter(app,n):
    c=new(app)
    assert new(app,True).post("/winter/ticket",json=dict(name=f"Зима {n}")).status_code==200
    reply=c.post("/winter/claim",json=dict(code=app.extensions["guest_ticket"][0]))
    assert reply.status_code==200
    c.pin=reply.json["pin"]
    with c.session_transaction() as s:
        c.environ_base["HTTP_X_CSRF"]=s["csrf"]
    return c


def test_evening(app,clock,settings):
    h=new(app,True)
    command(h,"enable",True)
    users=[enter(app,n) for n in range(8)]
    c=users[0]
    assert c.get("/display").status_code==200
    assert c.get("/winter/qr").mimetype=="image/svg+xml"
    assert c.get("/winter/state?view=host").status_code==403
    command(c,"midnight",code=403)
    command(h,"start",20,minutes=5)
    k=c.get("/winter/state?view=summit").json["me"]["id"]
    command(h,"approve",k,id=1)
    command(h,"approve",k,id=1,code=409)
    command(h,"mode",2)
    before=db.session.get(GameWorld,1).game_us
    clock[0]+=600000000
    tick()
    assert db.session.get(GameWorld,1).game_us==before
    assert w.read()["event"]["left"]==300
    command(h,"mode",0)
    command(h,"end",1)
    command(h,"start",0,minutes=2)
    for client in users:
        assert client.post("/winter/play",json=dict(action="vote",id=2,option=1)).status_code==200
    assert c.post("/winter/play",json=dict(action="vote",id=2,option=0)).status_code==409
    assert c.get("/winter/state").json["event"]["counts"]==[0,8]
    command(h,"santa","active")
    d=w.read()
    assert len(set(d["pairs"].values()))==8 and all(a!=b for a,b in d["pairs"].items())
    assert c.post("/winter/play",json=dict(action="gift",message="Счастья",goods=2,card="Снежный шар")).status_code==200
    tv=c.get("/winter/state").json
    assert "gifts" not in tv and "mission" not in tv["people"][k]
    command(h,"santa","revealed")
    command(h,"santa","revealed",code=409)
    command(h,"draft")
    assert h.get("/winter/state?view=host").json["draft"]
    command(h,"test")
    clock[0]+=11000000
    tick()
    assert not w.read()["midnight"]
    command(h,"midnight")
    stars=w.read()["people"][k]["stars"]
    command(h,"midnight")
    assert w.read()["people"][k]["stars"]==stars
    command(h,"mode",5)
    assert c.get("/winter/state").json["awards"]
    command(h,"enable",False)
    assert c.get("/winter/state").json=={"enabled":False}
    with create_app(settings).app_context():
        assert w.read()["people"][k]["stars"]==stars
        db.session.remove()
        db.engine.dispose()


def test_pair_and_midnight(app,clock):
    h=new(app,True)
    c=new(app)
    command(h,"pair")
    code=app.extensions["pair_code"]
    pending=c.post("/winter/pair",json={"code":code})
    assert pending.status_code==200
    command(c,"enable",True,code=403)
    command(h,"confirm-device",pending.json["pin"])
    with c.session_transaction() as browser:
        c.environ_base["HTTP_X_CSRF"]=browser["csrf"]
    assert c.post("/winter/pair",json={"code":code}).status_code==403
    command(c,"enable",True)
    assert c.get("/admin/state").status_code==403
    clock[0]=int((w.read()["target"]-299)*1000000)
    tick()
    assert db.session.get(GameWorld,1).paused
    command(h,"start",0,minutes=3,code=409)
    clock[0]+=300000000
    tick()
    assert w.read()["midnight"]


def test_parallel_guests(app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    command(new(app, True), "enable", True)
    pins = [enter(app,n).pin for n in range(10)]
    ready = Barrier(10)
    def connect(n):
        ready.wait(timeout=10)
        c=new(app)
        assert c.post("/winter/return",json=dict(pin=pins[n])).status_code==200
        return c
    with ThreadPoolExecutor(max_workers=10) as pool:
        guests = list(pool.map(connect, range(10)))
    views = [c.get("/winter/state?view=summit").json for c in guests]
    assert len({v["me"]["id"] for v in views}) == 10
    assert all(len(v["people"]) == 10 for v in views)


    h=new(app,True)
    assert h.get("/winter/state?view=host").json["online"]
    assert h.post("/winter/claim",json={"code":"guest"}).status_code==403
    command(h,"santa","active")
    assert len(set(w.read()["pairs"].values()))==10
    command(h,"mode",5)
    assert len(set(w.awards(w.read()).values()))==10


def test_quiet_capsule_and_private_vote(app,clock):
    h=new(app,True)
    command(h,"enable",True)
    c=enter(app,1)
    enter(app,2)
    command(h,"start",33,minutes=2)
    assert c.post("/winter/play",json={"action":"wish","message":"Next winter"}).status_code==200
    assert c.post("/winter/play",json=dict(action="vote",id=1,option=1)).status_code==200
    view=h.get("/winter/state?view=display").json
    assert view["event"]["counts"]==[] and "capsule" not in view
    command(h,"quiet",15)
    clock[0]+=901000000
    tick()
    assert w.read()["mode"]==0 and w.read()["event"]["left"]==120
    command(h,"end",1)
    assert w.read()["spirit"]==5
    command(h,"auto",False)
    clock[0]+=2500000000
    tick()
    assert w.read()["event"] is None
    command(h,"mode",5)
    assert c.get("/winter/state").json["capsule"][0]["text"]=="Next winter"


def test_rehearsal_final(app,clock):
    app.config["REHEARSAL"]=True
    h=new(app,True)
    command(h,"enable",True)
    for n in range(6):
        enter(app,n)
    def setup(world):
        d=w.read()
        d.update(target=w.now()+540,interval=1,remaining=1)
        w.save(d)
    tick(setup)
    for i in range(121):
        clock[0]+=5000000
        tick()
    d=w.read()
    assert len(d["people"])==6 and d["midnight"] and d["mode"]==5 and len(d["history"])>=7


def test_organizer_tabs(app):
    c = new(app, True)
    assert b'id="enable"' in c.get("/admin/").data
    assert b'id="menu"' in c.get("/admin/?tab=world").data
    assert c.get("/host").location == "/admin/"
    assert c.get("/admin/", environ_overrides={"REMOTE_ADDR":"192.168.1.2"}).status_code == 403
    assert c.post("/admin/logout").status_code == 302
    assert c.get("/winter/state?view=host").status_code == 403


def test_personal_tickets(app):
    h = new(app, True)
    command(h, "enable", True)
    a, b = new(app), new(app)
    def issue(data):
        assert h.post("/winter/ticket", json=data).status_code == 200
        return dict(code=app.extensions["guest_ticket"][0])
    assert a.post("/winter/ticket", json=dict(name="Snow")).status_code == 403
    old = issue(dict(name="Snow"))
    t = issue(dict(name="Ice"))
    assert b.post("/winter/claim", json=old).status_code == 403
    pin=a.post("/winter/claim",json=t).json["pin"]
    assert pin.isdigit() and len(pin)==8
    assert b.post("/winter/claim", json=t).status_code == 403
    me = a.get("/winter/state?view=summit").json["me"]
    assert me["name"] == "Ice"
    assert b.post("/winter/reset-pin",json=dict(id=me["id"])).status_code==403
    replacement=h.post("/winter/reset-pin",json=dict(id=me["id"])).json["pin"]
    assert b.post("/winter/return",json=dict(pin=pin)).status_code==403
    assert b.post("/winter/return",json=dict(pin=replacement)).status_code==200
    assert b.get("/winter/state?view=summit").json["me"] == me
    t = issue(dict(name="Snow"))
    app.extensions["guest_ticket"] = (t["code"], 0, {})
    assert new(app).post("/winter/claim", json=t).status_code == 403


def test_tv_and_cancel(app):
    h=new(app, True)
    command(h,"enable",True)
    tv=new(app)
    tv.environ_base["REMOTE_ADDR"]="192.168.1.11"
    tv.get("/display")
    assert h.post("/winter/ticket",json={"name":"Test"}).status_code==200
    info=tv.get("/winter/state?view=display").json
    assert "invite" not in info
    assert h.post("/winter/screen",json={"pin":info["tvPin"]}).status_code==200
    invite=tv.get("/winter/state?view=display").json["invite"]
    path="/winter/qr?invite="+invite["key"]
    assert tv.get(path).mimetype=="image/svg+xml"
    stranger=new(app)
    stranger.environ_base["REMOTE_ADDR"]="192.168.1.15"
    assert stranger.get(path).status_code==403
    assert stranger.post("/winter/join",json={}).status_code==404
    assert h.post("/winter/ticket",json={"hide":True}).status_code==200
    assert tv.get(path).status_code==403
    for _ in range(6):
        assert stranger.post("/winter/return",json={"pin":"00000000"}).status_code==403
    assert stranger.post("/winter/return",json={"pin":"00000000"}).status_code==429


def test_port_fallback(app):
    import socket
    from app import GameServer
    with socket.socket() as busy:
        busy.bind(("127.0.0.1",0))
        busy.listen()
        port=busy.getsockname()[1]
        with GameServer("127.0.0.1", port, app) as server:
            assert server.server_port and server.server_port!=port


def test_world_lock_released(tmp_path):
    import pytest
    from app import lock_world
    path=tmp_path/"world.lock"
    with path.open("a+b") as one, path.open("a+b") as two:
        lock_world(one)
        with pytest.raises((PermissionError, BlockingIOError)):
            lock_world(two)
    with path.open("a+b") as three:
        lock_world(three)


def test_three_entry_points(app):
    pc=new(app)
    assert b'name="password"' in pc.get("/admin/").data
    assert pc.post("/admin/",data={"password":"test"}).location=="/admin/"
    with pc.session_transaction() as s:
        pc.environ_base["HTTP_X_CSRF"]=s["csrf"]
    command(pc,"pair")
    phone=new(app)
    phone.environ_base["REMOTE_ADDR"]="192.168.1.23"
    assert b'id="pairing"' in phone.get("/admin/?pair=1").data
    reply=phone.post("/winter/pair",json={"code":app.extensions["pair_code"]})
    assert phone.get("/admin/").status_code==403
    command(pc,"confirm-device",reply.json["pin"])
    assert b'id="enable"' in phone.get("/admin/").data
    assert phone.get("/admin/?tab=world").status_code==403
    assert phone.get("/admin/state").status_code==403
    assert phone.post("/admin/",data={"password":"test"}).status_code==403
    assert phone.get("/host").location=="/admin/"
    command(pc,"revoke")
    assert phone.get("/admin/").status_code==403


def test_trust_replacement_and_expiry(app):
    pc=new(app,True)
    def request_pair():
        phone=new(app)
        command(pc,"pair")
        r=phone.post("/winter/pair",json={"code":app.extensions["pair_code"]})
        assert r.status_code==200
        assert not phone.get("/winter/paired").json["ready"]
        return phone,r.json["pin"]
    old,pin=request_pair()
    command(pc,"confirm-device",pin)
    assert old.get("/winter/paired").json["ready"]
    phone,pin=request_pair()
    for _ in range(3):
        command(pc,"confirm-device","invalid",code=400)
    command(pc,"confirm-device",pin,code=409)
    assert old.get("/winter/paired").json["ready"]
    phone,pin=request_pair()
    command(pc,"confirm-device",pin)
    assert not old.get("/winter/paired").json["ready"]
    assert phone.get("/winter/paired").json["ready"]
    assert not phone.get("/winter/paired",headers={"User-Agent":"Other"}).json["ready"]
    assert not phone.get("/winter/paired",environ_overrides={"REMOTE_ADDR":"192.168.1.3"}).json["ready"]
    app.extensions["organizer"]["device"]["until"]=0
    assert not phone.get("/winter/paired").json["ready"]
    assert pc.post("/winter/manage",json={"action":"pair"},headers={"Origin":"http://other.invalid"}).status_code==403
    assert pc.get("/admin/",headers={"Host":"other.invalid"}).status_code==400


def test_desktop_logout_revokes_cookie(app):
    c=new(app,True)
    key=c.get_cookie("session").value
    assert c.post("/admin/logout").status_code==302
    c.set_cookie("session",key)
    assert c.get("/admin/state").status_code==403


def test_trust_restart(settings,tmp_path):
    settings=dict(settings,DEVICE_TEST_FILE=tmp_path/"device.json")
    app=create_app(settings)
    pc=new(app,True)
    phone=new(app)
    command(pc,"pair")
    reply=phone.post("/winter/pair",json={"code":app.extensions["pair_code"]})
    command(pc,"confirm-device",reply.json["pin"])
    again=create_app(settings)
    browser=again.test_client()
    browser.set_cookie("session",phone.get_cookie("session").value)
    assert browser.get("/winter/paired").json["ready"]
    command(new(again,True),"revoke")
    after=create_app(settings).test_client()
    after.set_cookie("session",phone.get_cookie("session").value)
    assert not after.get("/winter/paired").json["ready"]


def test_emergency_exit_keeps_guests(app):
    pc=new(app,True)
    command(pc,"enable",True)
    guest=enter(app,1)
    phone=new(app)
    command(pc,"pair")
    pin=phone.post("/winter/pair",json={"code":app.extensions["pair_code"]}).json["pin"]
    command(pc,"confirm-device",pin)
    assert phone.get("/winter/paired").json["ready"]
    assert pc.post("/admin/logout",data={"all_devices":"yes"}).status_code==302
    assert not phone.get("/winter/paired").json["ready"]
    assert pc.get("/admin/state").status_code==403
    assert guest.get("/winter/state?view=summit").json["me"]
