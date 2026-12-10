import json

from app.extensions import db
from app.models import AuditLog, Ruleset
from app.services.scoring.rules import FootballRules
from sqlalchemy import select


def test_admin_can_create_ruleset(admin_client, app, sports):
    config = FootballRules(period_minutes=30).model_dump()

    response = admin_client.post(
        "/admin/rulesets/new",
        data={
            "sport_id": str(sports["football"]),
            "name": "30 Minute Football",
            "version": "1",
            "config_json": json.dumps(config),
            "is_default": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        ruleset = db.session.scalar(select(Ruleset).where(Ruleset.name == "30 Minute Football"))
        assert ruleset is not None
        assert ruleset.config["period_minutes"] == 30
        assert ruleset.is_default is True
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "ruleset_created"))


def test_ruleset_rejects_invalid_json(admin_client, sports):
    response = admin_client.post(
        "/admin/rulesets/new",
        data={
            "sport_id": str(sports["football"]),
            "name": "Broken Rules",
            "version": "1",
            "config_json": "{not json",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "not valid" in response.get_data(as_text=True)


def test_ruleset_list_renders(admin_client, sports):
    response = admin_client.get("/admin/rulesets/?lang=en")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "11-a-side" in body
    assert "T20" in body


def test_admin_can_edit_ruleset(admin_client, app, sports):
    with app.app_context():
        ruleset = db.session.scalar(
            select(Ruleset).where(
                Ruleset.sport_id == sports["football"],
                Ruleset.name == "11-a-side",
            )
        )
        ruleset_id = ruleset.id

    config = FootballRules(period_minutes=40).model_dump()
    response = admin_client.post(
        f"/admin/rulesets/{ruleset_id}/edit",
        data={
            "sport_id": str(sports["football"]),
            "name": "11-a-side",
            "version": "2",
            "config_json": json.dumps(config),
            "is_default": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        ruleset = db.session.get(Ruleset, ruleset_id)
        assert ruleset.version == 2
        assert ruleset.config["period_minutes"] == 40
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "ruleset_updated"))
