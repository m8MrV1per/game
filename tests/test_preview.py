from database import db
from demo_world import scenario


def test_preview_isolated(tmp_path, app):
    assert app.test_client().post("/sample/select").status_code == 404
    demo = scenario(tmp_path / "preview.db")
    c = demo.test_client()
    assert c.get("/").status_code == 200
    assert len(c.get("/api/atlas").json["states"]) == 19
    assert c.get("/api/me").json["country"]["region"] == 7
    assert c.get("/admin/state").status_code == 403
    assert c.post("/sample/select", data={"region": 8}).status_code == 403
    csrf = c.get("/api/me").json["csrf"]
    assert c.post("/sample/select", data={"region": 8, "csrf": csrf}).status_code == 302
    assert c.get("/api/me").json["country"]["region"] == 8
    with demo.app_context():
        db.engine.dispose()
