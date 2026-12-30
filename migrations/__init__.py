from sqlalchemy import inspect, text

from database import db, transaction
from models import GameWorld
from services.control import rules


def migrate(now):
    with transaction():
        version = db.session.scalar(text("PRAGMA user_version"))
        if version not in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
            raise RuntimeError("Неизвестная версия базы")
        conn = db.session.connection()
        db.metadata.create_all(conn)
        rules()
        if version == 0:
            columns = {c["name"] for c in inspect(conn).get_columns("game_world")}
            ids = db.session.execute(text("SELECT id FROM game_world")).scalars().all()
            if ids and ids != [1]:
                raise RuntimeError("Нужен ручной перенос мира. Данные не удалены.")
            for key, definition in {
                "game_us": "BIGINT NOT NULL DEFAULT 0",
                "anchor_us": "BIGINT NOT NULL DEFAULT 0",
                "paused": "BOOLEAN NOT NULL DEFAULT 0",
                "announcement": "TEXT DEFAULT ''",
            }.items():
                if key not in columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE game_world ADD COLUMN {key} {definition}"
                    )
            conn.exec_driver_sql(
                "UPDATE game_world SET anchor_us=? WHERE anchor_us=0", (now,)
            )
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS one_owner ON state(player_id)"
            )
            conn.exec_driver_sql(
                "CREATE TRIGGER IF NOT EXISTS single_world BEFORE INSERT ON game_world "
                "WHEN EXISTS(SELECT 1 FROM game_world) OR NEW.id NOT IN (-1,1) "
                "BEGIN SELECT RAISE(ABORT,'single world'); END"
            )
            conn.exec_driver_sql("PRAGMA user_version=1")
        if version < 2:
            for table, fields in {
                "player": dict(
                    login_key="TEXT",
                    password_hash="TEXT",
                    banned="BOOLEAN NOT NULL DEFAULT 0",
                ),
                "state": dict(
                    name_key="TEXT",
                    population="INTEGER DEFAULT 1000000",
                    treasury="INTEGER DEFAULT 10000",
                    territory="INTEGER DEFAULT 50000",
                ),
            }.items():
                columns = {c["name"] for c in inspect(conn).get_columns(table)}
                for field, definition in fields.items():
                    if field not in columns:
                        conn.exec_driver_sql(
                            f"ALTER TABLE {table} ADD COLUMN {field} {definition}"
                        )
                key = "login_key" if table == "player" else "name_key"
                conn.exec_driver_sql(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS unique_{key} ON {table}({key})"
                )
                for ident, name in conn.exec_driver_sql(
                    f"SELECT id,name FROM {table}"
                ).all():
                    if name:
                        from services.identity import normalize

                        conn.exec_driver_sql(
                            f"UPDATE {table} SET {key}=? WHERE id=?",
                            (normalize(name).casefold(), ident),
                        )
            conn.exec_driver_sql("PRAGMA user_version=2")
        if version < 3:
            columns = {c["name"] for c in inspect(conn).get_columns("state")}
            for field in ("factories", "roads"):
                if field not in columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE state ADD COLUMN {field} INTEGER NOT NULL DEFAULT 0"
                    )
            conn.exec_driver_sql("PRAGMA user_version=3")
        if version < 4:
            columns = {c["name"] for c in inspect(conn).get_columns("state")}
            for field, initial in dict(
                food=120, goods=60, tax=20, investment=0, capital=0, stability=80
            ).items():
                if field not in columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE state ADD COLUMN {field} INTEGER NOT NULL DEFAULT {initial}"
                    )
            if "ledger" not in columns:
                conn.exec_driver_sql(
                    "ALTER TABLE state ADD COLUMN ledger JSON NOT NULL DEFAULT '[]'"
                )
            conn.exec_driver_sql("PRAGMA user_version=4")
        if version < 5:
            columns = {c["name"] for c in inspect(conn).get_columns("state")}
            for field in ("schools", "reforms", "industry", "housing"):
                if field not in columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE state ADD COLUMN {field} INTEGER NOT NULL DEFAULT 0"
                    )
            if "region" not in columns:
                conn.exec_driver_sql("ALTER TABLE state ADD COLUMN region INTEGER")
            for slot, (ident,) in enumerate(
                conn.exec_driver_sql("SELECT id FROM state ORDER BY id").all()
            ):
                conn.exec_driver_sql(
                    "UPDATE state SET region=? WHERE id=?", (slot, ident)
                )
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS unique_region ON state(region)"
            )
            conn.exec_driver_sql("PRAGMA user_version=5")
        if version < 6:
            conn.exec_driver_sql("PRAGMA user_version=6")
        if version < 7:
            columns = {c["name"] for c in inspect(conn).get_columns("state")}
            for field, initial in dict(
                forces=20, forts=0, training=0, losses=0, defense_budget=0
            ).items():
                if field not in columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE state ADD COLUMN {field} INTEGER NOT NULL DEFAULT {initial}"
                    )
            conn.exec_driver_sql("PRAGMA user_version=7")
        if version < 8:
            if "tech" not in {c["name"] for c in inspect(conn).get_columns("state")}:
                conn.exec_driver_sql(
                    "ALTER TABLE state ADD COLUMN tech JSON NOT NULL DEFAULT '{}'"
                )
            conn.exec_driver_sql("PRAGMA user_version=8")
        if version < 9:
            conn.exec_driver_sql("PRAGMA user_version=9")
        if version < 10:
            if "slots" not in {
                c["name"] for c in inspect(conn).get_columns("game_world")
            }:
                conn.exec_driver_sql(
                    "ALTER TABLE game_world ADD COLUMN slots INTEGER NOT NULL DEFAULT 2"
                )
            conn.exec_driver_sql("PRAGMA user_version=10")
        if version < 11:
            if "charter" not in {c["name"] for c in inspect(conn).get_columns("state")}:
                conn.exec_driver_sql(
                    "ALTER TABLE state ADD COLUMN charter VARCHAR(16) NOT NULL DEFAULT 'republic'"
                )
            conn.exec_driver_sql("PRAGMA user_version=11")
        from models import Intelligence
        from services.intelligence import initial

        if db.session.get(Intelligence, 1) is None:
            data = initial()
            # Do not simulate the new actor during downtime before installation.
            if version < 9 and db.session.get(GameWorld, 1) is not None:
                data["skip_upgrade"] = True
            db.session.add(Intelligence(id=1, memory=data))
        if db.session.get(GameWorld, 1) is None:
            db.session.add(GameWorld(id=1, name="World Simulation", anchor_us=now))


def backup_local(path):
    """A consistent backup before upgrading the default Windows installation."""
    import sqlite3
    from contextlib import closing
    from datetime import datetime
    from pathlib import Path

    if not path.is_file() or Path(db.engine.url.database).resolve() != path.resolve():
        return
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as src:
        version = src.execute("PRAGMA user_version").fetchone()[0]
        if version >= 11:
            return
        dest = path.parent / "backups"
        dest.mkdir(exist_ok=True)
        name = f"world-v{version}-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
        with closing(sqlite3.connect(dest / name)) as out:
            src.backup(out)
            if out.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise RuntimeError("Резервная копия не прошла проверку")
