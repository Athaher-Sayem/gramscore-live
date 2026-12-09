from app.models import AuditLog, User
from sqlalchemy import select
from tests.factories import make_user, role_id
from tests.integration.test_auth import login


def _login_superadmin(client, app, username="root"):
    with app.app_context():
        user = make_user(username=username, roles=(), is_superadmin=True)
        user_id = user.id
    login(client, username=username)
    return user_id


def _create_user_via_form(client, username="newuser", email=None, role_ids=None, **overrides):
    data = {
        "username": username,
        "email": email or f"{username}@example.com",
        "full_name": username.replace("_", " ").title(),
        "phone": "",
        "locale": "bn",
        "roles": [str(role_id) for role_id in (role_ids or [])],
        "is_active": "y",
        "password": "newsecret123",
        "confirm_password": "newsecret123",
    }
    data.update(overrides)
    return client.post("/admin/users/new", data=data, follow_redirects=False)


def test_superadmin_can_list_users(client, app):
    with app.app_context():
        make_user(username="rahim", full_name="Rahim Uddin", roles=("scorer",))
    _login_superadmin(client, app)

    response = client.get("/admin/users?lang=en")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Rahim Uddin" in body
    assert "@rahim" in body


def test_superadmin_can_create_user_and_audit_it(client, app):
    with app.app_context():
        scorer_id = role_id("scorer")
    _login_superadmin(client, app)

    response = _create_user_via_form(client, role_ids=[scorer_id])

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/users")
    with app.app_context():
        user = app.extensions["sqlalchemy"].session.scalar(
            select(User).where(User.username == "newuser")
        )
        assert user is not None
        assert user.check_password("newsecret123")
        log = app.extensions["sqlalchemy"].session.scalar(
            select(AuditLog).where(AuditLog.action == "user_created")
        )
        assert log is not None
        assert log.after_data["username"] == "newuser"


def test_create_user_requires_a_password(client, app):
    with app.app_context():
        scorer_id = role_id("scorer")
    _login_superadmin(client, app)

    response = _create_user_via_form(client, role_ids=[scorer_id], password="", confirm_password="")

    assert response.status_code == 200
    assert "Password is required" in response.get_data(as_text=True)


def test_duplicate_username_is_rejected(client, app):
    with app.app_context():
        make_user(username="taken", roles=("scorer",))
        scorer_id = role_id("scorer")
    _login_superadmin(client, app)

    response = _create_user_via_form(client, username="taken", role_ids=[scorer_id])

    assert response.status_code == 200
    assert "already taken" in response.get_data(as_text=True)


def test_superadmin_can_edit_user(client, app):
    with app.app_context():
        target = make_user(username="target", full_name="Old Name", roles=("scorer",))
        target_id = target.id
        scorer_id = role_id("scorer")
    _login_superadmin(client, app)

    response = client.post(
        f"/admin/users/{target_id}/edit",
        data={
            "username": "target",
            "email": "target@example.com",
            "full_name": "New Name",
            "phone": "",
            "locale": "en",
            "roles": [str(scorer_id)],
            "is_active": "y",
            "password": "",
            "confirm_password": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        user = app.extensions["sqlalchemy"].session.get(User, target_id)
        assert user.full_name == "New Name"
        assert user.locale == "en"
        assert app.extensions["sqlalchemy"].session.scalar(
            select(AuditLog).where(AuditLog.action == "user_updated")
        )


def test_superadmin_cannot_deactivate_self(client, app):
    root_id = _login_superadmin(client, app)

    response = client.post(f"/admin/users/{root_id}/toggle-active", follow_redirects=True)

    assert response.status_code == 200
    with app.app_context():
        user = app.extensions["sqlalchemy"].session.get(User, root_id)
        assert user.is_active is True


def test_superadmin_can_deactivate_another_user(client, app):
    with app.app_context():
        target = make_user(username="target", roles=("scorer",))
        target_id = target.id
    _login_superadmin(client, app)

    response = client.post(f"/admin/users/{target_id}/toggle-active", follow_redirects=False)

    assert response.status_code == 302
    with app.app_context():
        user = app.extensions["sqlalchemy"].session.get(User, target_id)
        assert user.is_active is False
        assert app.extensions["sqlalchemy"].session.scalar(
            select(AuditLog).where(AuditLog.action == "user_deactivated")
        )


def test_admin_cannot_manage_users(client, app):
    with app.app_context():
        make_user(username="admin", roles=("admin",))
    login(client, username="admin")

    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/users/new").status_code == 403
    assert client.get("/admin/").status_code == 200


def test_only_superadmin_can_create_superadmin(client, app):
    with app.app_context():
        make_user(username="admin", roles=("admin",))
        scorer_id = role_id("scorer")
    login(client, username="admin")

    response = _create_user_via_form(
        client, username="wannabe", role_ids=[scorer_id], is_superadmin="y"
    )

    assert response.status_code == 403


def test_admin_cannot_edit_superadmin(client, app):
    with app.app_context():
        make_user(username="admin", roles=("admin",))
        root = make_user(username="root", roles=(), is_superadmin=True)
        root_id = root.id
    login(client, username="admin")

    response = client.get(f"/admin/users/{root_id}/edit")

    assert response.status_code == 403


def test_superadmin_can_create_superadmin(client, app):
    with app.app_context():
        scorer_id = role_id("scorer")
    _login_superadmin(client, app)

    response = _create_user_via_form(
        client, username="root2", role_ids=[scorer_id], is_superadmin="y"
    )

    assert response.status_code == 302
    with app.app_context():
        user = app.extensions["sqlalchemy"].session.scalar(
            select(User).where(User.username == "root2")
        )
        assert user.is_superadmin is True
        assert any(role.name == "admin" for role in user.roles)


def test_audit_log_lists_events(client, app):
    with app.app_context():
        scorer_id = role_id("scorer")
    _login_superadmin(client, app)
    _create_user_via_form(client, role_ids=[scorer_id])

    response = client.get("/admin/audit?lang=en")

    assert response.status_code == 200
    assert "User Created" in response.get_data(as_text=True)


def test_user_search_filters_results(client, app):
    with app.app_context():
        make_user(username="rahim", full_name="Rahim Uddin", roles=("scorer",))
        make_user(username="karim", full_name="Karim Mia", roles=("scorer",))
    _login_superadmin(client, app)

    response = client.get("/admin/users?q=rahim&lang=en")

    body = response.get_data(as_text=True)
    assert "Rahim Uddin" in body
    assert "Karim Mia" not in body
