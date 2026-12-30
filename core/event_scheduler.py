from database import db
from game_time import DAY
from models import ScheduledEvent, utc
from services.diplomacy import deliver
from services.economy import settle
from services.event_service import log
from services.projects import complete


def process(world, day):
    # A completion can schedule another already-due event during catch-up.
    while True:
        event = (
            ScheduledEvent.query.filter_by(status="pending")
            .filter(ScheduledEvent.due_us <= world.game_us)
            .order_by(ScheduledEvent.due_us, ScheduledEvent.id)
            .first()
        )
        # Settle the prior day before applying any midnight completion.
        boundary = (event.due_us if event else world.game_us) // DAY
        if boundary > day:
            settle(day, boundary)
            day = boundary
        if event is None:
            return
        event.attempts += 1
        try:
            with db.session.begin_nested():
                if event.kind == "project":
                    complete(event)
                elif event.kind == "mission":
                    deliver(event)
                elif event.kind == "phenomenon":
                    from services.control import trigger
                    trigger(event)
                elif event.kind == "notice":
                    message = event.payload["message"]
                    if not isinstance(message, str) or not 1 <= len(message) <= 240:
                        raise ValueError("Некорректное объявление")
                    world.announcement = message
                    log(f"Опубликовано #{event.id} • {message}")
                else:
                    raise ValueError("Неизвестный тип события")
                event.status = "completed"
        except (KeyError, TypeError, ValueError) as exc:
            event.status = "failed"
            event.error = str(exc)
            if event.kind == "project":
                complete(event, failed=True)
            log(f"Ошибка события #{event.id}")
        event.processed_at = utc()
