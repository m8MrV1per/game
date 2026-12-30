from concurrent.futures import ThreadPoolExecutor

import pytest

from app import create_app
from core.game_engine import tick
from database import db
from models import Action, Player, State
from services.admin_service import set_pause


@pytest.fixture
def client_for(app):
    for i in [1,2]:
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


def order(c, i, kind="road"):
    return c.post("/api/actions", json=dict(kind=kind, key=f"{i:032x}"))


def view(c):
    return c.get("/api/actions").json


def cancel(c, i):
    return c.post(f"/api/actions/{i}/cancel")


def test_replay_and_privacy(client_for, app):
    a, b = client_for(), client_for(2)
    assert app.test_client().get("/api/actions").status_code == 403
    assert a.post("/api/actions",json=dict(kind="road",key="a"*32,cost=0)).status_code == 400
    assert order(a,1).status_code == 201
    assert order(a,1).status_code == 200
    assert order(a,1,"factory").status_code == 409
    assert not view(b)["active"]
    assert cancel(b,1).status_code == 404
    assert view(a)["treasury"] == 9000
    assert order(b,1).status_code == 201


def test_parallel_and_restart(client_for, clock, settings):
    c = client_for()
    for i,kind in enumerate(["factory","road","contract","road"]):
        assert order(c,i,kind).status_code == 201
    assert [a["status"] for a in view(c)["active"]] == ["processing"]*2+["pending"]*2
    clock[0] += 180000000
    other = create_app(settings)
    with other.app_context():
        tick(startup=True)
        tick()
        result = view(client_for(server=other))
        assert not result["active"]
        assert [x["id"] for x in result["history"]] == [1,4,3,2]
        assert (result["treasury"],result["factories"],result["roads"]) == (5500,1,2)
        db.engine.dispose()


def test_refunds(client_for,clock):
    c=client_for()
    for i in range(4):
        order(c,i)
    assert cancel(c,4).json["refund"] == 1000
    assert cancel(c,1).json["refund"] == 500
    assert cancel(c,1).json["refund"] == 500
    assert view(c)["treasury"] == 7500
    assert view(c)["active"][1]["status"] == "processing"
    clock[0] += 60000000
    assert cancel(c,2).status_code == 409
    assert view(c)["roads"] == 2


def test_limits(client_for,clock):
    c=client_for()
    for i in range(3):
        order(c,i,"factory")
    assert order(c,3,"factory").status_code == 409
    for i in range(4,11):
        assert order(c,i,"contract").status_code == 201
    assert order(c,11,"contract").status_code == 409
    assert cancel(c,4).status_code == 409
    tick(lambda w:set_pause(w,True))
    clock[0]+=200000000
    tick(lambda w:set_pause(w,False))
    assert len(view(c)["active"])==10


def test_concurrent(client_for):
    def send(i):
        return order(client_for(),i,"factory").status_code
    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(send,[0]*4)) == [200,200,200,201]
        assert list(pool.map(send,range(1,6))).count(201)==2
    assert view(client_for())["treasury"]==1000


def test_failed_effect(client_for, clock):
    c=client_for()
    order(c,1)
    item=db.session.get(Action,1)
    item.terms=dict(item.terms,effect="unknown")
    db.session.commit()
    clock[0]+=60000000
    tick()
    result=view(c)
    assert result["history"][0]["status"]=="failed"
    assert result["treasury"]==10000
