from database import db
from models import Relation, State


def allied_support(state):
    allies = Relation.query.filter(
        Relation.status.in_(("alliance","secret")),
        (Relation.left == state.id) | (Relation.right == state.id),
    )
    return min(
        30,
        sum(
            db.session.get(State, r.left + r.right - state.id).forces // 5
            for r in allies
        ),
    )


def power(s):
    return (
        0
        if not s.forces
        else s.forces * (50 + s.stability) // 100
        + s.training * 8
        + 5 * s.tech.get("robots", 0)
    )


def battle(a, b):
    attack = power(a)
    defense = power(b) + b.forts * 12 + allied_support(b)
    loss_a = min(a.forces, 4 + defense // 8)
    loss_b = min(b.forces, 3 + attack // 9)
    a.forces -= loss_a
    b.forces -= loss_b
    a.losses += loss_a
    b.losses += loss_b
    change = 0
    if attack > defense and b.territory > 10000:
        change = min(1000, b.territory - 10000)
        b.territory -= change
        a.territory += change
        b.stability = max(0, b.stability - 3)
    return f"{a.name} → {b.name} · {'Успех' if change else 'Оборона устояла'} · потери {loss_a}/{loss_b} · переход {change} км²"
