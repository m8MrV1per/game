import sqlite3

from app import create_app
from database import db
from models import GameWorld


def test_legacy(settings, tmp_path):
    with sqlite3.connect(tmp_path / "test.db") as conn:
        conn.executescript("CREATE TABLE game_world(id INTEGER PRIMARY KEY,name TEXT,created_at DATETIME);"
                           "INSERT INTO game_world VALUES(1,'Existing',NULL);")
    conn.close()
    for _ in range(2):
        app = create_app(settings)
        with app.app_context():
            assert GameWorld.query.one().name == "Existing"
            db.session.remove()
            db.engine.dispose()
