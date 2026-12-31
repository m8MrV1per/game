"""Windows entry point for the single-file build."""
import os
import sys
import multiprocessing


def main():
    multiprocessing.freeze_support()
    for stream in (sys.stdout,sys.stderr):
        stream.reconfigure(errors="replace")
    print("\n  WORLD 2027   /   WORLD SIMULATION\n")
    from importlib.util import find_spec
    if find_spec("password_verifier") is not None:
        os.environ["WORLD_LAN"]="1"
        import app
        app.main()
        return
    personal=find_spec("personal_verifiers") is not None
    if not personal:
        print("  1   Обычная игра на этом компьютере")
    print("  2   Сервер для гостей в домашней сети")
    print("  3   Репетиция · 6 виртуальных гостей")
    print("  4   Репетиция · 10 виртуальных гостей\n")
    mode=input("Ваш выбор (Enter — сервер для гостей) > ").strip() or "2"
    if mode in ("3","4"):
        os.environ["WORLD_CAST"]="10" if mode=="4" else "6"
        os.environ["WORLD_REHEARSAL"]="1"
        import demo_world
        demo_world.main()
    elif mode=="2" or (mode=="1" and not personal):
        os.environ["WORLD_LAN"]="1" if mode=="2" else "0"
        import app
        app.main()
    else:
        print("Запуск отменён.")


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        import traceback
        traceback.print_exc()
        input("Нажмите Enter для выхода")
