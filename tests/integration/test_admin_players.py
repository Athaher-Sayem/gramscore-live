from app.extensions import db
from app.models import AuditLog, Player
from app.services.players import create_player
from sqlalchemy import select


def _post_player(client, full_name, **overrides):
    data = {
        "full_name": full_name,
        "display_name": "",
        "nickname": "",
        "primary_location_id": "",
        "primary_sport_id": "",
        "position": "",
        "gender": "",
        "age_category": "",
        "biography": "",
        "contact_phone": "",
        "contact_email": "",
        "is_public": "y",
        "is_active": "y",
    }
    data.update(overrides)
    return client.post(
        "/admin/players/new",
        data=data,
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def test_admin_can_create_player(admin_client, app, sports, division_id):
    response = _post_player(
        admin_client,
        "Rahim Uddin",
        primary_sport_id=str(sports["football"]),
        primary_location_id=str(division_id),
    )

    assert response.status_code == 302
    with app.app_context():
        player = db.session.scalar(select(Player).where(Player.full_name == "Rahim Uddin"))
        assert player is not None
        assert player.display_name == "Rahim Uddin"
        assert player.slug == "rahim-uddin"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "player_created"))


def test_duplicate_player_names_are_allowed(app):
    with app.app_context():
        first = create_player(full_name="Rahim", display_name="Rahim")
        second = create_player(full_name="Rahim", display_name="Rahim")
        db.session.commit()

        assert first.slug == "rahim"
        assert second.slug == "rahim-2"


def test_admin_can_edit_player(admin_client, app):
    with app.app_context():
        player = create_player(full_name="Old Player", display_name="Old Player")
        db.session.commit()
        player_id = player.id

    response = admin_client.post(
        f"/admin/players/{player_id}/edit",
        data={
            "full_name": "New Player",
            "display_name": "New Player",
            "nickname": "NP",
            "primary_location_id": "",
            "primary_sport_id": "",
            "position": "Forward",
            "gender": "male",
            "age_category": "Open",
            "biography": "",
            "contact_phone": "",
            "contact_email": "",
            "is_public": "y",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        player = db.session.get(Player, player_id)
        assert player.full_name == "New Player"
        assert player.nickname == "NP"
        assert player.position == "Forward"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "player_updated"))


def test_admin_can_archive_player(admin_client, app):
    with app.app_context():
        player = create_player(full_name="Archive Player", display_name="Archive Player")
        db.session.commit()
        player_id = player.id

    response = admin_client.post(
        f"/admin/players/{player_id}/toggle-active", follow_redirects=False
    )

    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Player, player_id).is_active is False


def test_player_search_filters_results(admin_client, app):
    with app.app_context():
        create_player(full_name="Rahim Uddin", display_name="Rahim Uddin")
        create_player(full_name="Karim Mia", display_name="Karim Mia")
        db.session.commit()

    response = admin_client.get("/admin/players/?q=rahim&lang=en")

    body = response.get_data(as_text=True)
    assert "Rahim Uddin" in body
    assert "Karim Mia" not in body


def test_player_requires_a_name(admin_client):
    response = _post_player(admin_client, "")

    assert response.status_code == 200
    assert "required" in response.get_data(as_text=True).lower()
