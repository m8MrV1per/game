import getpass
import os
import socket
from pathlib import Path
from datetime import timedelta

from flask import Flask, abort, request, session
from services import device
from werkzeug.security import generate_password_hash
from werkzeug.serving import ThreadedWSGIServer

from admin import admin
from config import Config
from core.game_engine import start, tick
from database import db
from migrations import migrate
from players import players
from realtime import init_realtime
from routes import routes
from summit import summit, lan_addresses


class GameServer(ThreadedWSGIServer):
    allow_reuse_address = False

    def server_bind(self):
        import errno
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            super().server_bind()
        except OSError as exc:
            if exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
            self.server_address = (self.server_address[0], 0)
            super().server_bind()


def create_app(settings=None):
    import sys
    if getattr(sys,"frozen",False) or os.getenv("WORLD_PORTABLE"):
        home=Path(os.environ["LOCALAPPDATA"])/"WorldSimulation"/"instance"
        home.mkdir(parents=True,exist_ok=True)
        app=Flask(__name__,root_path=getattr(sys,"_MEIPASS",str(Path(__file__).parent)),instance_path=str(home))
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
    if not app.testing and not app.config.get("DEMO") and os.getenv("WORLD_LAN")=="1":
        try:
            from importlib.util import find_spec
            if find_spec("password_verifier") is not None:
                from password_verifier import VERIFIERS
                app.config["OWNER_PASSWORD"]=True
            else:
                from personal_verifiers import VERIFIERS
        except ModuleNotFoundError:
            if getattr(sys,"frozen",False) or os.getenv("WORLD_PORTABLE"):
                raise RuntimeError("В сборке отсутствуют настройки организатора")
        else:
            if not VERIFIERS:
                raise RuntimeError("Карточка организатора не настроена")
            app.config["OWNER_CODES"]=VERIFIERS
    device.init(app)
    app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_REFRESH_EACH_REQUEST=False)

    @app.before_request
    def guard_requests():
        from ipaddress import ip_address
        from urllib.parse import urlsplit
        hostname=urlsplit(request.host_url).hostname
        if hostname not in ("localhost",socket.gethostname().lower()):
            try:
                addr=ip_address(hostname)
            except ValueError:
                abort(400)
            if not (addr.is_private or addr.is_loopback):
                abort(400)
        if request.method=="POST":
            origin=request.headers.get("Origin")
            if origin and origin!=request.host_url.rstrip("/"):
                abort(403)
            if request.path.startswith("/winter/"):
                device.limit("winter",120)
        if session.get("player_id") and session.get("epoch","")!=app.extensions.get("epoch",""):
            session.clear()
        if session.get("admin"):
            if request.remote_addr not in ("127.0.0.1","::1"):
                abort(403)
            if session.get("desktop")!=device.store()["desktop"]:
                session.clear()

    db.init_app(app)
    app.register_blueprint(routes)
    app.register_blueprint(admin)
    app.register_blueprint(players)
    init_realtime(app)

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="same-origin"
        response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'"
        )
        return response

    with app.app_context():
        from migrations import backup_local

        backup_local(Path(app.instance_path) / "game.db")
        migrate(app.config["CLOCK"]())
        from services import winter
        app.extensions["epoch"]=winter.read().get("epoch","")
        db.session.remove()
    return app


def lock_world(file):
    if os.name == "nt":
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def main():
    import sys
    home=(Path(os.environ["LOCALAPPDATA"])/"WorldSimulation"/"instance"
          if getattr(sys,"frozen",False) or os.getenv("WORLD_PORTABLE") else Path(__file__).resolve().parent/"instance")
    home.mkdir(parents=True,exist_ok=True)
    with (home/"world.lock").open("a+b") as guard:
        try:
            lock_world(guard)
        except (PermissionError, BlockingIOError):
            print("Этот мир уже запущен. Адрес игры указан в первом окне сервера.")
            return 1
        app = create_app()
        path = Path(app.instance_path) / "admin.hash"
        if not app.config.get("OWNER_CODES") and not app.config["ADMIN_HASH"]:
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
        with GameServer(host, 5000, app) as server:
            port = server.server_port
            base = f"http://127.0.0.1:{port}"
            ips=lan_addresses() if host=="0.0.0.0" else []
            public=f"http://{ips[0]}:{port}" if ips else base
            print(f"Организатор • {public if app.config.get('OWNER_CODES') else base}/admin/")
            print(f"Телевизор   • {public}/display")
            print(f"Участник    • {public}/summit")
            if host=="0.0.0.0" and not ips:
                print("Нет адреса домашней сети. Проверьте подключение к Wi-Fi.")
            with app.app_context():
                tick(startup=True)
            from services.runtime import launch

            model_process = launch(app)
            stop, thread = start(app)
            print(
                "Ctrl+C для остановки",
                flush=True,
            )
            if getattr(__import__("sys"),"frozen",False) or os.getenv("WORLD_PORTABLE"):
                import webbrowser
                webbrowser.open(base + ("/admin/" if host=="0.0.0.0" else "/"))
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
