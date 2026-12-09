import psycopg
import pytest
from app import create_app
from app.extensions import db as _db
from psycopg import sql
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
