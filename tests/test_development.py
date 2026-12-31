from core.game_engine import tick
from database import db
from models import Player


def player(app, pid):
    db.session.add(Player(id=pid, name=f"user{pid}"))
    db.session.commit()
    c = app.test_client()
    with c.session_transaction() as s:
        s.update(player_id=pid, csrf="token")
    c.environ_base["HTTP_X_CSRF"] = "token"
    return c


def test_land(app):
    a, b = player(app, 1), player(app, 2)
    assert a.post("/api/country", json=dict(name="Alpha", region=12)).status_code == 201
    assert b.post("/api/country", json=dict(name="Beta", region=12)).status_code == 409
    assert b.post("/api/country", json=dict(name="Beta", region=30)).status_code == 400
    assert (
        b.post("/api/country", json=dict(name="Beta", region=False)).status_code == 400
    )
    assert b.post("/api/country", json=dict(name="Beta")).status_code == 201
    assert a.get("/api/me").json["country"]["region"] == 12
    data = app.test_client().get("/api/atlas").json
    assert [s["region"] for s in data["states"]] == [0, 12]
    assert set(data["states"][0]) == {
        "charter",
        "region",
        "name",
        "population",
        "territory",
        "schools",
        "roads",
        "factories",
        "reforms",
        "industry",
        "housing",
        "atWar",
    }


def test_projects(app, clock):
    c = player(app, 1)
    c.post("/api/country", json=dict(name="Alpha"))

    def order(kind, i):
        return c.post("/api/actions", json=dict(kind=kind, key=f"{i:032x}")).status_code

    assert order("modernize", 0) == 409
    for i, kind in enumerate(("factory", "school", "district", "reform"), 1):
        assert order(kind, i) == 201
    clock[0] += 60000000 * 12
    tick()
    d = c.get("/api/actions").json
    assert d["development"]["population"] == 1050000
    assert d["development"]["schools"] == 1
    assert d["development"]["reforms"] == 1
    assert d["economy"]["forecast"]["workers"] == 651000
    assert d["economy"]["forecast"]["expenses"] == 239
    assert order("modernize", 5) == 201
    clock[0] += 60000000 * 3
    tick()
    result = c.get("/api/actions").json
    assert result["development"]["industry"] == 1
    assert result["economy"]["forecast"]["output"] == 22


def test_limit_and_trade(app, clock):
    c = player(app, 1)
    b = player(app, 2)
    c.post("/api/country", json=dict(name="Alpha"))
    b.post("/api/country", json=dict(name="Beta"))
    for i in range(6):
        res = c.post("/api/actions", json=dict(kind="school", key=f"{i:032x}"))
        assert res.status_code == (201 if i < 5 else 409)
    path = "/api/actions/economy"
    assert (
        c.post(
            path,
            json=dict(cmd="sell", resource="food", quantity=3, price=10, key="f" * 32),
        ).status_code
        == 201
    )
    assert b.post(path, json=dict(cmd="buy", id=1)).status_code == 200
    assert c.get("/api/atlas").json["links"] == [[0, 1]]
    clock[0] += 180000000
    tick()
    assert c.get("/api/atlas").json["links"] == []


def test_charter(app):
    a = player(app, 1)
    assert (
        a.post("/api/country", json=dict(name="Alpha", charter="owner")).status_code
        == 400
    )
    assert (
        a.post("/api/country", json=dict(name="Alpha", charter="council")).status_code
        == 201
    )
    d = a.get("/api/actions").json
    assert d["treasury"] == 6500 and d["factories"] == 1
    assert d["economy"]["forecast"]["net"] == 50
