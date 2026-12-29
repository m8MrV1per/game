from sqlalchemy import Column, Integer, String, Boolean, DateTime
from database import db

class Player(db.Model):
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    score = Column(Integer)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

class State(db.Model):
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    player_id = Column(Integer, db.ForeignKey('player.id'))
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

class GameWorld(db.Model):
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

class GameLog(db.Model):
    id = Column(Integer, primary_key=True)
    message = Column(String(500))
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    player_id = Column(Integer, db.ForeignKey('player.id'))
    state_id = Column(Integer, db.ForeignKey('state.id'))

    player = db.relationship('Player', backref='logs')
    state = db.relationship('State', backref='logs')