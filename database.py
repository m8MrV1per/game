from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from models import Player, State, GameWorld, GameLog

 db = SQLAlchemy()

def init_db(app):
    db.init_app(app)
    db.create_all()

    # Create default game world if it doesn't exist
    game_world = GameWorld.query.first()
    if not game_world:
        game_world = GameWorld(name="Main World")
        db.session.add(game_world)
        db.session.commit()