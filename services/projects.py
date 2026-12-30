from database import db
from game_time import HOUR
from models import Action, GameWorld, ScheduledEvent, State, utc
from services.event_service import log
from services.technology import catalog

LIMIT = 10
CATALOG = {
    "mobilize": dict(
        name="Мобилизация",
        hours=18,
        cost=750,
        effect="forces",
        amount=15,
        label="+15 сил · −3 стабильности",
        cancel=True,
    ),
    "fort": dict(
        name="Оборонный округ",
        hours=30,
        cost=1200,
        effect="forts",
        amount=1,
        label="+12 защиты",
        cancel=True,
        limit=8,
    ),
    "drill": dict(
        name="Подготовка сил",
        hours=24,
        cost=950,
        effect="training",
        amount=1,
        label="+8 к силе при наличии войск",
        cancel=True,
        limit=6,
    ),
    "school": dict(
        name="Школьный округ",
        hours=36,
        cost=1500,
        effect="schools",
        amount=1,
        label="+2 п. п. занятости",
        cancel=True,
        limit=5,
    ),
    "district": dict(
        name="Жилой район",
        hours=48,
        cost=1800,
        effect="housing",
        amount=1,
        label="+50 000 жителей",
        cancel=True,
        limit=10,
    ),
    "modernize": dict(
        name="Модернизация",
        hours=54,
        cost=2000,
        effect="industry",
        amount=1,
        label="+3 товара в день на завод до поправок · нужен завод",
        cancel=True,
        limit=5,
    ),
    "reform": dict(
        name="Реформа управления",
        hours=60,
        cost=2200,
        effect="reforms",
        amount=1,
        label="−5% базовых расходов",
        cancel=True,
        limit=4,
    ),
    "road": dict(
        name="Дорожная сеть",
        hours=24,
        cost=1000,
        effect="roads",
        amount=1,
        label="+1 к инфраструктуре",
        cancel=True,
    ),
    "factory": dict(
        name="Завод",
        hours=72,
        cost=3000,
        effect="factories",
        amount=1,
        label="+1 завод",
        cancel=True,
    ),
    "contract": dict(
        name="Госконтракт",
        hours=12,
        cost=0,
        effect="treasury",
        amount=500,
        label="+500 в казну · без отмены",
        cancel=False,
    ),
}


def fill(state_id, at):
    queue = Action.query.filter_by(state_id=state_id)
    free = (
        db.session.get(GameWorld, 1).slots
        - queue.filter_by(status="processing").count()
    )
    for item in (
        queue.filter_by(status="pending").order_by(Action.id).limit(max(0, free))
    ):
        item.status = "processing"
        item.started = at
        item.due = at + item.terms["hours"] * HOUR
        event = ScheduledEvent(
            kind="project", due_us=item.due, payload={"action": item.id}
        )
        db.session.add(event)
        db.session.flush()
        item.event_id = event.id


def order(state, kind, key, world):
    queue = Action.query.filter_by(state_id=state.id)
    previous = queue.filter_by(request_key=key).first()
    if previous:
        if previous.kind != kind:
            return {"error": "Ключ использован для другого проекта"}, 409
        return {"id": previous.id}, 200
    if world.paused:
        return {"error": "Мир на паузе"}, 409
    terms = CATALOG.get(kind) or catalog(state)[kind]
    if terms["effect"] == "research":
        if any(not state.tech.get(dep) for dep in terms["requires"]):
            return {"error": "Сначала завершите предыдущие исследования"}, 409
        if (
            terms["level"] >= 3
            or queue.filter(
                Action.kind == kind, Action.status.in_(("pending", "processing"))
            ).first()
        ):
            return {"error": "Уже исследуется или достигнут предел"}, 409
    if queue.filter(Action.status.in_(("pending", "processing"))).count() >= LIMIT:
        return {"error": "Очередь заполнена"}, 409
    if kind == "modernize" and not state.factories:
        return {"error": "Сначала постройте завод"}, 409
    if "limit" in terms and terms["effect"] != "research":
        pending = queue.filter(
            Action.kind == kind, Action.status.in_(("pending", "processing"))
        ).count()
        if getattr(state, terms["effect"]) + pending >= terms["limit"]:
            return {"error": "Достигнут предел развития с учётом очереди"}, 409
    if state.treasury < terms["cost"]:
        return {"error": "Недостаточно средств"}, 409
    state.treasury -= terms["cost"]
    item = Action(
        state_id=state.id,
        kind=kind,
        terms=dict(terms),
        ordered=world.game_us,
        status="pending",
        request_key=key,
    )
    db.session.add(item)
    db.session.flush()
    fill(state.id, world.game_us)
    log(f"{state.name} • заказ #{item.id} • {terms['name']}")
    return {"id": item.id}, 201


def cancel(state, ident, world, expected=None):
    item = Action.query.filter_by(state_id=state.id, id=ident).first()
    if not item:
        return {"error": "Проект не найден"}, 404
    if item.status == "cancelled":
        return {"refund": item.refund}, 200
    if (
        world.paused
        or item.status not in ("pending", "processing")
        or not item.terms["cancel"]
    ):
        return {"error": "Отмена недоступна"}, 409
    refund = item.terms["cost"] // (2 if item.status == "processing" else 1)
    if expected is not None and refund != expected:
        return {"error": "Проект уже начат. Проверьте сумму возврата."}, 409
    item.refund = refund
    if item.status == "processing":
        event = db.session.get(ScheduledEvent, item.event_id)
        event.status = "cancelled"
        event.processed_at = utc()
    state.treasury += item.refund
    item.status = "cancelled"
    item.ended = world.game_us
    fill(state.id, world.game_us)
    log(f"{state.name} • отмена #{ident} • возврат {item.refund}")
    return {"refund": item.refund}, 200


def complete(event, failed=False):
    item = Action.query.filter_by(event_id=event.id, status="processing").one_or_none()
    if not item:
        if failed:
            return
        raise ValueError("Нет активного проекта")
    state = db.session.get(State, item.state_id)
    if failed:
        item.status = "failed"
        item.refund = item.terms["cost"]
        state.treasury += item.refund
    else:
        effect = item.terms["effect"]
        if (
            effect
            not in (
                "roads",
                "factories",
                "treasury",
                "housing",
                "reforms",
                "schools",
                "industry",
                "forces",
                "forts",
                "training",
                "research",
            )
            or event.payload["action"] != item.id
        ):
            raise ValueError("Ошибка параметров проекта")
        if effect == "research":
            code = item.kind[5:]
            state.tech = {**state.tech, code: item.terms["level"] + 1}
        else:
            setattr(state, effect, getattr(state, effect) + item.terms["amount"])
        if effect == "forces":
            state.stability = max(0, state.stability - 3)
        if effect == "housing":
            state.population += 50000
        item.status = "completed"
        log(f"{state.name} • готово #{item.id} • {item.terms['name']}")
    item.ended = event.due_us
    fill(state.id, event.due_us)
