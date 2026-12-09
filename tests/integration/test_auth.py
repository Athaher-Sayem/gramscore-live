from urllib.parse import quote

from tests.factories import make_user


def login(client, username="admin", password="secret123", next_url=None):
    url = "/auth/login?lang=en"
    if next_url:
        url = f"{url}&next={quote(next_url)}"
    return client.post(
        url,
        data={"username": username, "password": password},
        follow_redirects=False,
    )


def test_login_page_renders(client):
    response = client.get("/auth/login?lang=en")

    assert response.status_code == 200
    assert "Sign in" in response.get_data(as_text=True)


def test_login_with_valid_credentials_opens_admin(client, app):
    with app.app_context():
        make_user()

    response = login(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/")
    assert client.get("/admin/?lang=en").status_code == 200


def test_login_with_invalid_password_shows_generic_error(client, app):
    with app.app_context():
        make_user()

    response = login(client, password="wrong-password")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Invalid username or password." in body
    assert client.get("/admin/").status_code == 302


def test_inactive_user_cannot_login(client, app):
    with app.app_context():
        make_user(is_active=False)

    response = login(client)

    assert response.status_code == 200
    assert "Invalid username or password." in response.get_data(as_text=True)
    assert client.get("/admin/").status_code == 302


def test_login_accepts_email_address(client, app):
    with app.app_context():
        make_user(username="rahim", email="rahim@example.com")

    response = login(client, username="rahim@example.com")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/")


def test_logout_clears_session(client, app):
    with app.app_context():
        make_user()
    login(client)

    response = client.post("/auth/logout", follow_redirects=False)

    assert response.status_code == 302
    assert client.get("/admin/").status_code == 302


def test_protected_admin_redirects_to_login(client):
    response = client.get("/admin/")

    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    assert "next=" in response.headers["Location"]


def test_non_admin_cannot_access_admin(client, app):
    with app.app_context():
        make_user(username="scorer1", roles=("scorer",))

    login(client, username="scorer1")

    assert client.get("/admin/").status_code == 403


def test_superadmin_bypasses_role_check(client, app):
    with app.app_context():
        make_user(username="root", roles=(), is_superadmin=True)

    login(client, username="root")

    assert client.get("/admin/?lang=en").status_code == 200


def test_login_redirects_to_safe_next_url(client, app):
    with app.app_context():
        make_user()

    response = login(client, next_url="/admin/users")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/users")


def test_login_rejects_external_next_url(client, app):
    with app.app_context():
        make_user()

    response = login(client, next_url="https://evil.example/steal")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/")
