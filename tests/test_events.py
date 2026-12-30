from concurrent.futures import ThreadPoolExecutor

from core.game_engine import tick
from database import db
from models import GameLog, GameWorld, ScheduledEvent
from services.event_service import schedule


def test_queue(app, clock):
    tick(lambda w: schedule(w, "second", 2))
    tick(lambda w: schedule(w, "first", 1))
    tick(lambda w: db.session.add(ScheduledEvent(kind="bad", due_us=1, payload={})))
    clock[0] += 5000000

    def worker(_):
        with app.app_context():
            tick()

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(worker, range(3)))
    assert ScheduledEvent.query.filter_by(status="completed").count() == 2
    assert ScheduledEvent.query.filter_by(status="failed").one().attempts == 1
    assert GameLog.query.filter(GameLog.message.like("%#%")).count() == 3
    assert db.session.get(GameWorld,1).announcement == "second"
