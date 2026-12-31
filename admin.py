import secrets
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    session,
)
from werkzeug.security import check_password_hash

from core.game_engine import tick
from core.world_state import snapshot
from services import device, owner
from services.admin_service import set_pause
from services.event_service import schedule

admin = Blueprint("admin", __name__, url_prefix="/admin")


@admin.before_request
def protect():
    if owner.enabled():
        if request.method=="POST":
            token=request.headers.get("X-CSRF") or request.form.get("csrf","")
            if not token or not secrets.compare_digest(token.encode(),session.get("csrf","").encode()):
                current_app.logger.warning("Rejected stale organizer form from %s",request.remote_addr)
                if request.endpoint=="admin.login":
                    return redirect("/admin/?expired=1",303)
                abort(403)
        if request.endpoint=="admin.login":
            if request.method=="GET":
                return redirect("/admin/")
            if owner.authorize(request.form.get("owner_code","")):
                return redirect("/admin/")
            return render_template("phone_login.html",error=True),403
        if not device.trusted():
            if request.endpoint!="admin.panel":
                abort(403)
            from summit import addresses
            session.setdefault("csrf",secrets.token_hex())
            urls=[url for url in addresses() if "127.0.0.1" not in url] if owner.local() else []
            return render_template("phone_login.html",urls=urls,local=owner.local())
        return
    if request.remote_addr not in ("127.0.0.1", "::1"):
        if request.endpoint=="admin.panel" and request.method=="GET" and not request.args.get("tab"):
            from summit import host, host_panel
            if request.args.get("pair")=="1" or not host():
                session.setdefault("csrf",secrets.token_hex())
                return render_template("summit.html",kind="host",manager=False), (200 if request.args.get("pair")=="1" else 403)
            return host_panel()
        abort(403)
    if request.method == "POST":
        token = request.headers.get("X-CSRF") or request.form.get("csrf", "")
        if not token or not secrets.compare_digest(
            token.encode(), session.get("csrf", "").encode()
        ):
            abort(403)
    if request.endpoint != "admin.login" and not session.get("admin"):
        if request.endpoint == "admin.panel":
            return login()
        abort(403)


@admin.post("/")
@admin.route("/login", methods=["GET", "POST"])
def login():
    session.setdefault("csrf", secrets.token_hex())
    if request.method == "GET":
        return render_template("admin_login.html")
    device.limit("login",10)
    failures = current_app.extensions.setdefault("attempts", {})
    now = time.monotonic()
    key = request.remote_addr
    recent = [t for t in failures.get(key, []) if now - t < 60]
    if len(recent) >= 5:
        return "Повторите вход через минуту", 429
    failures[key] = recent + [now]
    hashed = current_app.config["ADMIN_HASH"]
    if not hashed or not check_password_hash(hashed, request.form.get("password", "")):
        device.record("Неверный пароль организатора")
        return render_template("admin_login.html", error=True), 403
    failures.pop(key, None)
    session.clear()
    session.permanent = True
    device.store()["desktop"]=secrets.token_urlsafe(32)
    session.update(admin=True, desktop=device.store()["desktop"], csrf=secrets.token_hex())
    device.record("Вход на компьютере")
    return redirect("/admin/")


@admin.get("/")
def panel():
    if request.args.get("tab") != "world":
        from summit import host_panel
        return host_panel()
    from services.control import SCENARIOS, EVENTS, SPEEDS
    return render_template("admin.html", presets=SCENARIOS, effects=EVENTS, speeds=SPEEDS)


