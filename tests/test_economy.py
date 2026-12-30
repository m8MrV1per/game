from concurrent.futures import ThreadPoolExecutor

import pytest

from app import create_app
from core.game_engine import tick
from database import db
from models import Player, State
from services.admin_service import set_pause


@pytest.fixture
def client_for(app):
    for i in [1,2,3]:
        db.session.add(Player(id=i, name=f"Player{i}"))
        db.session.add(State(id=i, player_id=i, name=f"Country{i}"))
    db.session.commit()

    def client(pid=1, server=app):
        c = server.test_client()
        with c.session_transaction() as s:
            s.update(player_id=pid, csrf="token")
        c.environ_base["HTTP_X_CSRF"] = "token"
        return c
    return client


def view(c):
    return c.get("/api/actions").json


def command(c, cmd, **params):
    return c.post("/api/actions/economy", json=dict(cmd=cmd, **params)).status_code


def sell(c, **changes):
    data = dict(resource="food",quantity=20,price=250,key="a"*32)
    return command(c,"sell",**dict(data,**changes))


def test_market(client_for):
    a,b=client_for(),client_for(2)
    assert sell(a)==201
    assert sell(a)==200
    assert view(a)["economy"]["food"]==100
    assert command(b,"withdraw",id=1)==403
    assert command(a,"buy",id=1)==409
    assert command(b,"buy",id=1)==200
    assert command(b,"buy",id=1)==409
    assert view(a)["treasury"]==10250
    assert view(b)["treasury"]==9750
    assert view(b)["economy"]["food"]==140
    assert not view(a)["economy"]["offers"]


def test_race(client_for):
    assert sell(client_for())==201
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda p:command(client_for(p),"buy",id=1),[2,3]))==[200,409]
    states=[view(client_for(i)) for i in (1,2,3)]
    assert sum(s["treasury"] for s in states)==30000
    assert sum(s["economy"]["food"] for s in states)==360


def test_invalid_and_cancel(client_for, app):
    a=client_for()
    assert app.test_client().post("/api/actions/economy",json={}).status_code==403
    assert sell(a,resource="treasury")==400
    assert sell(a,quantity=-1)==400
    assert sell(a,quantity=121)==409
    assert sell(a,price=10001)==201
    assert command(client_for(2),"buy",id=1)==409
    assert command(a,"withdraw",id=1)==200
    assert command(a,"withdraw",id=1)==409
    assert view(a)["economy"]["food"]==120
    assert command(a,"policy",tax=True,investment=50)==400
    tick(lambda w:set_pause(w,True))
    assert command(a,"policy",tax=5,investment=100)==409


def test_budget(client_for,clock):
    a=client_for()
    assert command(a,"policy",tax=20,investment=100)==200
    clock[0]+=60000000
    tick()
    tick()
    d=view(a)
    assert d["treasury"]==9900
    e=d["economy"]
    assert e["capital"]==100 and e["food"]==124
    assert len(e["ledger"])==1
    assert e["ledger"][0]["net"]==-100


def test_catch_up(client_for,clock,settings):
    a=client_for()
    assert a.post("/api/actions",json={"kind":"factory","key":"f"*32}).status_code==201
    clock[0]+=40*60000000
    other=create_app(settings)
    with other.app_context():
        tick(startup=True)
        d=view(client_for(server=other))
        assert d["treasury"]==7000+37*50
        assert d["economy"]["goods"]==60+37*8
        assert len(d["economy"]["ledger"])==30
        db.engine.dispose()


def test_deficit(client_for,clock):
    a=client_for()
    assert command(a,"policy",tax=5,investment=0)==200
    clock[0]+=70*60000000
    tick()
    d=view(a)
    assert d["treasury"]==0 and d["economy"]["ledger"][-1]["unpaid"]>0
    assert d["economy"]["stability"]<100
