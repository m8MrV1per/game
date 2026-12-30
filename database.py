from contextlib import contextmanager

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()


@contextmanager
def transaction():
    try:
        # Serialize SQLite writers before reading the current world.
        db.session.execute(text("BEGIN IMMEDIATE"))
        yield
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    finally:
        db.session.remove()
