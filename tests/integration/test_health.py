import json


def test_health_endpoint_reports_database_status(client):
    response = client.get("/healthz")

    assert response.status_code == 200
    payload = json.loads(response.get_data(as_text=True))
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["app"] == "GramScore"


def test_health_endpoint_is_not_cacheable(client):
    response = client.get("/healthz")

    assert response.headers["Cache-Control"] == "no-store"
