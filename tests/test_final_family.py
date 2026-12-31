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
    for i in range(7):
        clock[0]+=420000000
        tick()
        if i<6:
            assert w.read()["mode"]==2
            before=db.session.get(GameWorld,1).game_us
            clock[0]+=1320000000
            tick()
            assert db.session.get(GameWorld,1).game_us==before
            assert w.read()["event"]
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


def test_shared_goal_and_ceremony(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    a,b=[enter(app,i) for i in range(2)]
    command(h,"begin")
    assert "mission" not in a.get("/winter/state?view=summit").json["me"]
    d=w.read()
    w.illuminate(d,100)
    assert not w.grid(d)["won"]
    before=a.get("/winter/state?view=summit").json["resources"]
    def contribute(c,key):
        return c.post("/winter/play",json=dict(action="grid",resource=key)).status_code
    assert contribute(a,"treasury")==200
    assert contribute(a,"treasury")==409
    assert contribute(b,"treasury")==409
    assert contribute(b,"goods")==200
    assert a.get("/winter/state?view=summit").json["resources"]["treasury"]==before["treasury"]-1500
    d=w.read()
    assert w.grid(d)["won"]
    k=next(iter(d["people"]))
    w.reward(d,k,"peace")
    w.save(d)
    db.session.commit()
    command(h,"mode",5)
    info=b.get("/winter/state").json
    assert info["won"] and info["awards"][k]=="Миротворец"
    assert "Мирных договоров" in info["reasons"][k]


def test_grid_war_and_pause(app,clock):
    h=new(app,True)
    command(h,"lobby",True)
    players=[enter(app,i) for i in range(6)]
    command(h,"begin")
    def supply(i,key):
        return players[i].post("/winter/play",json=dict(action="grid",resource=key)).status_code
    command(h,"mode",2)
    assert supply(0,"goods")==409
    command(h,"mode",0)
    for i,resource in enumerate(["goods","treasury","goods","treasury"]):
        assert supply(i,resource)==200
    assert w.grid(w.read())["won"]
    a=players[0]
    assert a.post("/api/actions/mission",json=dict(kind="war",body="",target=1,key="a"*32)).status_code==201
    assert not a.get("/winter/state").json["won"]
    clock[0]+=7000000
    tick()
    assert a.get("/winter/state").json["grid"]["wars"]==1
    command(h,"mode",5)
    assert not a.get("/winter/state").json["won"]
