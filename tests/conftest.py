import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from database import db


@pytest.fixture
def clock():
    return [1000000]


@pytest.fixture
def settings(clock, tmp_path):
    return dict(TESTING=True, CLOCK=lambda: clock[0],
                SQLALCHEMY_DATABASE_URI="sqlite:///" + (tmp_path / "test.db").as_posix(),
                ADMIN_HASH=generate_password_hash("test", method="pbkdf2:sha256:1000"))


@pytest.fixture
def app(settings):
    app = create_app(settings)
    with app.app_context():
        yield app
        db.session.remove()
        db.engine.dispose()
