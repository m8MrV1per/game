import getpass
import os
import socket
from pathlib import Path
from datetime import timedelta

from flask import Flask
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from admin import admin
from config import Config
from core.game_engine import start, tick
from database import db
from migrations import migrate
from players import players
from realtime import init_realtime
from routes import routes
from summit import summit


def create_app(settings=None):
    import sys
    if getattr(sys,"frozen",False):
        home=Path(os.environ["LOCALAPPDATA"])/"WorldSimulation"/"instance"
        home.mkdir(parents=True,exist_ok=True)
        app=Flask(__name__,root_path=sys._MEIPASS,instance_path=str(home))
    else:
        app = Flask(__name__)
    app.register_blueprint(summit)
    app.json.sort_keys = False
    app.config.from_object(Config)
    app.config.update(settings or {})
    if not app.testing and not app.config.get("DEMO"):
        import secrets
        home=Path(app.instance_path)
        home.mkdir(parents=True,exist_ok=True)
        key=home/"session.key"
        if not key.exists():
            with key.open("xb") as f:
                f.write(secrets.token_bytes(32))
        app.secret_key=key.read_bytes()
        if len(app.secret_key)!=32:
            raise RuntimeError("Неверная длина ключа сессии")
        app.config["PERMANENT_SESSION_LIFETIME"]=timedelta(hours=16)
    db.init_app(app)
    app.register_blueprint(routes)
    app.register_blueprint(admin)
    app.register_blueprint(players)
    init_realtime(app)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'"
        )
        return response

    with app.app_context():
        from migrations import backup_local

        backup_local(Path(app.instance_path) / "game.db")
        migrate(app.config["CLOCK"]())
    return app


def main():
    # Bind before opening the database so a second launcher cannot start a second loop.
    with socket.socket() as guard:
        if os.name == "nt":
            guard.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            guard.bind(("127.0.0.1", 15051))
        except OSError as exc:
            import errno

            if (
                exc.errno != errno.EADDRINUSE
                and getattr(exc, "winerror", None) != 10048
            ):
                raise
            print("Порт 15051 занят. Второй запуск отменён.")
            print("Если World Simulation уже работает, откройте http://127.0.0.1:5000/")
            print(
                "Для обновления нажмите Ctrl+C в первом окне сервера и снова запустите игру."
            )
            return 1
        guard.listen(1)
        app = create_app()
        path = Path(app.instance_path) / "admin.hash"
        if not app.config["ADMIN_HASH"]:
            if not path.exists():
                while True:
                    password = getpass.getpass(
                        "Новый пароль администратора (от 12 символов) > "
                    )
                    if len(password) >= 12 and password == getpass.getpass(
                        "Повторите пароль > "
                    ):
                        path.write_text(
                            generate_password_hash(password), encoding="ascii"
                        )
                        break
                    print("Пароли должны совпадать и содержать от 12 символов")
            app.config["ADMIN_HASH"] = path.read_text(encoding="ascii").strip()
        host = "0.0.0.0" if os.getenv("WORLD_LAN") == "1" else "127.0.0.1"
        if host == "0.0.0.0":
            print("Игрокам в той же локальной сети откройте один из адресов")
            for address in socket.gethostbyname_ex(socket.gethostname())[2]:
                if not address.startswith("127."):
                    print(f"  http://{address}:5000/")
        print("Администрирование • http://127.0.0.1:5000/admin/")
        with make_server(host, 5000, app, threaded=True) as server:
            with app.app_context():
                tick(startup=True)
            from services.runtime import launch

            model_process = launch(app)
            stop, thread = start(app)
            print(
                "World Simulation  http://127.0.0.1:5000/   Ctrl+C для остановки",
                flush=True,
            )
            if getattr(__import__("sys"),"frozen",False):
                import webbrowser
                webbrowser.open("http://127.0.0.1:5000/admin/" if host=="0.0.0.0" else "http://127.0.0.1:5000/")
            try:
                server.serve_forever()
            finally:
                stop.set()
                thread.join()
                if model_process and model_process.poll() is None:
                    model_process.terminate()
                    model_process.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
