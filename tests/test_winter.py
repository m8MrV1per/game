import re
from app import create_app
from models import State, GameWorld
from database import db
from core.game_engine import tick
from services import winter as w


def new(app,admin=False):
    c=app.test_client()
    with c.session_transaction() as s:
        s.update(admin=admin,csrf="secure")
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
    assert c.post("/winter/pair",json={"code":code}).status_code==200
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
    pins = [enter(app,n).pin for n in range(8)]
    ready = Barrier(8)
    def connect(n):
        ready.wait(timeout=10)
        c=new(app)
        assert c.post("/winter/return",json=dict(pin=pins[n])).status_code==200
        return c
    with ThreadPoolExecutor(max_workers=8) as pool:
        guests = list(pool.map(connect, range(8)))
    views = [c.get("/winter/state?view=summit").json for c in guests]
    assert len({v["me"]["id"] for v in views}) == 8
    assert all(len(v["people"]) == 8 for v in views)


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
