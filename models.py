from datetime import datetime, timezone

from database import db


def utc():
    return datetime.now(timezone.utc)


class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    login_key = db.Column(db.Text, unique=True)
    password_hash = db.Column(db.Text)
    banned = db.Column(db.Boolean, nullable=False, default=False)
    score = db.Column(db.Integer, default=0)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utc)


class State(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    player_id = db.Column(db.ForeignKey("player.id"), unique=True)
    name_key = db.Column(db.Text, unique=True)
    population = db.Column(db.Integer, default=1000000)
    food = db.Column(db.Integer, default=120, nullable=False)
    goods = db.Column(db.Integer, default=60, nullable=False)
    tax = db.Column(db.Integer, default=20, nullable=False)
    investment = db.Column(db.Integer, default=0, nullable=False)
    capital = db.Column(db.Integer, default=0, nullable=False)
    stability = db.Column(db.Integer, default=80, nullable=False)
    ledger = db.Column(db.JSON, default=list, nullable=False)
    region = db.Column(db.Integer, unique=True)
    forces = db.Column(db.Integer, default=20, nullable=False)
    forts = db.Column(db.Integer, default=0, nullable=False)
    training = db.Column(db.Integer, default=0, nullable=False)
    losses = db.Column(db.Integer, default=0, nullable=False)
    defense_budget = db.Column(db.Integer, default=0, nullable=False)
    charter = db.Column(db.String(16), nullable=False, default="republic")
    tech = db.Column(db.JSON, default=dict, nullable=False)
    schools = db.Column(db.Integer, default=0, nullable=False)
    reforms = db.Column(db.Integer, default=0, nullable=False)
    industry = db.Column(db.Integer, default=0, nullable=False)
    housing = db.Column(db.Integer, default=0, nullable=False)
    factories = db.Column(db.Integer, default=0, nullable=False)
    roads = db.Column(db.Integer, default=0, nullable=False)
    treasury = db.Column(db.Integer, default=10000)
    territory = db.Column(db.Integer, default=50000)
    created_at = db.Column(db.DateTime, default=utc)


class GameWorld(db.Model):
    __table_args__ = (db.CheckConstraint("id = 1"),)
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=utc)
    slots = db.Column(db.Integer, default=2, nullable=False)
    game_us = db.Column(db.BigInteger, nullable=False, default=0)
    anchor_us = db.Column(db.BigInteger, nullable=False)
    paused = db.Column(db.Boolean, nullable=False, default=False)
    announcement = db.Column(db.Text, default="")


class GameLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=utc)
    player_id = db.Column(db.ForeignKey("player.id"))
    state_id = db.Column(db.ForeignKey("state.id"))
    player = db.relationship("Player", backref="logs")
    state = db.relationship("State", backref="logs")


class ScheduledEvent(db.Model):
    __table_args__ = (db.Index("due", "status", "due_us", "id"),)
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(40), nullable=False)
    due_us = db.Column(db.BigInteger, nullable=False)
    payload = db.Column(db.JSON, nullable=False)
    status = db.Column(db.String(16), default="pending", nullable=False)
    created_at = db.Column(db.DateTime, default=utc)
    processed_at = db.Column(db.DateTime)
    attempts = db.Column(db.Integer, default=0)
    error = db.Column(db.Text)


class Action(db.Model):
    __table_args__ = (
        db.UniqueConstraint("state_id", "request_key"),
        db.Index("state_queue", "state_id", "status", "id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    state_id = db.Column(db.ForeignKey("state.id"), nullable=False)
    request_key = db.Column(db.String(64), nullable=False)
    kind = db.Column(db.String(40), nullable=False)
    terms = db.Column(db.JSON, nullable=False)
    status = db.Column(db.String(16), nullable=False)
    ordered = db.Column(db.BigInteger, nullable=False)
    started = db.Column(db.BigInteger)
    due = db.Column(db.BigInteger)
    ended = db.Column(db.BigInteger)
    event_id = db.Column(db.ForeignKey("scheduled_event.id"), unique=True)
    refund = db.Column(db.Integer, default=0)


class Offer(db.Model):
    __table_args__ = (db.UniqueConstraint("seller", "request_key"),)
    id = db.Column(db.Integer, primary_key=True)
    seller = db.Column(db.ForeignKey("state.id"), nullable=False)
    buyer = db.Column(db.ForeignKey("state.id"))
    request_key = db.Column(db.String(32), nullable=False)
    resource = db.Column(db.String(10), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="open", index=True)
    created = db.Column(db.BigInteger, nullable=False)
    closed = db.Column(db.BigInteger)


class Relation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    left = db.Column(db.ForeignKey("state.id"), nullable=False)
    right = db.Column(db.ForeignKey("state.id"), nullable=False)
    __table_args__ = (db.UniqueConstraint("left", "right"),)
    status = db.Column(db.String(16), default="neutral")
    proposal = db.Column(db.String(16))
    proposer = db.Column(db.Integer)
    score = db.Column(db.Integer, default=0)


class Bulletin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    at = db.Column(db.BigInteger, nullable=False)
    body = db.Column(db.Text, nullable=False)
    sender = db.Column(db.Integer)
    recipient = db.Column(db.Integer)


class Mission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender = db.Column(db.ForeignKey("state.id"), nullable=False)
    target = db.Column(db.ForeignKey("state.id"), nullable=False)
    key = db.Column(db.String(32), nullable=False)
    kind = db.Column(db.String(32), nullable=False)
    body = db.Column(db.Text)
    due = db.Column(db.BigInteger)
    status = db.Column(db.String(16), default="pending")
    __table_args__ = (db.UniqueConstraint("sender", "key"),)


class Intelligence(db.Model):
    __table_args__ = (db.CheckConstraint("id = 1"),)
    id = db.Column(db.Integer, primary_key=True)
    memory = db.Column(db.JSON, nullable=False)
