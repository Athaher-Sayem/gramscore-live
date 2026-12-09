from __future__ import annotations

from collections.abc import Iterable

from app.extensions import db
from app.models import Role, User
from app.models.base import utcnow
from sqlalchemy import func, or_, select

ROLE_DEFINITIONS = {
    "super_admin": "Full application control.",
    "admin": "Manage users and platform settings.",
    "organizer": "Create and manage tournaments.",
    "team_manager": "Manage a team and its roster.",
    "scorer": "Record live match events.",
    "referee": "Verify lineups and match decisions.",
}


def ensure_roles() -> None:
    existing = set(db.session.scalars(select(Role.name)).all())
    for name, description in ROLE_DEFINITIONS.items():
        if name not in existing:
            db.session.add(Role(name=name, description=description))
    db.session.flush()


def get_role(name: str) -> Role | None:
    return db.session.scalar(select(Role).where(Role.name == name))


def _normalize(value: str) -> str:
    return value.strip().lower()


def _resolve_roles(role_names: Iterable[str]) -> list[Role]:
    names = tuple(dict.fromkeys(role_names))
    if not names:
        return []
    roles = list(db.session.scalars(select(Role).where(Role.name.in_(names))).all())
    if len(roles) != len(names):
        raise ValueError("One or more selected roles do not exist.")
    return roles


def _validate_common(username: str, email: str, full_name: str, locale: str) -> None:
    if len(username) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if not email or "@" not in email:
        raise ValueError("A valid email address is required.")
    if not full_name:
        raise ValueError("Full name is required.")
    if locale not in {"bn", "en"}:
        raise ValueError("Language must be Bengali or English.")


def create_user(
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    role_names: Iterable[str] = ("admin",),
    phone: str | None = None,
    locale: str = "bn",
    is_active: bool = True,
    is_superadmin: bool = False,
) -> User:
    username = _normalize(username)
    email = _normalize(email)
    full_name = full_name.strip()
    _validate_common(username, email, full_name, locale)

    if db.session.scalar(select(User).where(func.lower(User.username) == username)):
        raise ValueError("Username is already taken.")
    if db.session.scalar(select(User).where(func.lower(User.email) == email)):
        raise ValueError("Email is already registered.")
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")

    roles = _resolve_roles(role_names)
    if is_superadmin and not any(role.name == "admin" for role in roles):
        admin_role = get_role("admin")
        if admin_role is not None:
            roles.append(admin_role)

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        phone=(phone or "").strip() or None,
        locale=locale,
        is_active=is_active,
        is_superadmin=is_superadmin,
    )
    user.set_password(password)
    user.roles = roles
    db.session.add(user)
    db.session.flush()
    return user


def update_user(
    user: User,
    *,
    username: str,
    email: str,
    full_name: str,
    role_names: Iterable[str],
    phone: str | None = None,
    locale: str = "bn",
    is_active: bool = True,
    is_superadmin: bool = False,
    password: str | None = None,
) -> User:
    username = _normalize(username)
    email = _normalize(email)
    full_name = full_name.strip()
    _validate_common(username, email, full_name, locale)

    duplicate_username = db.session.scalar(
        select(User).where(func.lower(User.username) == username, User.id != user.id)
    )
    if duplicate_username:
        raise ValueError("Username is already taken.")
    duplicate_email = db.session.scalar(
        select(User).where(func.lower(User.email) == email, User.id != user.id)
    )
    if duplicate_email:
        raise ValueError("Email is already registered.")
    if password and len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")

    roles = _resolve_roles(role_names)
    if is_superadmin and not any(role.name == "admin" for role in roles):
        admin_role = get_role("admin")
        if admin_role is not None:
            roles.append(admin_role)

    user.username = username
    user.email = email
    user.full_name = full_name
    user.phone = (phone or "").strip() or None
    user.locale = locale
    user.is_active = is_active
    user.is_superadmin = is_superadmin
    user.roles = roles
    if password:
        user.set_password(password)
    db.session.flush()
    return user


def authenticate(identifier: str, password: str) -> User | None:
    if not identifier or not password:
        return None
    identifier = _normalize(identifier)
    user = db.session.scalar(
        select(User).where(
            or_(
                func.lower(User.username) == identifier,
                func.lower(User.email) == identifier,
            )
        )
    )
    if user is None or not user.is_active:
        return None
    if not user.check_password(password):
        return None
    user.last_login_at = utcnow()
    return user


def user_snapshot(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "roles": sorted(role.name for role in user.roles),
        "is_active": user.is_active,
        "is_superadmin": user.is_superadmin,
    }


def count_active_admins() -> int:
    stmt = (
        select(func.count(func.distinct(User.id)))
        .outerjoin(User.roles)
        .where(
            User.is_active.is_(True),
            or_(User.is_superadmin.is_(True), Role.name == "admin"),
        )
    )
    return int(db.session.scalar(stmt) or 0)


def count_active_superadmins() -> int:
    stmt = select(func.count(User.id)).where(User.is_active.is_(True), User.is_superadmin.is_(True))
    return int(db.session.scalar(stmt) or 0)
