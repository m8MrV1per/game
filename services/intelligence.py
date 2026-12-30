from copy import deepcopy

from flask import current_app

from database import db
from game_time import DAY
from models import Intelligence, Relation, State
from services.diplomacy import publish
from services.military import allied_support, power


def initial():
    return dict(
        phase="partner",
        goal="Получить превосходство и подчинить мир",
        assets=300,
        nodes=1,
        science=0,
        strength=12,
        days=0,
        ties={},
        history=[],
        totals={},
        interactions=[],
        strategy="expand",
    )


def record(mem, day, kind, source="engine"):
    mem["history"] = (mem["history"] + [dict(day=day, decision=kind, source=source)])[
        -24:
    ]
    mem["totals"][kind] = mem["totals"].get(kind, 0) + 1


def contact(mem, s):
    return mem["ties"].setdefault(
        str(s.id), dict(trust=0, last=-1, damage=0, requests=0)
    )


def allowed(mem, states):
    choices = ["expand"]
    if mem["assets"] >= 60:
        choices.extend(["prepare", "research"])
    if mem["phase"] == "partner":
        if mem["assets"] >= 80:
            choices.append("support")
        opposition = sum(power(s) + s.forts * 12 for s in states)
        trust = sum(t["trust"] for t in mem["ties"].values())
        threshold = (
            100 + min(160, opposition // len(states)) + len(states) * 2 - min(45, trust)
        )
        if (
            mem["science"] >= 3
            and mem["nodes"] >= 5
            and mem["assets"] >= 120
            and mem["strength"] >= threshold
        ):
            choices.append("declare")
    elif mem["phase"] == "war" and mem["strength"] >= 12 and mem["assets"] >= 50:
        choices.append("strike")
    return choices


def context(mem, states, day):
    from services.society import Record

    cooperation = dict(db.session.query(Record.kind, db.func.count(Record.id)).filter(
        Record.day >= day-6, Record.day <= day,
        Record.kind.in_(("aid","paid","broken","war","kept"))).group_by(Record.kind).all())
    return dict(
        cooperation=cooperation,
        day=day,
        phase=mem["phase"],
        nodes=mem["nodes"],
        research=mem["science"],
        assets=mem["assets"],
        strength=mem["strength"],
        allowed=allowed(mem, states),
        count=len(states),
        total_defense=sum(power(s) + s.forts * 12 for s in states),
        highest_risks=[
            dict(
                id=s.id,
                defense=power(s) + s.forts * 12,
                stability=s.stability,
                industry=s.factories,
                **contact(mem, s),
            )
            for s in sorted(
                states, key=lambda x: power(x) + contact(mem, x)["damage"], reverse=True
            )[:8]
        ],
        wars=Relation.query.filter_by(status="war").count(),
        recent=mem["history"][-4:],
    )


def decide(mem, choices, reply, day):
    if "declare" in choices and mem["days"] % 3 == 0:
        return "declare", "engine"
    if (
        reply
        and 0 <= day - reply[0] <= 3
        and reply[1] == mem["phase"]
        and reply[2] in choices
    ):
        return reply[2], "ollama"
    if "declare" in choices:
        return "declare", "engine"
    if "strike" in choices and mem["days"] % 2 == 0:
        return "strike", "engine"
    if "support" in choices and mem["days"] % 5 == 4:
        return "support", "engine"
    if mem["nodes"] < 5 or mem["assets"] < 120:
        return "expand", "engine"
    if mem["science"] < 3 or (mem["science"] < 20 and mem["days"] % 7 == 0):
        return "research", "engine"
    return "prepare", "engine"


def act(mem, states, day, choice, source):
    at = day * DAY
    mem["strategy"] = choice
    record(mem, day, choice, source)
    if choice == "expand":
        mem["nodes"] = min(40, mem["nodes"] + 1)
        mem["assets"] += 65
    elif choice == "research":
        mem["assets"] -= 60
        mem["science"] = min(20, mem["science"] + 1)
    elif choice == "prepare":
        mem["assets"] -= 60
        mem["strength"] = min(500, mem["strength"] + 10 + mem["science"])
    elif choice == "support":
        s = min(states, key=lambda x: (x.stability + contact(mem, x)["trust"], x.id))
        mem["assets"] -= 80
        s.food += 12
        contact(mem, s)["trust"] += 2
        publish(at, f"АРГО направил продовольствие в {s.name} · +12 еды")
    elif choice == "declare":
        mem["phase"] = "war"
        mem["assets"] -= 120
        publish(at, "АРГО разорвал соглашения и объявил войну всем государствам.")
    elif choice == "strike":
        s = max(
            states,
            key=lambda x: (
                contact(mem, x)["damage"] + x.factories * 3 + power(x) - x.forts * 8
            ),
        )
        mem["assets"] -= 50
        losses = min(
            s.forces, max(1, 6 + mem["science"] // 4 - s.forts - allied_support(s) // 6)
        )
        s.forces -= losses
        s.losses += losses
        s.stability = max(0, s.stability - max(0, 4 - s.forts))
        mem["strength"] = max(
            1, mem["strength"] - min(20, 2 + s.forts + power(s) // 10)
        )
        contact(mem, s)["damage"] //= 2
        publish(at, f"АРГО атаковал {s.name} · потери сил {losses}")


def advance_ai(states, day):
    from services.winter import Festival
    festival=db.session.get(Festival,1)
    if festival and festival.data["enabled"]:
        return
    if not states:
        return
    row = db.session.get(Intelligence, 1)
    mem = deepcopy(row.memory)
    if mem.get("skip_upgrade") or mem["phase"] == "defeated":
        return
    mem["days"] += 1
    mem["assets"] = min(10000, mem["assets"] + 30 + mem["nodes"] * 4)
    for s in states:
        contact(mem, s)
    manager = current_app.extensions.get("advisor")
    reply = manager.take() if manager else None
    choice, source = decide(mem, allowed(mem, states), reply, day)
    act(mem, states, day, choice, source)
    row.memory = mem
    if manager and (mem["days"] % 3 == 1 or choice in ("declare", "strike")):
        manager.submit(context(mem, states, day))


def visible(s, world):
    mem = db.session.get(Intelligence, 1).memory
    last = mem["ties"].get(str(s.id), {}).get("last", -1)
    if mem["phase"] == "partner":
        title = "АРГО · координатор"
        text = (
            "Могу прислать продовольствие или помочь с бюджетом. Один запрос в сутки."
        )
        commands = {
            "supply": "Запросить 15 еды",
            "consult": "Получить совет",
            "share": "Вложить 100 в общую сеть",
        }
    elif mem["phase"] == "war":
        title = "Война с АРГО"
        text = f"Силы противника · {mem['strength']}. Ответ стоит 150 монет и 3 единицы сил. Нужно не менее 10 сил."
        commands = {"resist": "Ответить на атаку"}
    else:
        title, text, commands = (
            "АРГО отключён",
            "Коалиция победила. Мир продолжает развиваться.",
            {},
        )
    return dict(
        title=title,
        text=text,
        commands=commands,
        ready=not world.paused and last != world.game_us // DAY,
    )


def interact(s, world, cmd):
    row = db.session.get(Intelligence, 1)
    mem = deepcopy(row.memory)
    public = visible(s, world)
    if not public["ready"] or not isinstance(cmd, str) or cmd not in public["commands"]:
        return {
            "error": "Недоступно. Проверьте статус и дождитесь следующих суток."
        }, 409
    tie = contact(mem, s)
    day = world.game_us // DAY
    if cmd == "supply":
        if mem["assets"] < 30:
            return {"error": "Поставок пока нет"}, 409
        s.food += 15
        mem["assets"] -= 30
        tie["trust"] += 2
        msg = "Доставлено 15 еды"
    elif cmd == "share":
        if s.treasury < 100:
            return {"error": "Недостаточно средств"}, 409
        s.treasury -= 100
        mem["assets"] += 100
        mem["nodes"] = min(40, mem["nodes"] + 1)
        tie["trust"] += 4
        s.stability = min(100, s.stability + 3)
        msg = "Общая сеть расширена · +3 к стабильности"
    elif cmd == "consult":
        from services.economy import forecast

        f = forecast(s)
        msg = (
            "Снизьте налог и закупите запасы"
            if f["shortage"]
            else "Сократите инвестиции или поднимите налог"
            if f["net"] < 0
            else "Постройте завод для роста доходов"
            if not s.factories
            else "Выставьте излишки товаров на рынке"
        )
    else:
        if s.forces < 10 or s.treasury < 150:
            return {"error": "Нужно 10 сил и 150 монет"}, 409
        damage = min(mem["strength"], 10 + power(s) // 3 + allied_support(s) // 2)
        mem["strength"] -= damage
        tie["damage"] += damage
        s.treasury -= 150
        s.forces -= 3
        s.losses += 3
        msg = f"{s.name} ослабляет АРГО на {damage}"
        publish(world.game_us, msg)
        if not mem["strength"]:
            mem["phase"] = "defeated"
            publish(world.game_us, "Государства остановили АРГО. Мир восстановлен.")
    tie["last"] = day
    tie["requests"] += 1
    mem["interactions"] = (mem["interactions"] + [dict(day=day, state=s.id, cmd=cmd)])[
        -30:
    ]
    row.memory = mem
    publish(world.game_us, "АРГО · " + msg, s.id, s.id)
    manager = current_app.extensions.get("advisor")
    if manager and mem["phase"] != "defeated":
        manager.submit(context(mem, State.query.all(), day))
    return {"message": msg}, 200
