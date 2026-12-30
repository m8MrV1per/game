import time

from flask import current_app

from database import db
from game_time import SECOND, calendar
from models import GameLog, GameWorld, ScheduledEvent


def snapshot(private=False):
    world = db.session.get(GameWorld, 1)
    result = dict(name=world.name, calendar=calendar(world.game_us),
                  seconds=world.game_us // SECOND, paused=world.paused,
                  announcement=world.announcement)
    if private:
        result["alive"] = time.monotonic() - current_app.extensions.get("heartbeat", -100) < 3
        result["logs"] = [f"{row.timestamp:%d.%m %H:%M:%S} UTC   {row.message}"
                          for row in GameLog.query.order_by(GameLog.id.desc()).limit(50)]
        result["queue"] = [f"#{row.id}   {calendar(row.due_us)}   {row.payload}"
                           for row in ScheduledEvent.query.filter_by(status="pending")
                           .order_by(ScheduledEvent.due_us, ScheduledEvent.id).limit(50)]
    return result
