import json
from io import BytesIO
from unittest.mock import patch

import pytest

from database import db
from models import Intelligence, State
from services.intelligence import allowed, decide
from services.ollama_manager import ask


@pytest.mark.parametrize(
    "reply",
    [
        {"decision": "declare"},
        {"decision": "prepare", "sql": "unexpected"},
        {"decision": "unknown"},
        [],
        {"decision": None},
    ],
)
def test_local_advisor_rejects_bad_json(reply):
    body = json.dumps({"response": json.dumps(reply)}).encode()
    with patch("services.ollama_manager.build_opener") as client:
        client.return_value.open.return_value = BytesIO(body)
        with pytest.raises(ValueError):
            ask(dict(allowed=["prepare"]), "http://127.0.0.1:11435")


def test_world_changes_strategy(app):
    row = db.session.get(Intelligence, 1)
    state = State(name="Example", region=0)
    db.session.add(state)
    db.session.flush()
    m = row.memory.copy()
    m.update(strength=150, science=4, nodes=6, days=80)
    assert "declare" in allowed(m, [state])
    state.forces = 199
    assert "declare" not in allowed(m, [state])
    assert decide(m, allowed(m, [state]), (80, "partner", "declare"), 81)[1] == "engine"
    m["assets"] = 0
    assert allowed(m, [state]) == ["expand"]


def test_victory_keeps_world(app, clock):
    from core.game_engine import tick
    from models import Player

    db.session.add(Player(id=1, name="Example"))
    db.session.add(State(id=1, region=0, name="Example", player_id=1))
    row = db.session.get(Intelligence, 1)
    row.memory = dict(row.memory, phase="war", strength=5)
    db.session.commit()
    c = app.test_client()
    with c.session_transaction() as s:
        s.update(player_id=1, csrf="demo")
    assert (
        c.post(
            "/api/actions/argo", json={"cmd": "resist"}, headers={"X-CSRF": "demo"}
        ).status_code
        == 200
    )
    clock[0] += 60000000
    tick()
    d = c.get("/api/actions").json
    assert not d["argo"]["commands"]
    assert d["seconds"] == 86400
    assert d["treasury"] == 9850
    assert "history" not in d["argo"]
