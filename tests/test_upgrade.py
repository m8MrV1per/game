import sqlite3

from app import create_app
from database import db
from models import GameWorld, Player, State


def test_upgrade_v1(settings, tmp_path):
    con = sqlite3.connect(tmp_path / "test.db")
    con.executescript("""
        PRAGMA user_version=1;
        CREATE TABLE game_world(id INTEGER PRIMARY KEY,name TEXT,created_at DATETIME,
          game_us BIGINT,anchor_us BIGINT,paused BOOLEAN,announcement TEXT);
        INSERT INTO game_world VALUES(1,'Existing',NULL,1234567,999,1,'news');
        CREATE TABLE player(id INTEGER PRIMARY KEY,name TEXT,score INTEGER,is_admin BOOLEAN,created_at DATETIME);
        INSERT INTO player VALUES(4,'Pilot',10,0,NULL);
        CREATE TABLE state(id INTEGER PRIMARY KEY,name TEXT,player_id INTEGER UNIQUE,created_at DATETIME);
        INSERT INTO state VALUES(1,'River',4,NULL);
    """)
    con.close()
    with create_app(settings).app_context():
        world = GameWorld.query.one()
        assert (
            db.session.connection().exec_driver_sql("PRAGMA user_version").scalar()
            == 11
        )
        assert (
            world.game_us == 1234567 and world.paused and world.announcement == "news"
        )
        assert Player.query.one().login_key == "pilot"
        assert State.query.one().player_id == 4
        assert State.query.one().region == 0
        assert State.query.one().schools == 0
        assert State.query.one().name_key == "river"
        db.session.remove()
        db.engine.dispose()


def test_backup(tmp_path, settings):
    from migrations import backup_local

    server = create_app(settings)
    with server.app_context():
        path = tmp_path / "test.db"
        db.session.connection().exec_driver_sql("PRAGMA user_version=4")
        db.session.commit()
        backup_local(path)
        files = list((tmp_path / "backups").glob("*.db"))
        assert len(files) == 1
        check = sqlite3.connect(files[0])
        try:
            assert check.execute("PRAGMA user_version").fetchone()[0] == 4
            assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            check.close()
            db.session.remove()
            db.engine.dispose()
