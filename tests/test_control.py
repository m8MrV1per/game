from database import db
from models import GameWorld, State, ScheduledEvent
from core.game_engine import tick
from game_time import DAY, RATE
from services.control import rules, Trend
from services.society import Record
def clients(app):
    db.session.add_all([State(name=f"Test{i}",region=i) for i in range(3)])
    db.session.commit()
    db.session.remove()


def admin_client(app):
    c=app.test_client()
    with c.session_transaction() as s:
        s.update(desktop=app.extensions["organizer"]["desktop"],admin=True,csrf="secure")
    return c,{"X-CSRF":"secure"}


def test_control(app,clock):
    c,h=admin_client(app)
    def change(action,**values):
        return c.post("/admin/"+action,headers=h,json=values)
    assert change("scenario",value="equal").status_code==200
    clients(app)
    assert change("scenario",value="classic").status_code==409
    assert change("speed",value=True).status_code==400
    assert change("speed",value=10).status_code==200
    assert change("living",value=True).status_code==200
    assert change("phenomenon",value="harvest",hours=12).status_code==200
    clock[0]+=DAY//RATE//10
    tick()
    assert db.session.get(GameWorld,1).game_us==DAY
    assert ScheduledEvent.query.filter_by(kind="phenomenon").one().status=="completed"
    assert Record.query.filter_by(kind="phenomenon").count()==1
    assert Trend.query.one().values_json["population"]>3000000
    assert change("pause").status_code==200
    clock[0]+=DAY//RATE
    tick()
    assert db.session.get(GameWorld,1).game_us==DAY
    assert change("resume").status_code==200
    tick(startup=True)
    assert rules().speed==1
    assert c.get("/admin/history.csv").status_code==200
    assert app.test_client().get("/admin/history.csv").status_code==403
    assert change("backup").status_code==200


def test_accelerated_week(app, clock):
    from models import Player
    admin,headers=admin_client(app)
    assert admin.post("/admin/scenario",headers=headers,json={"value":"scarce"}).status_code==200
    users=[]
    for i in [1,2]:
        db.session.add(Player(id=i,name=f"Игрок{i}"))
        db.session.commit()
        db.session.remove()
        c=app.test_client()
        with c.session_transaction() as s:
            s.update(player_id=i,csrf="secure")
        c.environ_base["HTTP_X_CSRF"]="secure"
        assert c.post("/api/country",json={"name":f"Земля{i}","charter":"council"}).status_code==201
        assert c.get("/api/me").json["country"]["treasury"]==4500
        assert c.post("/api/society",json=dict(day=0,kind="vote",value="yes")).status_code==200
        users.append(c)
    assert users[0].post("/api/actions",json=dict(kind="factory",key="a"*32)).status_code<300
    assert admin.post("/admin/speed",headers=headers,json={"value":100}).status_code==200
    for day in range(1,8):
        clock[0]+=DAY//RATE//100
        tick()
        assert State.query.filter_by(player_id=1).one().factories==int(day>=3)
        assert users[0].get("/api/society").json["info"]["accepted"]==(4<=day<7)
    assert Trend.query.count()==7


def test_population_balance(app):
    from services.control import close_day
    clients(app)
    states=State.query.order_by(State.id).all()
    assert close_day(states,1)=={}
    rules().living=True
    states[0].food=0
    states[0].stability=30
    states[2].housing=2
    before=[s.population for s in states]
    rows=close_day(states,7)
    assert rows[states[0].id]["departures"]==rows[states[2].id]["arrivals"]>0
    assert "нет еды" in rows[states[0].id]["risks"]
    for s,n in zip(states,before):
        r=rows[s.id]
        assert s.population==n+r["births"]-r["deaths"]+r["arrivals"]-r["departures"]+r["adjustment"]
