import os
import secrets
from datetime import timedelta

from game_time import now_us


class Config:
    SQLALCHEMY_DATABASE_URI = "sqlite:///game.db"
    SECRET_KEY = secrets.token_hex(32)
    ADMIN_HASH = os.getenv("WORLD_ADMIN_HASH")
    CATCH_UP = os.getenv("WORLD_CATCH_UP", "1") != "0"
    CLOCK = staticmethod(now_us)
    SESSION_COOKIE_SAMESITE = "Strict"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=4)
    MAX_CONTENT_LENGTH = 8192
