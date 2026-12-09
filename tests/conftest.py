import psycopg
import pytest
from app import create_app
from app.extensions import db as _db
from app.services.users import ensure_roles
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.engine import make_url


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
