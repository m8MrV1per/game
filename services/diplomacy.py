import re

from flask import current_app

from database import db
from game_time import HOUR, calendar
from models import Bulletin, Mission, Relation, ScheduledEvent, State

LABEL = dict(
    war="Объявить войну",
    attack="Сражение · 300",
    peace="Предложить мир",
    alliance="Союз", secret="Тайный союз", pledge="Обещание не нападать",
    betray="Нарушить обещание и объявить войну · −50 доверия",
    pact="Торговый договор",
    accept="Принять",
    decline="Отклонить",
    sanction="Санкции",
    reset="Разрыв отношений",
    aid="Помощь 500",
    message="Сообщение",
    neutral="Нейтралитет",
)


def relation(a, b):
    left, right = sorted((a, b))
    r = Relation.query.filter_by(left=left, right=right).first()
    if not r:
        r = Relation(left=left, right=right, status="neutral", score=0)
        db.session.add(r)
    return r


def publish(at, body, sender=None, recipient=None):
    db.session.add(Bulletin(at=at, body=body, sender=sender, recipient=recipient))


def options(r, actor):
    result = ["message"]
    if r.proposal and r.proposer != actor:
        result.extend(["accept", "decline"])
    if r.status == "war":
        if not r.proposal:
            result.append("peace")
        result.append("attack")
    else:
        result.append("aid")
        if not r.proposal and r.status == "neutral":
            result.extend(["alliance", "pact", "secret", "pledge"])
        if r.status in ("secret", "pledge", "alliance", "pact"):
            result.append("betray")
        if (r.status not in ("neutral","sanction","pledge")) or r.proposer == actor:
            result.append("reset")
        if r.status == "neutral" and not r.proposal:
            result.extend(["sanction", "war"])
        elif r.status == "sanction":
            result.append("war")
    return result


def dispatch(s, world, data):
    if not isinstance(data,dict):
        return {"error":"Неверный формат"},400
    if set(data) != {"target", "kind", "key", "body"}:
        return {"error": "Неверный формат"}, 400
    target, kind, key, body = (data[k] for k in ("target", "kind", "key", "body"))
    if (
        type(target) is not int
        or not 0 <= target < 2**31
        or not isinstance(kind, str)
        or not isinstance(key, str)
        or not re.fullmatch("[a-f0-9]{32}", key)
        or not isinstance(body, str)
        or len(body) > 300
        or (kind == "message" and not body.strip())
    ):
        return {"error": "Проверьте параметры"}, 400
    other = State.query.filter_by(region=target).first()
    if not other or other.id == s.id:
        return {"error": "Недоступная страна"}, 400
    own = Mission.query.filter_by(sender=s.id)
    previous = own.filter_by(key=key).first()
    if previous:
        if (previous.kind, previous.target, previous.body) != (kind, other.id, body):
            return {"error": "Запрос изменён"}, 409
        return {"message": "Уже принято"}, 200
    r = relation(s.id, other.id)
    if (
        world.paused
        or kind not in options(r, s.id)
        or own.filter_by(status="pending", target=other.id).first()
    ):
        return {"error": "Действие недоступно или уже в пути"}, 409
    if kind == "attack":
        if s.forces < 10 or s.treasury < 300:
            return {"error": "Нужно 10 сил и 300 монет"}, 409
        s.treasury -= 300
    if kind == "aid":
        if s.treasury < 500:
            return {"error": "Недостаточно средств"}, 409
        s.treasury -= 500
    m = Mission(
        sender=s.id,
        target=other.id,
        key=key,
        kind=kind,
        body=body,
        due=world.game_us + (12 if kind == "attack" else 2) * HOUR,
    )
    db.session.add(m)
    db.session.flush()
    db.session.add(
        ScheduledEvent(kind="mission", due_us=m.due, payload={"mission": m.id})
    )
    return {
        "message": "Сражение через 12 игровых часов"
        if kind == "attack"
        else "Доставка через 2 игровых часа"
    }, 201


