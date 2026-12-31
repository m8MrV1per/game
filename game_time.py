import time

SECOND = 1_000_000
HOUR = 3600 * SECOND
DAY = 24 * HOUR
RATE = 1440


def now_us():
    return time.time_ns() // 1000


def advance(world, now, speed=1):
    if now <= world.anchor_us:
        return
    if not world.paused:
        world.game_us += (now - world.anchor_us) * RATE * speed
    world.anchor_us = now


def calendar(us):
    days, rest = divmod(us, DAY)
    hour, rest = divmod(rest, HOUR)
    return f"Год {days // 365 + 1} · День {days % 365 + 1} · {hour:02}:{rest // (60 * SECOND):02}"
