def test_permissions(app):
    client = app.test_client()
    assert client.get("/admin/state").status_code == 403
    client.get("/admin/login")
    with client.session_transaction() as s:
        token = s["csrf"]
    assert client.post("/admin/pause", headers={"X-CSRF":token}).status_code == 403
    assert client.post("/admin/login",data=dict(password="wrong",csrf=token)).status_code == 403
    assert client.post("/admin/login",data=dict(password="test",csrf=token)).status_code == 302
    assert client.get("/admin/").status_code == 200
    assert client.post("/admin/pause").status_code == 403
    with client.session_transaction() as s:
        headers = {"X-CSRF":s["csrf"]}
    for action in ("pause","resume"):
        assert client.post("/admin/"+action,headers=headers).status_code == 200
        assert client.get("/admin/state").json["paused"] == (action=="pause")
    for hours,status in [(True,400),(0,400),(1,200)]:
        assert client.post("/admin/notice",headers=headers,json=dict(hours=hours,message="ok")).status_code == status
    client.post("/admin/logout",headers=headers)
    assert client.get("/admin/state").status_code == 403


def test_local_dashboard(app):
    c=app.test_client()
    c.get("/admin/login")
    with c.session_transaction() as s:
        token=s["csrf"]
    assert c.post("/admin/login",data=dict(password="test",csrf=token)).status_code==302
    assert "society" in c.get("/admin/state").json
    assert "intelligence" not in c.get("/api/state").json
    for route in ("/admin/","/admin/state","/admin/login"):
        assert c.get(route,environ_overrides={"REMOTE_ADDR":"192.168.1.23"}).status_code==403
