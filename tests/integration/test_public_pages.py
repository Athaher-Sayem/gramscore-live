def test_homepage_renders_in_bengali_by_default(client):
    response = client.get("/")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "GramScore" in body
    assert "স্থানীয় খেলা। সবখানে লাইভ।" in body
    assert "এই মুহূর্তে কোনো ম্যাচ লাইভ নেই।" in body


def test_homepage_renders_in_english_when_requested(client):
    response = client.get("/?lang=en")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Local Sports. Live Everywhere." in body
    assert "No matches are live right now." in body


def test_language_switch_persists_in_session(client):
    response = client.get("/language/en?next=/")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    response = client.get("/")
    assert "Local Sports. Live Everywhere." in response.get_data(as_text=True)


def test_language_switch_rejects_external_next_url(client):
    response = client.get("/language/en?next=https://evil.example/steal")

    assert response.status_code == 302
    assert response.headers["Location"] == "/"


def test_unknown_language_returns_not_found(client):
    response = client.get("/language/fr")

    assert response.status_code == 404


def test_security_headers_are_present(client):
    response = client.get("/")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_not_found_page_renders(client):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.get_data(as_text=True)
    assert "404" in body
    assert "পৃষ্ঠা পাওয়া যায়নি" in body


def test_homepage_uses_local_assets_only(client):
    response = client.get("/")
    body = response.get_data(as_text=True)

    assert "/static/css/main.css" in body
    assert "/static/js/app.js" in body
    assert "cdn." not in body
