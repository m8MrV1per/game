import pytest

from app import create_app
from core.game_engine import tick
from database import db
from models import GameWorld
from services.admin_service import set_pause
from services.event_service import schedule


@pytest.mark.parametrize("paused,catch_up", [(True,True),(False,True),(False,False)])
def test_restart(app, settings, clock, paused, catch_up):
    tick(lambda w: schedule(w, "hello", 2))
    clock[0] += 2500000
    tick(lambda w: set_pause(w, paused))
    clock[0] += 2500000
    other = create_app(dict(settings, CATCH_UP=catch_up))
    with other.app_context():
        tick(startup=True)
        world = GameWorld.query.one()
        assert world.paused == paused
        assert bool(world.announcement) == (catch_up and not paused)
        tick(lambda w: set_pause(w, False))
        clock[0] += 2500000
        tick()
        assert GameWorld.query.one().game_us == (3 if catch_up and not paused else 2)*3600000000
        db.session.remove()
        db.engine.dispose()
