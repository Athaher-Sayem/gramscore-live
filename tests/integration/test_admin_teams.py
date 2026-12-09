from app.extensions import db
from app.models import AuditLog, Team, TeamMembership
from app.services.players import create_player
from app.services.teams import add_member, create_team
from sqlalchemy import select


def _post_team(client, name, sport_id, home_location_id=None, manager_id=None, **overrides):
    data = {
        "name": name,
        "short_name": "",
        "sport_id": str(sport_id),
        "home_location_id": str(home_location_id) if home_location_id else "",
        "founded_year": "",
        "manager_id": str(manager_id) if manager_id else "",
        "coach_name": "",
        "color_primary": "#0d6b3f",
        "color_secondary": "",
        "contact_phone": "",
        "contact_email": "",
        "description": "",
        "is_active": "y",
    }
    data.update(overrides)
    return client.post(
        "/admin/teams/new",
        data=data,
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def _make_player(app, name):
    with app.app_context():
        player = create_player(full_name=name, display_name=name)
        db.session.commit()
        return player.id


def test_admin_can_create_team(admin_client, app, sports, division_id, team_manager_id):
    response = _post_team(
        admin_client,
        "South Para FC",
        sports["football"],
        home_location_id=division_id,
        manager_id=team_manager_id,
        short_name="SPFC",
        founded_year=2015,
    )

    assert response.status_code == 302
    with app.app_context():
        team = db.session.scalar(select(Team).where(Team.name == "South Para FC"))
        assert team is not None
        assert team.slug == "south-para-fc"
        assert team.manager_id == team_manager_id
        assert team.founded_year == 2015
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "team_created"))


def test_team_requires_a_sport(admin_client, sports):
    response = _post_team(admin_client, "No Sport FC", "")

    assert response.status_code == 200
    assert "required" in response.get_data(as_text=True).lower()


def test_team_slug_is_unique(app, sports):
    with app.app_context():
        first = create_team(name="South Para FC", sport_id=sports["football"])
        second = create_team(name="South Para FC", sport_id=sports["football"])
        db.session.commit()

        assert first.slug == "south-para-fc"
        assert second.slug == "south-para-fc-2"


def test_admin_can_edit_team(admin_client, app, sports, division_id):
    with app.app_context():
        team = create_team(name="Old FC", sport_id=sports["football"], home_location_id=division_id)
        db.session.commit()
        team_id = team.id

    response = admin_client.post(
        f"/admin/teams/{team_id}/edit",
        data={
            "name": "New FC",
            "short_name": "NFC",
            "sport_id": str(sports["football"]),
            "home_location_id": str(division_id),
            "founded_year": 2020,
            "manager_id": "",
            "coach_name": "Coach",
            "color_primary": "#12804c",
            "color_secondary": "#f2b705",
            "contact_phone": "",
            "contact_email": "",
            "description": "Updated",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        team = db.session.get(Team, team_id)
        assert team.name == "New FC"
        assert team.short_name == "NFC"
        assert team.color_primary == "#12804c"
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "team_updated"))


def test_admin_can_archive_team(admin_client, app, sports):
    with app.app_context():
        team = create_team(name="Archive FC", sport_id=sports["football"])
        db.session.commit()
        team_id = team.id

    response = admin_client.post(f"/admin/teams/{team_id}/toggle-active", follow_redirects=False)

    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Team, team_id).is_active is False


def test_admin_can_add_roster_member(admin_client, app, sports):
    player_id = _make_player(app, "Rahim Uddin")
    with app.app_context():
        team = create_team(name="Roster FC", sport_id=sports["football"])
        db.session.commit()
        team_id = team.id

    response = admin_client.post(
        f"/admin/teams/{team_id}/roster/add",
        data={
            "player_id": str(player_id),
            "jersey_number": "10",
            "position": "Forward",
            "is_captain": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        membership = db.session.scalar(
            select(TeamMembership).where(
                TeamMembership.team_id == team_id,
                TeamMembership.player_id == player_id,
            )
        )
        assert membership is not None
        assert membership.jersey_number == 10
        assert membership.is_captain is True
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "roster_member_added"))


def test_roster_captain_is_unique(admin_client, app, sports):
    first_player_id = _make_player(app, "Rahim")
    second_player_id = _make_player(app, "Karim")
    with app.app_context():
        team = create_team(name="Captain FC", sport_id=sports["football"])
        db.session.commit()
        team_id = team.id

    admin_client.post(
        f"/admin/teams/{team_id}/roster/add",
        data={
            "player_id": str(first_player_id),
            "is_captain": "y",
        },
    )
    admin_client.post(
        f"/admin/teams/{team_id}/roster/add",
        data={
            "player_id": str(second_player_id),
            "is_captain": "y",
        },
    )

    with app.app_context():
        captains = db.session.scalars(
            select(TeamMembership).where(
                TeamMembership.team_id == team_id,
                TeamMembership.is_active.is_(True),
                TeamMembership.is_captain.is_(True),
            )
        ).all()
        assert len(captains) == 1
        assert captains[0].player_id == second_player_id


def test_duplicate_roster_player_is_rejected(admin_client, app, sports):
    player_id = _make_player(app, "Duplicate Player")
    with app.app_context():
        team = create_team(name="Duplicate FC", sport_id=sports["football"])
        db.session.commit()
        team_id = team.id

    admin_client.post(
        f"/admin/teams/{team_id}/roster/add",
        data={"player_id": str(player_id)},
    )
    response = admin_client.post(
        f"/admin/teams/{team_id}/roster/add",
        data={"player_id": str(player_id)},
    )

    assert response.status_code == 200
    assert "already on the roster" in response.get_data(as_text=True)


def test_admin_can_edit_and_remove_roster_member(admin_client, app, sports):
    player_id = _make_player(app, "Editable Player")
    with app.app_context():
        team = create_team(name="Edit Roster FC", sport_id=sports["football"])
        db.session.commit()
        team_id = team.id
        membership = add_member(team, player_id=player_id, jersey_number=7)
        db.session.commit()
        membership_id = membership.id

    response = admin_client.post(
        f"/admin/teams/{team_id}/roster/{membership_id}/edit",
        data={
            "player_id": str(player_id),
            "jersey_number": "9",
            "position": "Midfielder",
            "is_active": "y",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        membership = db.session.get(TeamMembership, membership_id)
        assert membership.jersey_number == 9
        assert membership.position == "Midfielder"

    response = admin_client.post(
        f"/admin/teams/{team_id}/roster/{membership_id}/remove",
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        membership = db.session.get(TeamMembership, membership_id)
        assert membership.is_active is False


def test_roster_page_lists_players(admin_client, app, sports):
    player_id = _make_player(app, "Visible Player")
    with app.app_context():
        team = create_team(name="Visible FC", sport_id=sports["football"])
        db.session.commit()
        team_id = team.id
        add_member(team, player_id=player_id, jersey_number=4)
        db.session.commit()

    response = admin_client.get(f"/admin/teams/{team_id}/roster?lang=en")

    assert response.status_code == 200
    assert "Visible Player" in response.get_data(as_text=True)
