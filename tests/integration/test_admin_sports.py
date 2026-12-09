from app.extensions import db
from app.models import AuditLog, Sport, SportCategory
from app.services.sports import create_category
from sqlalchemy import func, select


def test_seed_route_is_idempotent(admin_client, app, sports):
    with app.app_context():
        sport_count = db.session.scalar(select(func.count(Sport.id)))
        category_count = db.session.scalar(select(func.count(SportCategory.id)))

    admin_client.post("/admin/sports/seed")
    admin_client.post("/admin/sports/seed")

    with app.app_context():
        assert db.session.scalar(select(func.count(Sport.id))) == sport_count == 3
        assert db.session.scalar(select(func.count(SportCategory.id))) == category_count


def test_admin_can_edit_a_sport(admin_client, app, sports):
    response = admin_client.post(
        f"/admin/sports/{sports['football']}/edit",
        data={
            "name": "Football",
            "name_bn": "ফুটবল",
            "sort_order": 5,
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        sport = db.session.get(Sport, sports["football"])
        assert sport.sort_order == 5
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "sport_updated"))


def test_admin_can_create_a_category(admin_client, app, sports):
    response = admin_client.post(
        "/admin/sports/categories/new",
        data={
            "sport_id": str(sports["football"]),
            "name": "Test Cup",
            "name_bn": "টেস্ট কাপ",
            "participant_type": "team",
            "default_players_per_side": 11,
            "sort_order": 10,
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        category = db.session.scalar(select(SportCategory).where(SportCategory.name == "Test Cup"))
        assert category is not None
        assert category.participant_type == "team"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "category_created"))


def test_duplicate_category_is_rejected(admin_client, app, sports):
    with app.app_context():
        create_category(
            sport_id=sports["football"],
            name="Test Cup",
            name_bn=None,
            participant_type="team",
            default_players_per_side=11,
        )
        db.session.commit()

    response = admin_client.post(
        "/admin/sports/categories/new",
        data={
            "sport_id": str(sports["football"]),
            "name": "Test Cup",
            "participant_type": "team",
            "default_players_per_side": 11,
            "sort_order": 0,
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "already exists" in response.get_data(as_text=True)


def test_admin_can_edit_a_category(admin_client, app, sports):
    with app.app_context():
        category = create_category(
            sport_id=sports["football"],
            name="Test Cup",
            name_bn=None,
            participant_type="team",
            default_players_per_side=11,
        )
        db.session.commit()
        category_id = category.id

    response = admin_client.post(
        f"/admin/sports/categories/{category_id}/edit",
        data={
            "sport_id": str(sports["football"]),
            "name": "Test Cup",
            "name_bn": "টেস্ট কাপ",
            "participant_type": "team",
            "default_players_per_side": 7,
            "sort_order": 2,
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        category = db.session.get(SportCategory, category_id)
        assert category.default_players_per_side == 7
        assert category.name_bn == "টেস্ট কাপ"


def test_sports_page_lists_seeded_categories(admin_client, sports):
    response = admin_client.get("/admin/sports/?lang=en")

    body = response.get_data(as_text=True)
    assert "Open Football" in body
    assert "T20" in body
    assert "Men&#39;s Singles" in body
