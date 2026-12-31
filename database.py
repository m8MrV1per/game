from contextlib import contextmanager

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()


@contextmanager
def transaction():
    try:
        # Serialize SQLite writers before reading the current world.
        db.session.execute(text("BEGIN IMMEDIATE"))
        from flask import has_request_context,session
        if has_request_context() and session.get("player_id"):
            from services.winter import read
            from flask import abort
            if session.get("epoch","")!=read().get("epoch",""):
                abort(409)
        yield
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    finally:
        db.session.remove()