def deliver(event):
    m = db.session.get(Mission, event.payload["mission"])
    if not m or m.status != "pending":
        return
    a, b = db.session.get(State, m.sender), db.session.get(State, m.target)
    r = relation(a.id, b.id)
    k = m.kind
    prefix = f"{a.name} → {b.name} · "
    if k not in options(r, a.id) or (k == "attack" and a.forces < 10):
        if k == "attack":
            a.treasury += 300
        if k == "aid":
            a.treasury += 500
        m.status = "failed"
        publish(m.due, prefix + "Условия изменились", a.id, a.id)
        return
    m.status = "completed"
    if k == "message":
        publish(m.due, prefix + m.body, a.id, b.id)
        return
    if k == "attack":
        from services.military import battle

        from services.winter import victory
        before=b.territory
        publish(m.due, "Сражение · "+battle(a, b))
        if b.territory<before:
            victory(a,b)
        else:
            victory(b,a)
        return
    if k in ("alliance", "pact", "peace", "secret", "pledge"):
        r.proposal, r.proposer = k, a.id
        publish(m.due, prefix + "Предложение · " + LABEL[k], a.id, b.id)
        return
    secret = r.status == "secret" or r.proposal == "secret"
    if k == "betray":
        r.status, r.proposal, r.proposer = "war", None, None
        r.score = max(-100, r.score - 50)
        message = prefix + "Обещание нарушено · объявлена война"
        if secret:
            publish(m.due, message, a.id, b.id)
            message = prefix + "Объявлена война"
        from services.society import record
        from game_time import DAY
        record(m.due//DAY, "war", a, message)
        publish(m.due, message)
        return
    peace=k=="accept" and r.proposal=="peace"
    if k in ("accept", "decline"):
        if k == "accept":
            r.status = "neutral" if r.proposal == "peace" else r.proposal
            r.score = min(100, r.score + 25)
        r.proposal = r.proposer = None
    elif k == "aid":
        b.treasury += 500
        r.score = min(100, r.score + 10)
    else:
        r.status = "neutral" if k == "reset" else k
        r.proposer = a.id if k == "sanction" else None
        r.proposal = None
        r.score = max(-100, r.score - 15)
    if secret and k in ("accept","decline","reset"):
        text={"accept":"Тайный союз заключён", "decline":"Тайный союз отклонён",
              "reset":"Тайный союз отменён"}[k]
        publish(m.due, prefix + text, a.id, b.id)
        return
    manager = current_app.extensions.get("advisor")
    if manager and k in ("war", "accept", "sanction"):
        from copy import deepcopy

        from game_time import DAY
        from models import Intelligence
        from services.intelligence import context

        mem = deepcopy(db.session.get(Intelligence, 1).memory)
        if mem["phase"] != "defeated":
            manager.submit(context(mem, State.query.all(), m.due // DAY))
    message = {
        "accept": "Война завершена" if peace else "Договор принят",
        "decline": "Предложение отклонено",
        "reset": "Отношения изменились",
        "war": "Объявлена война",
        "sanction": "Введены санкции",
        "aid": "Передано 500 монет",
    }[k]
    from services.society import record
    from game_time import DAY
    if k in ("accept","aid"):
        from services.winter import diplomacy
        diplomacy(a,"peace" if peace else k,prefix+message,b)
    record(m.due//DAY,k,a,prefix+message+(" · "+LABEL[r.status] if k=="accept" else ""))
    publish(
        m.due,
        prefix
        + message
        + (" · " + LABEL[r.status] if k in ("accept", "reset") else ""),
    )


def desk(s):
    links = {
        r.left + r.right - s.id: r
        for r in Relation.query.filter(
            (Relation.left == s.id) | (Relation.right == s.id)
        )
    }
    pending = {
        m.target: m for m in Mission.query.filter_by(sender=s.id, status="pending")
    }
    partners = []
    for b in State.query.filter(State.id != s.id, State.region.is_not(None)).order_by(
        State.region
    ):
        r = links.get(b.id) or Relation(status="neutral", score=0)
        m = pending.get(b.id)
        partners.append(
            dict(
                region=b.region,
                name=b.name,
                status=r.status,
                score=r.score,
                proposal=LABEL.get(r.proposal),
                mine=r.proposer == s.id,
                pending=LABEL[m.kind] + " · " + calendar(m.due) if m else None,
                options=options(r, s.id),
            )
        )
    news = (
        Bulletin.query.filter(
            (Bulletin.sender.is_(None))
            | (Bulletin.sender == s.id)
            | (Bulletin.recipient == s.id)
        )
        .order_by(Bulletin.id.desc())
        .limit(30)
    )
    return dict(
        labels=LABEL,
        partners=partners,
        news=[
            dict(
                id=n.id, when=calendar(n.at), private=n.sender is not None, body=n.body
            )
            for n in news
        ],
    )
