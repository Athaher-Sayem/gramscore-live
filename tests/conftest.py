import psycopg
import pytest
from app import create_app
from app.extensions import db as _db
from app.models import Ruleset, Sport, SportCategory
from app.services.locations import create_location
from app.services.scoring.rules import seed_rulesets
from app.services.sports import seed_sports
from app.services.users import ensure_roles
from psycopg import sql
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from tests.factories import make_user


def _ensure_test_database(application):
    url = make_url(application.config["SQLALCHEMY_DATABASE_URI"])
    if url.get_backend_name() != "postgresql":
        return

    conninfo = (
        f"host={url.host} port={url.port} user={url.username} "
        f"password={url.password} dbname=postgres"
    )
    with psycopg.connect(conninfo, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (url.database,)
        ).fetchone()
        if not exists:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(url.database)))


@pytest.fixture(scope="session")
def app():
    application = create_app("testing")
    _ensure_test_database(application)
    with application.app_context():
        _db.drop_all()
        _db.create_all()
    yield application
    with application.app_context():
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    with app.app_context():
        yield _db


@pytest.fixture()
def sports(app):
    with app.app_context():
        seed_sports()
        seed_rulesets()
        _db.session.commit()
        return {sport.code: sport.id for sport in _db.session.scalars(select(Sport)).all()}


@pytest.fixture()
def categories(sports, app):
    with app.app_context():
        return {
            category.name: category.id
            for category in _db.session.scalars(select(SportCategory)).all()
        }


@pytest.fixture()
def default_rulesets(sports, app):
    with app.app_context():
        return {
            ruleset.sport.code: ruleset.id
            for ruleset in _db.session.scalars(
                select(Ruleset).where(Ruleset.is_default.is_(True))
            ).all()
        }


@pytest.fixture()
def division_id(app):
    with app.app_context():
        location = create_location(
            name="Test Division",
            name_bn=None,
            location_type="division",
            parent_id=None,
        )
        _db.session.commit()
        return location.id


@pytest.fixture()
def admin_client(client, app):
    with app.app_context():
        make_user(username="admin", roles=("admin",))
    client.post(
        "/auth/login?lang=en",
        data={"username": "admin", "password": "secret123"},
    )
    client.get("/language/en?next=/")
    return client


@pytest.fixture()
def team_manager_id(app):
    with app.app_context():
        user = make_user(username="manager", roles=("team_manager",))
        return user.id


@pytest.fixture(autouse=True)
def clean_database(app):
    with app.app_context():
        table_names = [name for name in _db.metadata.tables if name != "role"]
        if table_names:
            quoted = ", ".join(f'"{name}"' for name in table_names)
            _db.session.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
            _db.session.commit()
        ensure_roles()
        _db.session.commit()
    yield
