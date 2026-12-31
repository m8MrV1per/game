import secrets
from threading import BoundedSemaphore
from time import monotonic

from flask import Blueprint, abort, current_app, request, session
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from database import db, transaction
from models import Player, State
from services.identity import valid_name

CHARTERS = {
    "republic": dict(treasury=10000, food=120, goods=60),
    "federation": dict(treasury=8500, food=170, goods=60, roads=1),
    "council": dict(treasury=6500, food=90, goods=80, factories=1),
}
from services.event_service import log

players = Blueprint("players", __name__, url_prefix="/api")
slots = BoundedSemaphore(3)


from services.action_service import actions

from services.society import society

players.register_blueprint(society)
players.register_blueprint(actions)


@players.before_request
def csrf():
    if request.method == "POST":
        token = request.headers.get("X-CSRF", "")
        if not token or not secrets.compare_digest(
            token.encode(), session.get("csrf", "").encode()
        ):
            abort(403)


def identify(player_id):
    session.clear()
    session.update(player_id=player_id, epoch=current_app.extensions.get("epoch",""), csrf=secrets.token_hex())
    session.permanent = True


@players.get("/me")
def profile():
    pid = session.get("player_id")
    user = db.session.get(Player, pid) if pid else None
    if pid and (not user or user.banned):
        session.clear()
        user = None
    result = dict(
        csrf=session.setdefault("csrf", secrets.token_hex()), player=None, country=None
    )
    if user:
        result["player"] = user.name
        country = State.query.filter_by(player_id=pid).first()
        if country:
            result["country"] = dict(
                name=country.name,
                region=country.region,
                charter=country.charter,
                population=country.population,
                treasury=country.treasury,
                territory=country.territory,
            )
    return result


@players.post("/register")
@players.post("/login")
def account():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400)
    name, password = valid_name(data.get("name")), data.get("password")
    if not name or not isinstance(password, str) or not 10 <= len(password) <= 128:
        return {"error": "Имя от 3 до 24 символов, пароль от 10 до 128"}, 400
    key = name.casefold()
    attempts = current_app.extensions.setdefault("player_attempts", {})
    ip = request.remote_addr
    with slots:
        now = monotonic()
        recent = [t for t in attempts.get(ip, []) if now - t < 60]
        if len(recent) >= 10:
            return {"error": "Повторите через минуту"}, 429
        attempts[ip] = recent + [now]
        if request.path.endswith("/register"):
            hashed = generate_password_hash(password)
            try:
                with transaction():
                    user = Player(name=name, login_key=key, password_hash=hashed)
                    db.session.add(user)
                    db.session.flush()
                    pid = user.id
                    log(f"Регистрация • {name}")
            except IntegrityError:
                return {"error": "Имя занято"}, 409
        else:
            user = Player.query.filter_by(login_key=key).first()
            if (
                not user
                or user.banned
                or not user.password_hash
                or not check_password_hash(user.password_hash, password)
            ):
                return {"error": "Вход отклонён"}, 403
            pid = user.id
        attempts.pop(ip, None)
    identify(pid)
    return {"ok": True}


@players.post("/logout")
def logout():
    session.clear()
    return {"ok": True}


@players.post("/country")
def found():
    from services.winter import read
    if read()["enabled"]:
        return {"error":"Для первого входа дождитесь QR на телевизоре."},409
    data = request.get_json()
    if (
        not isinstance(data, dict)
        or "name" not in data
        or set(data) - {"name", "region", "charter"}
    ):
        abort(400)
    charter = data.get("charter", "republic")
    if not isinstance(charter, str) or charter not in CHARTERS:
        abort(400)
    name = valid_name(data["name"])
    if not name:
        return {
            "error": "Название от 3 до 24 символов, буквы, цифры, пробелы, дефис или _"
        }, 400
    pid = session.get("player_id")
    if not pid:
        abort(403)
    try:
        with transaction():
            owner = db.session.get(Player, pid)
            if not owner or owner.banned:
                abort(403)
            used = set(db.session.scalars(db.select(State.region)))
            free = next(i for i in range(len(used) + 1) if i not in used)
            region = data.get("region", free)
            if type(region) is not int or not 0 <= region < (free // 30 + 1) * 30:
                abort(400)
            if region in used:
                return {"error": "Земля уже занята. Выберите другую территорию"}, 409
            from services.control import rules, SCENARIOS
            preset=SCENARIOS[rules().scenario][1]
            resources=dict(zip(("treasury","food","goods"),preset)) if preset else CHARTERS[charter]
            db.session.add(
                State(
                    name=name,
                    name_key=name.casefold(),
                    player_id=pid,
                    region=region,
                    charter=charter,
                    **resources,
                )
            )
            log(f"Основано государство • {name}")
    except IntegrityError:
        return {"error": "Название занято или у вас уже есть государство"}, 409
    return {"ok": True}, 201
