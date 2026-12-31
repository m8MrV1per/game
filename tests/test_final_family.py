from test_winter import new,command,enter
from services import winter as w
from models import GameWorld,State
from database import db
from core.game_engine import tick
from pathlib import Path


def test_program(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    users=[enter(app,i) for i in range(8)]
    command(h,"schedule",21)
    assert db.session.get(GameWorld,1).paused
    clock[0]+=21000000
    tick()
    assert w.read()["event"] and not w.read()["lobby"]
    for i in range(9):
        clock[0]+=480000000
        tick()
        if i<8:
            assert w.read()["mode"]==2
            before=db.session.get(GameWorld,1).game_us
            clock[0]+=1260000000
            tick()
            assert db.session.get(GameWorld,1).game_us==before
            assert w.read()["event"]
    assert w.read()["mode"]==1
    assert not users[0].get("/winter/state").json["settled"]
    clock[0]=int(w.deadline(w.read())*1000000)
    tick()
    assert w.read()["mode"]==5
    assert len(users[0].get("/winter/state").json["awards"])==8


def test_reset(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    c=enter(app,1)
    command(h,"begin")
    command(h,"reset","wrong",400,epoch="")
    assert State.query.count()==1
    r=h.post("/winter/manage",json=dict(action="reset",value="СБРОС",epoch=""))
    assert r.status_code==200
    assert (Path(db.engine.url.database).parent/"backups"/r.json["backup"]).is_file()
    assert State.query.count()==0
    assert w.read()["lobby"]
    enter(app,2)
    assert "me" not in c.get("/winter/state?view=summit").json
    command(h,"begin")
    assert w.read()["event"]


def test_conflict_notifications(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    a,b,c=[enter(app,i) for i in range(3)]
    command(h,"begin")
    def send(client,kind,region,n,status=201):
        r=client.post("/api/actions/mission",json=dict(kind=kind,body="hello",target=region,key=str(n)*32))
        assert r.status_code==status,r.data
        clock[0]+=7000000
        tick()
    send(a,"war",1,2)
    assert a.get("/winter/state").json["relations"][0][2]=="war"
    assert "Объявлена война" in b.get("/winter/notifications").json["items"][0]["body"]
    send(b,"peace",0,3)
    send(a,"accept",1,4)
    assert not c.get("/winter/state").json["relations"]
    assert "Война завершена" in c.get("/winter/notifications").json["items"][0]["body"]
    assert [r["parts"][1] for r in a.get("/winter/state").json["ranking"]].count(5)==2
    send(a,"message",1,5)
    assert b.get("/winter/notifications").json["items"][0]["private"]
    assert all("hello" not in n["body"] for n in c.get("/winter/notifications").json["items"])


def test_cancel_manual_reset_failure(app,clock,monkeypatch):
    h=new(app,True)
    command(h,"lobby",True)
    command(h,"schedule",60)
    command(h,"schedule",0)
    clock[0]+=120000000
    tick()
    assert w.read()["lobby"]
    enter(app,2)
    command(h,"begin")
    command(h,"mode",2)
    before=w.read()["event"]["left"]
    clock[0]+=300000000
    tick()
    assert w.read()["event"]["left"]==before
    command(h,"mode",0)
    from flask import abort
    monkeypatch.setattr("services.control.backup",lambda:abort(500))
    command(h,"reset","СБРОС",500,epoch="")
    assert State.query.count()==1 and w.read()["event"]


def test_private_host_ui(app):
    h=new(app,True)
    for url in ("/admin/","/summit","/display"):
        assert h.get(url).status_code==200
    assert b'id="resetGame"' not in h.get("/display").data
    assert b'id="resetGame"' not in h.get("/summit").data
    assert b'id="begin"' in h.get("/admin/").data


def test_private_treaty_and_public_promise(app,clock):
    from services.military import allied_support
    h=new(app,True)
    command(h,"lobby",True)
    a,b,c=[enter(app,i) for i in range(3)]
    command(h,"begin")
    def send(client,kind,region,n):
        r=client.post("/api/actions/mission",json=dict(kind=kind,body="",target=region,key=str(n)*32))
        assert r.status_code==201,r.data
        clock[0]+=7000000
        tick()
    send(a,"secret",1,1)
    send(b,"accept",0,2)
    assert a.get("/winter/notifications?desk=1").json["partners"][0]["status"]=="secret"
    state=State.query.filter_by(region=0).one()
    ally=State.query.filter_by(region=1).one()
    ally.forces=40
    assert allied_support(state)==8
    db.session.rollback()
    assert not c.get("/winter/state").json["relations"]
    send(b,"betray",0,3)
    assert a.get("/winter/notifications?desk=1").json["partners"][0]["score"]==-25
    assert all(v["atWar"]==(v["region"] in (0,1)) for v in c.get("/api/atlas").json["states"])
    assert "Тайный союз" not in str(c.get("/winter/notifications").json["items"])
    assert "Тайный союз" not in str(c.get("/winter/state").json["reports"])
    send(a,"pledge",2,4)
    send(c,"accept",0,5)
    assert any(r[2]=="pledge" for r in b.get("/winter/state").json["relations"])
    assert "reset" not in a.get("/winter/notifications?desk=1").json["partners"][1]["options"]
    send(a,"betray",2,6)
    assert "Обещание нарушено" in b.get("/winter/notifications").json["items"][0]["body"]


def test_leadership_at_2300(app,clock):
    from models import Relation
    h=new(app,True)
    command(h,"lobby",True)
    a,b,c=[enter(app,i) for i in range(3)]
    command(h,"begin")
    def status():
        return a.get("/winter/state").json
    assert not status()["settled"]
    assert a.post("/winter/play",json=dict(action="grid",resource="goods")).status_code==400
    x,y,z=State.query.order_by(State.region).all()
    x.factories=2
    x.roads=1
    x.treasury=12000
    x.tech={"energy":2}
    d=w.read()
    w.credit(d,x,y,"aid")
    w.credit(d,x,y,"aid")
    w.credit(d,x,z,"peace")
    w.credit(d,x,y,"victory")
    w.credit(d,x,y,"victory")
    w.save(d)
    db.session.add(Relation(left=x.id,right=y.id,status="alliance"))
    db.session.add(Relation(left=x.id,right=z.id,status="secret"))
    db.session.commit()
    assert status()["ranking"][0]["parts"]==[12,10,10,10,10]
    command(h,"midnight")
    assert not status()["settled"]
    clock[0]=int(w.deadline(w.read())*1000000)
    tick()
    result=status()
    assert result["settled"] and result["ranking"][0]["total"]==52
    assert result["mode"]==5
    command(h,"mode",0,code=409)
    State.query.update({State.treasury:100000})
    db.session.commit()
    tick()
    assert status()["ranking"]==result["ranking"]


def test_leadership_tie(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    a,b=[enter(app,i) for i in range(2)]
    command(h,"begin")
    command(h,"mode",2)
    clock[0]=int(w.deadline(w.read())*1000000)
    tick()
    info=a.get("/winter/state").json
    assert info["settled"] and [r["place"] for r in info["ranking"]]==[1,1]


def test_leadership_actions(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    a,b,c=[enter(app,i) for i in range(3)]
    command(h,"begin")
    def send(kind,region,key):
        r=a.post("/api/actions/mission",json=dict(kind=kind,body="",target=region,key=key*32))
        assert r.status_code==201,r.data
        clock[0]+=35000000 if kind=="attack" else 7000000
        tick()
    send("aid",2,"a")
    send("aid",2,"b")
    send("war",1,"c")
    assert not any(r["parts"][4] for r in c.get("/winter/state").json["ranking"])
    send("attack",1,"d")
    table=c.get("/winter/state").json["ranking"]
    assert sum(r["parts"][4] for r in table)==10
    assert sum(r["parts"][1] for r in table)==5


def test_four_hour_program(app,clock):
    h=new(app,True)
    midnight=w.read()["target"]
    def at(seconds):
        clock[0]=int((midnight+seconds)*1000000)
        tick()
    at(-18060)
    command(h,"lobby",True)
    a,b=enter(app,0),enter(app,1)
    assert w.read()["startAt"]==midnight-18000
    at(-18001)
    assert w.read()["lobby"]
    for i in range(9):
        start=-18000+i*1740
        at(start)
        assert w.read()["event"]["left"]==480
        at(start+480)
        if i<8:
            assert w.read()["mode"]==2
            assert w.read()["breakUntil"]==midnight+start+1740
    info=a.get("/winter/state").json
    assert info["settled"] and info["mode"]==5 and not info["midnight"]
    at(0)
    final=a.get("/winter/state").json
    assert final["midnight"] and info["ranking"]==final["ranking"]
