# name, prerequisites, result, base price, base duration
TREE = {
    "science": ("Научный метод", [], "−10% времени новых исследований", 800, 18),
    "energy": ("Энергетика", [], "−5% базовых расходов", 900, 24),
    "transport": ("Транспорт", [], "+5% к производительности", 900, 24),
    "medicine": ("Медицина", ["science"], "+2 п. п. занятости", 1200, 30),
    "it": (
        "Вычислительные системы",
        ["science"],
        "+5% налоговых поступлений",
        1300,
        36,
    ),
    "production": (
        "Промышленность",
        ["energy"],
        "+2 товара на завод до поправок",
        1500,
        36,
    ),
    "robots": (
        "Робототехника",
        ["it", "production"],
        "+5 к силе при наличии войск",
        1900,
        48,
    ),
    "automation": (
        "Автоматизация",
        ["robots", "transport"],
        "+10% к производительности",
        2200,
        60,
    ),
}


def catalog(s):
    result = {}
    for code, (name, deps, label, cost, hours) in TREE.items():
        level = s.tech.get(code, 0)
        result["tech_" + code] = dict(
            name=name,
            requires=deps,
            level=level,
            limit=3,
            cancel=True,
            label=label,
            cost=cost * (level + 1),
            hours=max(
                1, (hours + level * 12) * (100 - 10 * s.tech.get("science", 0)) // 100
            ),
            effect="research",
            amount=1,
        )
    return result
