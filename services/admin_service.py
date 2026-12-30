from services.event_service import log


def set_pause(world, paused):
    if world.paused != paused:
        world.paused = paused
        log("Пауза" if paused else "Время возобновлено")
