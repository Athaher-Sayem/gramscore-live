from app.models import Role, User
from sqlalchemy import select


def test_seed_roles_command(app):
    runner = app.test_cli_runner()

    result = runner.invoke(args=["seed-roles"])

    assert result.exit_code == 0
    with app.app_context():
        assert app.extensions["sqlalchemy"].session.scalar(select(Role).where(Role.name == "admin"))


def test_create_admin_command(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=[
            "create-admin",
            "--username",
            "root",
            "--email",
            "root@example.com",
            "--full-name",
            "Root Admin",
            "--password",
            "secret123",
        ]
    )

    assert result.exit_code == 0, result.output
    with app.app_context():
        user = app.extensions["sqlalchemy"].session.scalar(
            select(User).where(User.username == "root")
        )
        assert user is not None
        assert user.is_superadmin is True
        assert user.check_password("secret123")
