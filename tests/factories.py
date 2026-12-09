from app.extensions import db
from app.models import Role, User
from sqlalchemy import select


def role_id(name: str) -> int:
    role = db.session.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise ValueError(f"Unknown role: {name}")
    return role.id


def make_user(
    username: str = "admin",
    email: str | None = None,
    password: str = "secret123",
    full_name: str | None = None,
    roles: tuple[str, ...] = ("admin",),
    is_superadmin: bool = False,
    is_active: bool = True,
) -> User:
    role_objects = list(db.session.scalars(select(Role).where(Role.name.in_(roles))).all())
    user = User(
        username=username.lower(),
        email=(email or f"{username.lower()}@example.com").lower(),
        full_name=full_name or username.replace("_", " ").title(),
        is_active=is_active,
        is_superadmin=is_superadmin,
    )
    user.set_password(password)
    user.roles = role_objects
    db.session.add(user)
    db.session.commit()
    return user
