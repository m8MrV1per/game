import threading
import time

from flask import current_app

from core.event_scheduler import process
from database import db, transaction
from game_time import DAY, advance
from models import GameWorld
from services.event_service import log


def tick(command=None, startup=False):
    with transaction():
        world = db.session.get(GameWorld, 1)
        now = current_app.config["CLOCK"]()
        before = world.game_us // DAY
        if startup and not current_app.config["CATCH_UP"]:
            world.anchor_us = now
        from services.control import rules
        settings = rules()
        if startup:
            settings.speed = 1
        from services.winter import Festival
        festival=db.session.get(Festival,1)
        if startup and festival and festival.data["enabled"]:
            world.anchor_us=now
        advance(world, now, settings.speed)
        process(world, before)
        if world.game_us // DAY > before:
            log(f"Прошло игровых дней • {world.game_us // DAY - before}")
        from services.winter import heartbeat
        heartbeat(world,startup)
        if command:
            command(world)
        if startup:
            from models import Intelligence

            ai = db.session.get(Intelligence, 1)
            if ai.memory.get("skip_upgrade"):
                ai.memory = {**ai.memory, "skip_upgrade": False}
            log("Движок запущен")
    current_app.extensions["heartbeat"] = time.monotonic()


def run(app, stop):
    while not stop.wait(0.5):
        with app.app_context():
            try:
                tick()
                from realtime import broadcast

                broadcast()
            except Exception:
                app.logger.exception("Ошибка обновления мира")


def start(app):
    stop = threading.Event()
    if app.config.get("OLLAMA_URL"):
        from services.ollama_manager import Manager

        app.extensions["advisor"] = Manager(app.config["OLLAMA_URL"], stop)
    thread = threading.Thread(target=run, args=(app, stop), daemon=True)
    thread.start()
    return stop, thread