@admin.get("/state")
def state():
    from database import db
    from models import GameWorld, Intelligence, ScheduledEvent, State
    from realtime import roster
    from services.economy import forecast

    from services.society import report, Record
    from game_time import calendar

    from services.control import rules, trends
    config = rules()
    civic = report()
    public = Record.query.order_by(Record.id.desc()).limit(25).all()
    manager = current_app.extensions.get("advisor")
    notices = (
        ScheduledEvent.query.filter_by(status="pending").filter(ScheduledEvent.kind.in_(("notice","phenomenon")))
        .order_by(ScheduledEvent.due_us)
        .limit(50)
    )
    return dict(
        snapshot(True),
        speed=config.speed, living=config.living, scenario=config.scenario, trends=trends(),
        players=roster(),
        society={key:civic[key] for key in ("table","info","day","stats","gini","deadline","project","season")},
        timeline=[dict(day=r.day+1, text=r.body) for r in public],
        slots=db.session.get(GameWorld, 1).slots,
        notices=[dict(id=e.id, due=calendar(e.due_us), body=e.payload.get("message", "")) for e in notices],
        economies=[
            dict(
                name=s.name,
                population=s.population,
                balance=s.treasury,
                food=s.food,
                goods=s.goods,
                stability=s.stability,
                net=forecast(s)["net"],
            )
            for s in State.query.all()
        ],
        intelligence=db.session.get(Intelligence, 1).memory,
        model=manager.status if manager else "Автономно",
    )


@admin.get("/history.csv")
def history_csv():
    from services.control import export
    return export()


@admin.post("/<action>")
def command(action):
    if action == "logout":
        if owner.enabled():
            device.revoke()
            session.clear()
            return redirect("/admin/")
        if request.form.get("all_devices")=="yes":
            device.revoke()
        device.store()["desktop"]=secrets.token_urlsafe(32)
        current_app.extensions.pop("pair_code",None)
        device.store()["pending"]=None
        device.record("Выход на компьютере")
        session.clear()
        return redirect("/")
    if action=="backup":
        from services.control import backup
        return {"ok":True,"message":"Копия сохранена в instance/backups/"+backup()}
    if action in ("speed","scenario","living","phenomenon"):
        from services.control import change
        data=request.get_json()
        tick(lambda w:change(w,action,data))
    elif action in ("pause", "resume"):
        from services import winter
        def toggle(world):
            d=winter.read()
            if d["enabled"]:
                if d.get("lobby") or d["mode"]==5:
                    abort(409)
                d.update(quietUntil=0,breakUntil=0)
                d["mode"]=2 if action=="pause" else 0
                winter.sync(d,world,winter.now())
                winter.save(d)
            else:
                set_pause(world, action=="pause")
        tick(toggle)
    elif action in ("ban", "unban"):
        from database import db
        from models import Player
        from realtime import disconnect_player
        from services.event_service import log

        data = request.get_json()
        if (
            not isinstance(data, dict)
            or type(data.get("id")) is not int
            or not 0 < data["id"] < 2**63
        ):
            abort(400)

        def change(world):
            player = db.session.get(Player, data["id"])
            if not player:
                abort(404)
            player.banned = action == "ban"
            log(f"{action} • {player.name}")

        tick(change)
        if action == "ban":
            disconnect_player(data["id"])
    elif action in ("slots", "withdraw"):
        from database import db
        from models import ScheduledEvent, State, utc
        from services.event_service import log
        from services.projects import fill

        data = request.get_json()
        if not isinstance(data, dict) or type(data.get("value")) is not int:
            abort(400)
        value = data["value"]

        def update(world):
            if action == "slots":
                if not 1 <= value <= 5:
                    abort(400)
                world.slots = value
                for country in State.query.all():
                    fill(country.id, world.game_us)
                log(f"Параллельные проекты • {value}")
            else:
                if not 0 < value < 2**63:
                    abort(400)
                event = db.session.get(ScheduledEvent, value)
                if not event or event.kind not in ("notice","phenomenon") or event.status != "pending":
                    abort(409)
                event.status = "cancelled"
                event.processed_at = utc()
                log(f"Отменено объявление #{value}")

        tick(update)
    elif action == "notice":
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        try:
            tick(lambda w: schedule(w, data.get("message"), data.get("hours")))
        except ValueError as exc:
            return {"error": str(exc)}, 400
    else:
        abort(404)
    return {"ok": True}
