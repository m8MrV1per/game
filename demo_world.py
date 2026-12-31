"""Disposable local scenario. This module is never imported by the main server."""

import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic

from flask import abort, redirect, request, session


from app import create_app, GameServer
from core.game_engine import start, tick
from database import db, transaction
from models import GameWorld, Player, State
from players import identify
from services.diplomacy import publish, relation
from services.economy import transact

COUNTRIES = {
    7: "Аврора",
    8: "Эстель",
    2: "Кедровый край",
    0: "Астра",
    5: "Вега",
    9: "Соларис",
    10: "Мистраль",
    12: "Кварц",
    14: "Кассия",
    16: "Северия",
    17: "Элара",
    18: "Теон",
    19: "Вереск",
    20: "Атлас",
    21: "Лазурь",
    24: "Орион",
    26: "Вольта",
    27: "Коралл",
    29: "Острова",
}


def populate():
    with transaction():
        world = db.session.get(GameWorld, 1)
        if Player.query.first():
            raise RuntimeError("Для демоверсии нужна пустая база")
        world.name = "Демонстрационный мир"
        world.announcement = (
            "Откройте «Общество», проголосуйте и смените страну. Для общего проекта нужны два голоса и два взноса."
        )
        countries = {}
        for i, name in COUNTRIES.items():
            db.session.add(Player(id=i + 1, name="Представитель · " + name))
            countries[i] = State(
                name=name,
                name_key=name.casefold(),
                region=i,
                player_id=i + 1,
                factories=i % 3,
                roads=i % 4,
                schools=i % 2,
                forces=20 + i,
                forts=i % 3,
            )
        db.session.flush()
        db.session.add_all(countries.values())
        db.session.flush()
        for i in [8, 17, 26, 10, 19, 29, 12, 16, 24]:
            seller = countries[i]
            buyer = countries[7 if i % 2 else 5]
            transact(
                seller,
                world,
                dict(
                    cmd="sell",
                    resource="food",
                    quantity=5,
                    price=60,
                    key=secrets.token_hex(16),
                ),
            )
            from models import Offer

            lot = Offer.query.filter_by(status="open", seller=seller.id).one()
            transact(buyer, world, dict(cmd="buy", id=lot.id))
        for i in [2, 8, 18]:
            transact(
                countries[i],
                world,
                dict(
                    cmd="sell",
                    resource="goods",
                    quantity=12,
                    price=120,
                    key=secrets.token_hex(16),
                ),
            )
        for i, status in [(5, "pact"), (10, "alliance"), (20, "sanction")]:
            link = relation(countries[7].id, countries[i].id)
            link.status = status
            link.proposer = countries[7].id if status == "sanction" else None
        publish(
            world.game_us, "Встреча глав государств в Авроре. Открыта торговая площадь."
        )


def scenario(path):
    app = create_app(
        dict(
            SQLALCHEMY_DATABASE_URI="sqlite:///" + path.resolve().as_posix(),
            SESSION_COOKIE_NAME="world_sample",
            ADMIN_HASH=None,
            DEMO=True,
        )
    )
    with app.app_context():
        populate()
        tick(startup=True)

    @app.before_request
    def demo_only():
        if request.remote_addr not in ("127.0.0.1", "::1") or request.host.split(":")[
            0
        ] not in ("127.0.0.1", "localhost"):
            abort(403)
        if (request.blueprint == "admin" and not app.config["ADMIN_HASH"]) or request.path in (
            "/api/register",
            "/api/login",
            "/api/logout",
            "/api/country",
        ):
            abort(403)
        app.extensions["demo_activity"] = monotonic()
        if app.config.get("REHEARSAL") and request.path in ("/","/summit"):
            return redirect("/display")
        if request.path in ("/","/summit") and "player_id" not in session and not session.get("admin"):
            identify(8)

    @app.context_processor
    def sample_menu():
        return dict(sample_countries=COUNTRIES)

    @app.post("/sample/select")
    def select():
        token = request.form.get("csrf", "")
        if not token or not secrets.compare_digest(
            token.encode(), session.get("csrf", "").encode()
        ):
            abort(403)
        if request.form.get("finish") == "yes":
            close = app.extensions.get("demo_shutdown")
            if close:
                Thread(target=close, daemon=True).start()
            return "Демонстрация завершена. Закройте вкладку. Для нового сеанса запустите run-demo.bat."
        region = request.form.get("region", type=int)
        if region not in COUNTRIES:
            abort(400)
        identify(region + 1)
        return redirect("/")

    return app


def main():
    with TemporaryDirectory() as folder:
        app = scenario(Path(folder) / "sample.db")
        password_file = Path(app.instance_path) / "admin.hash"
        if password_file.is_file():
            app.config["ADMIN_HASH"] = password_file.read_text(encoding="ascii").strip()

        if __import__("os").getenv("WORLD_REHEARSAL")=="1":
            from services import winter as w
            from werkzeug.security import generate_password_hash
            app.config["REHEARSAL"]=True
            app.config["GUESTS"]=10 if __import__("os").getenv("WORLD_CAST")=="10" else 6
            pin=secrets.token_hex(4)
            app.config["ADMIN_HASH"]=generate_password_hash(pin)
            print("Временный пароль ведущего для репетиции:",pin,flush=True)
            with app.app_context(), transaction():
                d=w.fresh()
                d.update(enabled=True,last=w.now(),target=w.now()+540,interval=1)
                for country in State.query.order_by(State.id).limit(app.config["GUESTS"]):
                    w.enroll(d,country)
                w.start(d,dict(w.TEMPLATES[30],minutes=1))
                for k in list(d["people"])[:3]:
                    d["event"]["votes"][k]=int(k)%2
                w.save(d)
        with GameServer("127.0.0.1",5050,app) as server:
            base=f"http://127.0.0.1:{server.server_port}"
            print("Организатор • "+base+"/admin/    Телевизор • "+base+"/display",flush=True)
            if app.config.get("REHEARSAL"):
                print("Репетиция • "+str(app.config["GUESTS"])+" виртуальных стран • "+base+"/display",flush=True)
                if getattr(__import__("sys"),"frozen",False) or __import__("os").getenv("WORLD_PORTABLE"):
                    import webbrowser
                    from threading import Timer
                    Timer(1.2,lambda:webbrowser.open(base+"/display")).start()
            stop, thread = start(app)
            app.extensions["demo_shutdown"] = server.shutdown
            app.extensions["demo_activity"] = monotonic()

            def expire():
                while not stop.wait(60):
                    if monotonic() - app.extensions["demo_activity"] > 3600:
                        server.shutdown()
                        return

            Thread(target=expire, daemon=True).start()
            print(
                f"Демоверсия · {base}/ · Ctrl+C для остановки", flush=True
            )
            try:
                server.serve_forever()
            finally:
                stop.set()
                thread.join()
                with app.app_context():
                    db.engine.dispose()


if __name__ == "__main__":
    main()
