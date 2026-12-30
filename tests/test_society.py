from core.game_engine import tick
from database import db
from game_time import DAY, RATE
from models import Player, State, GameWorld
from services.society import Record


def clients(app):
    result=[]
    for i in range(3):
        db.session.add(Player(id=i+1,name=f"Игрок {i}"))
        db.session.flush()
        db.session.add(State(name=f"Страна {i}",player_id=i+1,region=i))
        c=app.test_client()
        with c.session_transaction() as s:
            s.update(player_id=i+1,csrf="test")
        result.append(c)
    db.session.commit()
    db.session.remove()
    return result


def send(c,kind,value="yes",day=0):
    return c.post("/api/society",headers={"X-CSRF":"test"},
                  json=dict(kind=kind,value=value,day=day)).status_code


def test_cycle(app,clock):
    a,b,c=clients(app)
    for client in (a,b,c):
        assert send(client,"vote")==200
        assert send(client,"vote")==409
        assert send(client,"pledge")==200
        assert send(client,"paid")==409
    assert send(a,"choice","0")==200
    assert send(a,"choice","1")==409
    assert send(a,"platform","food")==200
    clock[0]+=4*DAY//RATE
    tick()
    assert a.get("/api/society").json["info"]["accepted"]
    assert send(a,"paid",day=4)==200
    assert send(a,"paid",day=4)==409
    assert send(b,"paid",day=4)==200
    clock[0]+=3*DAY//RATE
    tick()
    assert Record.query.filter_by(kind="broken").count()==1
    assert Record.query.filter_by(kind="kept").count()==2
    assert Record.query.filter_by(kind="election").count()==1
    assert "45 еды" in Record.query.filter_by(kind="project").one().body
    assert all(r["day"]<=3 for r in c.get("/api/history?day=3").json["items"])
    clock[0]+=20*DAY//RATE
    tick()
    assert send(a,"platform","food",day=27)==200
    clock[0]+=DAY//RATE
    tick()
    assert "Выборов состоялось 2" in Record.query.filter_by(kind="season").one().body
    assert "Выборов состоялось 0" in a.get("/api/society").json["season"]


def test_spectator_and_pause(app):
    a,b,c=clients(app)
    guest=app.test_client()
    assert guest.get("/api/society").json["ratings"]==[]
    assert send(guest,"vote")==403
    assert send(a,"choice","5")==409
    assert send(a,"choice","0",day=1)==409
    tick(lambda w:setattr(w,"paused",True))
    assert send(a,"vote")==409
    assert not Record.query.first()


def test_rejected_pledge_and_privacy(app,clock):
    from models import Bulletin
    a,b,c=clients(app)
    assert send(a,"vote")==200
    assert send(b,"vote","no")==200
    assert send(a,"pledge")==200
    db.session.add(Bulletin(at=1,body="личное",sender=1,recipient=2))
    db.session.commit()
    db.session.remove()
    clock[0]+=4*DAY//RATE
    tick()
    assert not a.get("/api/society").json["info"]["accepted"]
    assert send(a,"paid",day=4)==409
    clock[0]+=3*DAY//RATE
    tick()
    assert not Record.query.filter_by(kind="broken").first()
    assert "личное" not in str(app.test_client().get("/api/history").json)
    assert send(a,"vote",day=7)==200
