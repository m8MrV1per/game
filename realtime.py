from threading import Lock

from flask import current_app, request, session
from flask_socketio import SocketIO, emit
from sqlalchemy import select

from core.world_state import snapshot
from database import db
from models import Player, State


def public_world():
    from services.control import rules, SCENARIOS
    r = rules()
    return dict(snapshot(), speed=r.speed, living=r.living, scenario=SCENARIOS[r.scenario], countries=list(db.session.scalars(select(State.name).order_by(State.id))))


def init_realtime(app):
    io = SocketIO(app, async_mode="threading", transports=["websocket"],
                  max_http_buffer_size=8192, cors_credentials=False)
    clients = {}
    lock = Lock()
    app.extensions["presence"] = clients, lock

    @io.on("connect")
    def connect(auth=None):
        pid = session.get("player_id")
        if pid:
            user = db.session.get(Player, pid)
            if not user or user.banned:
                return False
            with lock:
                clients[request.sid] = pid
        emit("world", public_world())

    @io.on("disconnect")
    def disconnect(reason=None):
        with lock:
            clients.pop(request.sid, None)


def broadcast():
    current_app.extensions["socketio"].emit("world", public_world())


def roster():
    clients, lock = current_app.extensions["presence"]
    with lock:
        online = set(clients.values())
    rows = db.session.execute(select(Player, State.name).outerjoin(State, State.player_id == Player.id))
    return [dict(id=p.id, name=p.name, country=name, online=p.id in online, banned=p.banned)
            for p, name in rows]


def disconnect_player(pid):
    clients, lock = current_app.extensions["presence"]
    with lock:
        ids = [sid for sid, owner in clients.items() if owner == pid]
    for sid in ids:
        current_app.extensions["socketio"].server.disconnect(sid)
