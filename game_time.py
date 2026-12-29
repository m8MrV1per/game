import time
from datetime import datetime
from database import db
from models import Player, State, GameWorld, GameLog

class GameTime:
    def __init__(self):
        self.start_time = time.time()
        self.is_paused = False
        self.world = GameWorld.query.first()
        self.log = GameLog(
            message="Game started at {datetime.now().isoformat()}",
            timestamp=datetime.now(),
            player_id=1,
            state_id=1
        )
        db.session.add(self.log)
        db.session.commit()

    def tick(self):
        if not self.is_paused:
            elapsed = time.time() - self.start_time
            if elapsed >= 60:
                self.world.time += 1
                db.session.commit()
                self.log = GameLog(
                    message=f"Game day {self.world.time} started at {datetime.now().isoformat()}",
                    timestamp=datetime.now(),
                    player_id=1,
                    state_id=1
                )
                db.session.add(self.log)
                db.session.commit()
                self.start_time = time.time()

    def pause(self):
        self.is_paused = True
        self.log = GameLog(
            message="Game paused at {datetime.now().isoformat()}",
            timestamp=datetime.now(),
            player_id=1,
            state_id=1
        )
        db.session.add(self.log)
        db.session.commit()

    def resume(self):
        self.is_paused = False
        self.log = GameLog(
            message=f"Game resumed at {datetime.now().isoformat()}",
            timestamp=datetime.now(),
            player_id=1,
            state_id=1
        )
        db.session.add(self.log)
        db.session.commit()