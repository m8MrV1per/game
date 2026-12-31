from werkzeug.security import generate_password_hash
from app import create_app


def phone(app,ip="192.0.2.77"):
    c=app.test_client()
    c.environ_base["REMOTE_ADDR"]=ip
    c.get("/admin/")
    with c.session_transaction() as s:
        c.environ_base["HTTP_X_CSRF"]=s["csrf"]
    return c


def test_phone_only(settings,tmp_path):
    codes=["0"+"1"*19,"1"+"2"*19]
    settings.update(OWNER_CODES=[generate_password_hash(c,method="pbkdf2:sha256:1000") for c in codes],OWNER_HOME=tmp_path)
    app=create_app(settings)
    pc=phone(app,"127.0.0.1")
    assert b'owner_code' not in pc.get("/admin/").data
    assert pc.post("/admin/",data={"owner_code":codes[0]}).status_code==403
    assert pc.post("/admin/login",data={"password":"test"}).status_code==403
    assert pc.post("/winter/pair",json={"code":"old"}).status_code==403
    a=phone(app)
    assert b'owner_code' in a.get("/admin/").data
    assert a.post("/admin/",data={"password":"test"}).status_code==403
    assert a.post("/admin/",data={"owner_code":codes[0]}).status_code==302
    assert b'id="enable"' in a.get("/admin/").data
    assert b'id="menu"' in a.get("/admin/?tab=world").data
    assert a.get("/admin/state").status_code==200
    again=create_app(settings)
    other=phone(again,"192.0.2.78")
    assert other.post("/admin/",data={"owner_code":codes[0]}).status_code==403
    old=phone(again)
    old.set_cookie("session",a.get_cookie("session").value)
    assert old.get("/admin/state").status_code==200
    assert other.post("/admin/",data={"owner_code":codes[1]}).status_code==302
    assert old.get("/admin/state").status_code==403
    assert old.get("/winter/state?view=host").status_code==403
    assert other.get("/winter/state?view=host").status_code==200
    with other.session_transaction() as s:
        other.environ_base["HTTP_X_CSRF"]=s["csrf"]
    assert other.post("/winter/manage",json={"action":"enable","value":True}).status_code==200
    assert other.post("/admin/logout").status_code==302
    assert other.get("/admin/state").status_code==403


def test_repeat_password(settings,tmp_path):
    password="Снег и свет - 2077!"
    settings.update(OWNER_CODES=[generate_password_hash(password)],OWNER_PASSWORD=True,OWNER_HOME=tmp_path)
    app=create_app(settings)
    pc=phone(app,"127.0.0.1")
    assert pc.post("/admin/",data={"owner_code":password}).status_code==302
    assert pc.get("/admin/state").status_code==200
    a=phone(app)
    b=phone(app,"192.0.2.78")
    assert a.post("/admin/",data={"owner_code":"incorrect password"}).status_code==403
    assert a.post("/admin/",data={"owner_code":password}).status_code==302
    assert a.get("/admin/state").status_code==200
    assert b.post("/admin/",data={"owner_code":password}).status_code==302
    assert a.get("/admin/state").status_code==403
    assert b.get("/admin/state").status_code==200
    assert not list(tmp_path.glob("used-*"))
