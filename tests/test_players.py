from database import db
from models import Player
from realtime import roster


def post(c, path, **data):
    csrf = c.get("/api/me").json["csrf"]
    return c.post("/api/"+path, json=data, headers={"X-CSRF": csrf}).status_code


def test_players(app):
    a,b = app.test_client(), app.test_client()
    credentials = dict(name="Альфа", password="random-test-pass")
    assert post(a,"country",name="Страна") == 403
    assert a.post("/api/register",json=credentials).status_code == 403
    assert post(a,"register",**credentials) == 200
    assert post(b,"register",name="альфа",password="testpassword") == 409
    assert post(b,"register",name="Бета",password="testpassword") == 200
    assert post(a,"country",name="Страна",player_id=2) == 400
    assert post(a,"country",name="Страна") == 201
    assert post(b,"country",name="СТРАНА") == 409
    assert post(a,"country",name="Новая") == 409
    assert b.get("/api/me").json["country"] is None
    assert post(a,"logout") == 200
    assert post(a,"login",name="Альфа",password="wrongpassword") == 403
    assert post(a,"login",**credentials) == 200
    assert a.get("/api/me").json["country"]["name"] == "Страна"
    assert credentials["password"] not in Player.query.first().password_hash


def test_block(app):
    c = app.test_client()
    assert post(c,"register", name="Alpha",password="testpassword") == 200
    socket = app.extensions["socketio"].test_client(app, flask_test_client=c)
    assert socket.is_connected()
    assert roster()[0]["online"]
    db.session.remove()
    admin = app.test_client()
    assert admin.get("/admin/login",environ_base={"REMOTE_ADDR":"192.168.1.3"}).status_code == 403
    with admin.session_transaction() as s:
        s.update(desktop=app.extensions["organizer"]["desktop"],admin=True,csrf="token")
    for action in ["ban","unban"]:
        assert admin.post("/admin/"+action,json={"id":1},headers={"X-CSRF":"token"}).status_code == 200
        if action=="ban":
            assert not socket.is_connected()
            assert c.get("/api/me").json["player"] is None
            assert post(c,"login",name="Alpha",password="testpassword")==403
    assert post(c,"login",name="Alpha",password="testpassword")==200
