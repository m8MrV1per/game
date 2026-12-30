def test_pages(app):
    client = app.test_client()
    for path in ("/", "/admin/login", "/static/world.js", "/static/style.css"):
        assert client.get(path).status_code == 200
    assert set(client.get("/api/state").json) == {"name","seconds","calendar","paused","announcement"}
