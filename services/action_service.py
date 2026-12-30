import re

from flask import Blueprint, abort, request, session
from sqlalchemy import text

from core.game_engine import tick
from database import db
from game_time import SECOND, calendar
from models import Action, GameWorld, Player, State
from services.diplomacy import desk, dispatch
from services.economy import overview as economy_view
from services.economy import transact
from services.intelligence import interact, visible
from services.projects import CATALOG, LIMIT, cancel, order
from services.technology import TREE, catalog

actions = Blueprint("actions", __name__, url_prefix="/actions")


def owner():
    pid = session.get("player_id")
    user = db.session.get(Player, pid) if pid else None
    if not user or user.banned:
        abort(403)
    country = State.query.filter_by(player_id=pid).first()
    if not country:
        abort(403)
    return country


def serialize(item):
    return dict(
        id=item.id,
        name=item.terms["name"],
        status=item.status,
        cost=item.terms["cost"],
        label=item.terms["label"],
        refund=item.refund,
        cancellable=item.terms["cancel"],
        ordered=calendar(item.ordered),
        started=None if item.started is None else item.started / SECOND,
        due=None if item.due is None else item.due / SECOND,
        ended=None if item.ended is None else calendar(item.ended),
    )


@actions.get("")
def overview():
    try:
        db.session.execute(text("BEGIN"))
        return read_queue()
    finally:
        db.session.remove()


def read_queue():
    state = owner()
    world = db.session.get(GameWorld, 1)
    items = Action.query.filter_by(state_id=state.id)
    active = items.filter(Action.status.in_(("pending", "processing"))).order_by(
        Action.id
    )
    past = items.filter(Action.ended.is_not(None)).order_by(
        Action.ended.desc(), Action.id.desc()
    )
    return dict(
        argo=visible(state, world),
        military=dict(
            forces=state.forces,
            training=state.training,
            forts=state.forts,
            losses=state.losses,
            budget=state.defense_budget,
        ),
        foreign=desk(state),
        development=dict(
            schools=state.schools,
            housing=state.housing,
            industry=state.industry,
            reforms=state.reforms,
            population=state.population,
            territory=state.territory,
        ),
        economy=economy_view(state),
        treasury=state.treasury,
        factories=state.factories,
        roads=state.roads,
        seconds=world.game_us / SECOND,
        paused=world.paused,
        slots=world.slots,
        limit=LIMIT,
        research=catalog(state),
        catalog=CATALOG,
        active=[serialize(i) for i in active],
        history=[serialize(i) for i in past.limit(50)],
    )


def apply(command):
    result = []
    tick(lambda world: result.append(command(owner(), world)))
    return result[0]


@actions.post("")
def create():
    data = request.get_json()
    if not isinstance(data, dict) or set(data) != {"kind", "key"}:
        abort(400)
    kind, key = data["kind"], data["key"]
    if (
        not isinstance(kind, str)
        or (kind not in CATALOG and kind not in {"tech_" + code for code in TREE})
        or not isinstance(key, str)
        or not re.fullmatch(r"[a-f0-9]{32}", key)
    ):
        abort(400)
    return apply(lambda state, world: order(state, kind, key, world))


@actions.post("/<int:ident>/cancel")
def revoke(ident):
    if not 0 < ident < 2**63:
        abort(400)
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or set(data) - {"expected"}:
        abort(400)
    return apply(lambda state, world: cancel(state, ident, world, data.get("expected")))


@actions.post("/economy")
def economy_command():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400)
    return apply(lambda state, world: transact(state, world, data))


@actions.post("/mission")
def mission():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400)
    return apply(lambda state, world: dispatch(state, world, data))


@actions.post("/argo")
def argo():
    data = request.get_json()
    if not isinstance(data, dict) or set(data) != {"cmd"}:
        abort(400)
    return apply(lambda state, world: interact(state, world, data["cmd"]))
