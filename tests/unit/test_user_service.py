import pytest
from app.models import Role
from app.services.users import (
    authenticate,
    create_user,
    ensure_roles,
    user_snapshot,
)
from sqlalchemy import func, select


def test_ensure_roles_is_idempotent(db):
    ensure_roles()
    db.session.commit()
    first_count = db.session.scalar(select(func.count(Role.id)))

    ensure_roles()
    db.session.commit()

    assert db.session.scalar(select(func.count(Role.id))) == first_count
    assert first_count >= 5


def test_create_user_normalizes_username_and_email(db):
    ensure_roles()
    user = create_user(
        username="  Rahim  ",
        email="  RAHIM@Example.COM ",
        full_name="Rahim",
        password="secret123",
        role_names=("scorer",),
    )
    db.session.commit()

    assert user.username == "rahim"
    assert user.email == "rahim@example.com"
    assert user.check_password("secret123")


def test_authenticate_accepts_username_or_email(db):
    ensure_roles()
    create_user(
        username="rahim",
        email="rahim@example.com",
        full_name="Rahim",
        password="secret123",
        role_names=("scorer",),
    )
    db.session.commit()

    assert authenticate("rahim", "secret123") is not None
    assert authenticate("RAHIM@EXAMPLE.COM", "secret123") is not None
    assert authenticate("rahim", "wrong") is None


def test_create_user_rejects_short_password(db):
    ensure_roles()

    with pytest.raises(ValueError, match="at least 8"):
        create_user(
            username="short",
            email="short@example.com",
            full_name="Short",
            password="123",
            role_names=("scorer",),
        )


def test_user_snapshot_excludes_password_hash(db):
    ensure_roles()
    user = create_user(
        username="rahim",
        email="rahim@example.com",
        full_name="Rahim",
        password="secret123",
        role_names=("scorer",),
    )
    db.session.commit()

    snapshot = user_snapshot(user)

    assert snapshot["username"] == "rahim"
    assert "password" not in snapshot
    assert "password_hash" not in snapshot
    assert snapshot["roles"] == ["scorer"]
