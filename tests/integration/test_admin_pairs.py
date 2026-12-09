from app.extensions import db
from app.models import AuditLog, Pair
from app.services.pairs import create_pair
from app.services.players import create_player
from sqlalchemy import select


def _make_players(app):
    with app.app_context():
        first = create_player(full_name="Rahim", display_name="Rahim")
        second = create_player(full_name="Karim", display_name="Karim")
        db.session.commit()
        return first.id, second.id


def test_admin_can_create_pair(admin_client, app):
    player_a_id, player_b_id = _make_players(app)

    response = admin_client.post(
        "/admin/pairs/new",
        data={
            "name": "",
            "player_a_id": str(player_a_id),
            "player_b_id": str(player_b_id),
            "status": "active",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        pair = db.session.scalar(select(Pair).where(Pair.player_a_id == player_a_id))
        assert pair is not None
        assert pair.name == "Rahim / Karim"
        assert pair.status == "active"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "pair_created"))


def test_pair_rejects_the_same_player(admin_client, app):
    player_a_id, _ = _make_players(app)

    response = admin_client.post(
        "/admin/pairs/new",
        data={
            "name": "Invalid",
            "player_a_id": str(player_a_id),
            "player_b_id": str(player_a_id),
            "status": "active",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "two different players" in response.get_data(as_text=True)


def test_admin_can_edit_pair(admin_client, app):
    player_a_id, player_b_id = _make_players(app)
    with app.app_context():
        pair = create_pair(
            name="Old Pair",
            player_a_id=player_a_id,
            player_b_id=player_b_id,
        )
        db.session.commit()
        pair_id = pair.id

    response = admin_client.post(
        f"/admin/pairs/{pair_id}/edit",
        data={
            "name": "New Pair",
            "player_a_id": str(player_a_id),
            "player_b_id": str(player_b_id),
            "status": "inactive",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        pair = db.session.get(Pair, pair_id)
        assert pair.name == "New Pair"
        assert pair.status == "inactive"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "pair_updated"))


def test_admin_can_archive_pair(admin_client, app):
    player_a_id, player_b_id = _make_players(app)
    with app.app_context():
        pair = create_pair(
            name="Archive Pair",
            player_a_id=player_a_id,
            player_b_id=player_b_id,
        )
        db.session.commit()
        pair_id = pair.id

    response = admin_client.post(f"/admin/pairs/{pair_id}/toggle-active", follow_redirects=False)

    assert response.status_code == 302
    with app.app_context():
        pair = db.session.get(Pair, pair_id)
        assert pair.is_active is False
        assert pair.status == "inactive"


def test_pair_list_shows_pairs(admin_client, app):
    player_a_id, player_b_id = _make_players(app)
    with app.app_context():
        create_pair(
            name="Visible Pair",
            player_a_id=player_a_id,
            player_b_id=player_b_id,
        )
        db.session.commit()

    response = admin_client.get("/admin/pairs/?lang=en")

    assert response.status_code == 200
    assert "Visible Pair" in response.get_data(as_text=True)
