import re

from database import db
from models import Offer, State
from services.event_service import log

RESOURCES = ("food", "goods")


def forecast(s):
    people = max(1, (s.population + 99999) // 100000)
    workers = min(
        s.population * 6 // 10, (s.population * (40 + s.stability // 4)) // 100
    )
    workers += s.population * (s.schools + s.tech.get("medicine", 0)) * 2 // 100
    plants = min(s.factories, workers // 30000)
    productivity = (
        100 + min(s.roads, 20) * 3 + s.capital // 100 - max(0, s.tax - 20) * 2
    )
    productivity += 5 * s.tech.get("transport", 0) + 10 * s.tech.get("automation", 0)
    productivity = productivity * min(100, 60 + s.stability // 2) // 100
    harvest = (people * 2 + 4) * productivity // 100
    output = (
        (people + plants * (8 + 3 * s.industry + 2 * s.tech.get("production", 0)))
        * productivity
        // 100
    )
    food_need, goods_need = people * 2, people
    shortage = max(0, food_need - s.food - harvest) + max(
        0, goods_need - s.goods - output
    )
    income = (workers // 600 + plants * 400) * s.tax // 100
    income = income * (100 + 5 * s.tech.get("it", 0)) // 100
    expenses = (
        people * 20 * (100 - 5 * s.reforms - 5 * s.tech.get("energy", 0)) // 100
        + plants * 30
    )
    spending = (
        min(
            s.defense_budget,
            max(0, s.treasury + income - expenses),
            max(0, 200 - s.forces) * 50,
        )
        // 50
        * 50
    )
    expenses += spending
    invested = min(
        s.investment, max(0, s.treasury + income - expenses), 5000 - s.capital
    )
    return dict(
        spending=spending,
        workers=workers,
        harvest=harvest,
        output=output,
        food_need=food_need,
        goods_need=goods_need,
        shortage=shortage,
        income=income,
        expenses=expenses,
        invested=invested,
        net=income - expenses - invested,
    )


def settle(start, end):
    from services.intelligence import advance_ai

    states = State.query.order_by(State.id).all()
    if not states:
        return
    from services.winter import read
    season=read()
    family=season["enabled"] and season.get("family")
    history = {s.id: list(s.ledger) for s in states}
    for day in range(start + 1, end + 1):
        for s in states:
            rows = history[s.id]
            if family:
                s.food=max(120,s.food)
                s.goods=max(60,s.goods)
                s.treasury=max(1000,s.treasury)
            f = forecast(s)
            s.food = max(0, s.food + f["harvest"] - f["food_need"])
            s.goods = max(0, s.goods + f["output"] - f["goods_need"])
            s.forces += f["spending"] // 50
            s.capital += f["invested"]
            unpaid = max(0, -s.treasury - f["net"])
            s.treasury = max(0, s.treasury + f["net"])
            delta = (
                1
                - max(0, s.tax - 20) // 5
                - min(6, f["shortage"])
                - (3 if unpaid else 0)
            )
            s.stability = min(100, max(0, s.stability + delta))
            if day > end - 30:
                rows.append(dict(day=day, balance=s.treasury, unpaid=unpaid, **f))
        from services.society import daily
        daily(states, day)
        advance_ai(states, day)
        from services.control import close_day
        changes = close_day(states, day)
        if changes and day > end - 30:
            for s in states:
                history[s.id][-1]["demography"] = changes[s.id]
    for s in states:
        s.ledger = history[s.id][-30:]


def overview(state):
    rows = (
        db.session.query(Offer, State.name)
        .join(State, Offer.seller == State.id)
        .filter(Offer.status == "open")
        .order_by(Offer.id)
    )
    offers = [
        dict(
            id=o.id,
            resource=o.resource,
            quantity=o.quantity,
            price=o.price,
            name=name,
            mine=o.seller == state.id,
        )
        for o, name in rows
    ]
    return dict(
        food=state.food,
        goods=state.goods,
        tax=state.tax,
        investment=state.investment,
        capital=state.capital,
        stability=state.stability,
        ledger=state.ledger,
        forecast=forecast(state),
        offers=offers,
    )


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def transact(s, world, data):
    if world.paused:
        return {"error": "Мир на паузе"}, 409
    cmd = data.get("cmd")
    invalid = {"error": "Проверьте параметры операции"}, 400
    if cmd == "defense":
        if (
            set(data) != {"cmd", "budget"}
            or not integer(data["budget"], 0, 250)
            or data["budget"] % 50
        ):
            return invalid
        s.defense_budget = data["budget"]
        return {"message": "Бюджет обороны обновлён"}, 200
    if cmd == "policy":
        if (
            set(data) != {"cmd", "tax", "investment"}
            or not integer(data["tax"], 5, 40)
            or not integer(data["investment"], 0, 300)
        ):
            return invalid
        s.tax, s.investment = data["tax"], data["investment"]
        return {"message": "Бюджет принят на следующий расчёт"}, 200
    if cmd == "sell":
        if set(data) != {"cmd", "resource", "quantity", "price", "key"}:
            return invalid
        resource, qty, price, key = (
            data[k] for k in ("resource", "quantity", "price", "key")
        )
        if (
            resource not in RESOURCES
            or not integer(qty, 1, 10000)
            or not integer(price, 1, 1000000)
            or not isinstance(key, str)
            or not re.fullmatch("[a-f0-9]{32}", key)
        ):
            return invalid
        own = Offer.query.filter_by(seller=s.id)
        old = own.filter_by(request_key=key).first()
        if old:
            if (old.resource, old.quantity, old.price) != (resource, qty, price):
                return {"error": "Ключ уже использован"}, 409
            return {"message": "Заказ уже принят"}, 200
        if own.filter_by(status="open").count() >= 5 or getattr(s, resource) < qty:
            return {"error": "Не хватает запасов или открыто пять лотов"}, 409
        setattr(s, resource, getattr(s, resource) - qty)
        db.session.add(
            Offer(
                seller=s.id,
                resource=resource,
                quantity=qty,
                price=price,
                request_key=key,
                created=world.game_us,
            )
        )
        return {"message": "Лот выставлен, товар зарезервирован"}, 201
    if (
        cmd not in ("buy", "withdraw")
        or set(data) != {"cmd", "id"}
        or not integer(data["id"], 1, 2**63 - 1)
    ):
        return invalid
    lot = db.session.get(Offer, data["id"])
    if not lot or lot.status != "open":
        return {"error": "Лот недоступен"}, 409
    if cmd == "buy":
        if lot.seller == s.id or s.treasury < lot.price:
            return {"error": "Покупка недоступна"}, 409
        from services.diplomacy import relation

        link = relation(s.id, lot.seller)
        if link.status in ("sanction", "war"):
            return {"error": "Торговля приостановлена"}, 409
        link.score = min(100, link.score + 1)
        seller = db.session.get(State, lot.seller)
        # Joint logistics grant on eligible trades, limited by the lot size.
        bonus = 0
        if link.status == "pact":
            from game_time import DAY

            recent = Offer.query.filter(
                Offer.seller == lot.seller,
                Offer.status == "sold",
                Offer.closed >= world.game_us // DAY * DAY,
            ).first()
            if not recent:
                bonus = min(50, lot.quantity, lot.price // 20)
        seller.treasury += lot.price + bonus
        s.treasury -= lot.price
        lot.buyer, lot.status = s.id, "sold"
        log(f"Лот №{lot.id} • {seller.name} → {s.name} • {lot.price}")
    else:
        if lot.seller != s.id:
            return {"error": "Чужой лот"}, 403
        lot.status = "withdrawn"
    setattr(s, lot.resource, getattr(s, lot.resource) + lot.quantity)
    lot.closed = world.game_us
    return {"message": "Товар поступил на склад"}, 200
