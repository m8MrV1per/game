from flask import Blueprint, render_template

from core.world_state import snapshot

routes = Blueprint("routes", __name__)


@routes.get("/")
def index():
    return render_template("index.html")


@routes.get("/api/state")
def state():
    return snapshot()


@routes.get("/api/atlas")
def atlas():
    from database import db
    from game_time import DAY
    from models import GameWorld, Offer, State

    fields = (
        "charter",
        "region",
        "name",
        "population",
        "territory",
        "schools",
        "roads",
        "factories",
        "reforms",
        "industry",
        "housing",
    )
    states = State.query.filter(State.region.is_not(None)).order_by(State.region).all()
    from models import Relation
    wars = {i for pair in db.session.query(Relation.left,Relation.right).filter_by(status="war") for i in pair}
    locations = {s.id: s.region for s in states}
    now = db.session.get(GameWorld, 1).game_us
    trades = (
        Offer.query.filter(Offer.status == "sold", Offer.closed > now - 3 * DAY)
        .order_by(Offer.closed.desc(), Offer.id.desc())
        .limit(30)
    )
    links = sorted(
        {
            (locations[o.seller], locations[o.buyer])
            for o in trades
            if o.seller in locations and o.buyer in locations
        }
    )
    return dict(
        states=[dict({key: getattr(s, key) for key in fields},atWar=s.id in wars) for s in states], links=links
    )
