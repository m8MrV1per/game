from database import db
from game_time import HOUR
from models import GameLog, ScheduledEvent


def log(message):
    db.session.add(GameLog(message=message))


def schedule(world, message, hours):
    if type(hours) is not int or not 1 <= hours <= 8760:
        raise ValueError("Укажите от 1 до 8760 игровых часов")
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 240:
        raise ValueError("Введите от 1 до 240 символов")
    db.session.add(ScheduledEvent(kind="notice", due_us=world.game_us + hours * HOUR,
                                  payload={"message": message.strip()}))
    log("Запланировано объявление")
