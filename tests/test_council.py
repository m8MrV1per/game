import pytest

from core.game_engine import tick
from database import db
from models import Player, State


@pytest.fixture
def nations(app, clock):
    clients = []
    for i in range(1, 4):
        db.session.add(Player(id=i, name=f"User{i}"))
        db.session.add(State(id=i, player_id=i, region=i, name=f"Land{i}"))
        c = app.test_client()
        with c.session_transaction() as s:
            s.update(player_id=i, csrf="test")
        c.environ_base["HTTP_X_CSRF"] = "test"
        clients.append(c)
    db.session.commit()
    return clients


def send(c, k, target, key, body=""):
    return c.post(
        "/api/actions/mission",
        json=dict(kind=k, target=target, key=f"{key:032x}", body=body),
    ).status_code


def wait(clock, seconds=5):
    clock[0] += seconds * 1000000
    tick()


def view(c):
    return c.get("/api/actions").json


def test_treaty(nations, clock):
    a, b, c = nations
    assert send(a, "message", 2, 1, "private text") == 201
    wait(clock)
    assert "private text" in str(view(b))
    assert "private text" not in str(view(c))
    assert send(a, "alliance", 2, 2) == 201
    wait(clock)
    assert send(a, "accept", 2, 3) == 409
    assert send(b, "accept", 1, 3) == 201
    wait(clock)
    assert view(a)["foreign"]["partners"][0]["status"] == "alliance"
    assert send(a, "aid", 2, 4) == 201
    assert send(a, "aid", 2, 4) == 200
    wait(clock)
    assert view(b)["treasury"] == 10500


def test_embargo(nations, clock):
    a, b, c = nations
    assert send(a, "sanction", 2, 1) == 201
    wait(clock)
    assert send(b, "reset", 1, 1) == 409
    path = "/api/actions/economy"
    assert (
        a.post(
            path,
            json=dict(cmd="sell", resource="food", quantity=2, price=10, key="a" * 32),
        ).status_code
        == 201
    )
    assert b.post(path, json=dict(cmd="buy", id=1)).status_code == 409
    assert send(a, "reset", 2, 2) == 201
    wait(clock)
    assert b.post(path, json=dict(cmd="buy", id=1)).status_code == 200


def test_war_and_peace(nations, clock):
    a, b, c = nations
    assert send(a, "attack", 2, 1) == 409
    assert (
        a.post("/api/actions", json=dict(key="f" * 32, kind="mobilize")).status_code
        == 201
    )
    wait(clock, 45)
    assert view(a)["military"]["forces"] == 35
    assert send(a, "war", 2, 2) == 201
    wait(clock)
    assert send(a, "attack", 2, 3) == 201
    wait(clock, 30)
    assert view(a)["development"]["territory"] == 51000
    assert view(b)["development"]["territory"] == 49000
    assert view(b)["military"]["losses"] > 0
    assert send(b, "peace", 1, 4) == 201
    wait(clock)
    assert send(a, "accept", 2, 4) == 201
    wait(clock)
    assert view(a)["foreign"]["partners"][0]["status"] == "neutral"


def test_defense(nations, clock):
    a, b, c = nations
    assert (
        a.post("/api/actions/economy", json=dict(cmd="defense", budget=50)).status_code
        == 200
    )
    wait(clock, 60)
    assert view(a)["military"]["forces"] == 21
    assert view(a)["treasury"] == 9950


def test_tree(nations, clock):
    a, b, c = nations

    def order(kind, i):
        return a.post(
            "/api/actions", json=dict(kind="tech_" + kind, key=f"{i:032x}")
        ).status_code

    assert len(view(a)["research"]) == 8
    assert order("medicine", 1) == 409
    assert order("science", 2) == 201
    assert order("science", 3) == 409
    wait(clock, 45)
    assert view(a)["research"]["tech_medicine"]["hours"] == 27
    assert order("medicine", 4) == 201
    wait(clock, 70)
    assert view(a)["economy"]["forecast"]["workers"] == 620000
    assert view(b)["economy"]["forecast"]["workers"] == 600000


def test_argo(nations, clock, app, settings):
    from app import create_app
    from models import Intelligence

    a, b, c = nations
    public = view(a)["argo"]
    assert set(public) == {"title", "text", "commands", "ready"}
    assert "resist" not in public["commands"]
    path = "/api/actions/argo"
    assert a.post(path, json={"cmd": "declare"}).status_code == 409
    assert a.post(path, json={"cmd": "supply"}).status_code == 200
    assert a.post(path, json={"cmd": "supply"}).status_code == 409
    assert view(a)["economy"]["food"] == 135
    assert view(b)["economy"]["food"] == 120
    for day in range(45):
        wait(clock, 60)
        if "resist" in view(a)["argo"]["commands"]:
            break
    assert "resist" in view(b)["argo"]["commands"]
    assert a.post(path, json={"cmd": "resist"}).status_code == 200
    assert view(a)["military"]["losses"] >= 3
    with create_app(settings).app_context():
        mem = Intelligence.query.one().memory
        assert mem["phase"] == "war"
        assert mem["ties"]["1"]["requests"] == 2
        assert mem["totals"]["declare"] == 1
        db.session.remove()
        db.engine.dispose()


def test_decision_validation():
    from services.intelligence import decide, initial

    m = initial()
    for reply in [
        (1, "war", "prepare"),
        (1, "partner", "declare"),
        (2, "partner", "invalid"),
    ]:
        assert decide(m, ["expand"], reply, 2) == ("expand", "engine")
    assert decide(m, ["expand", "prepare"], (1, "partner", "prepare"), 2) == (
        "prepare",
        "ollama",
    )


def test_admin_settings(nations, app):
    a, b, c = nations
    admin = app.test_client()
    with admin.session_transaction() as s:
        s.update(desktop=app.extensions["organizer"]["desktop"],admin=True, csrf="test")
    admin.environ_base["HTTP_X_CSRF"] = "test"
    assert a.post("/admin/slots", json={"value": 3}).status_code == 403
    assert admin.post("/admin/slots", json={"value": 0}).status_code == 400
    assert admin.post("/admin/slots", json={"value": 3}).status_code == 200
    assert view(a)["slots"] == 3
    assert (
        admin.post("/admin/notice", json={"hours": 1, "message": "hello"}).status_code
        == 200
    )
    info = admin.get("/admin/state").json
    assert len(info["economies"]) == 3
    assert (
        admin.post(
            "/admin/withdraw", json={"value": info["notices"][0]["id"]}
        ).status_code
        == 200
    )
    assert not admin.get("/admin/state").json["notices"]
