import pytest

from core.game_engine import tick
from database import db
from game_time import DAY, HOUR, SECOND
from models import GameWorld


@pytest.mark.parametrize("delta,expected", [(2500000,HOUR),(60*SECOND,DAY),
                                           (300*SECOND,5*DAY),(21900*SECOND,365*DAY)])
def test_rate(app, clock, delta, expected):
    clock[0] += delta
    tick()
    tick()
    assert db.session.get(GameWorld,1).game_us == expected
