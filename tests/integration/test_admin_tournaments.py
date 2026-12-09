from datetime import date, datetime

from app.extensions import db
from app.models import AuditLog, Match, Tournament, TournamentEntry, TournamentStaff
from app.services.fixtures import create_manual_match
from app.services.players import create_player
from app.services.teams import create_team
from app.services.tournaments import add_entry, create_tournament
from sqlalchemy import select
from tests.factories import make_user


def _make_tournament(
    app,
    sports,
    categories,
    default_rulesets,
    division_id,
    *,
    sport="football",
    category_name="Open Football",
    format="round_robin",
    name="Test Cup",
    start_date=date(2026, 12, 20),
    end_date=date(2026, 12, 21),
):
    with app.app_context():
        organizer = make_user(username="organizer", roles=("admin",))
        tournament = create_tournament(
            name=name,
            sport_id=sports[sport],
            category_id=categories[category_name],
            organizer_id=organizer.id,
            location_id=division_id,
            venue_id=None,
            ruleset_id=default_rulesets[sport],
            start_date=start_date,
            end_date=end_date,
            format=format,
            status="draft",
            max_entries=16,
        )
        db.session.commit()
        return tournament.id


def _make_team(app, sports, division_id, name, sport="football"):
    with app.app_context():
        team = create_team(
            name=name,
            sport_id=sports[sport],
            home_location_id=division_id,
        )
        db.session.commit()
        return team.id


def _make_player(app, sports, name):
    with app.app_context():
        player = create_player(
            full_name=name,
            display_name=name,
            primary_sport_id=sports["badminton"],
        )
        db.session.commit()
        return player.id


def _add_entries(app, tournament_id, entry_type, participant_ids):
    with app.app_context():
        tournament = db.session.get(Tournament, tournament_id)
        for participant_id in participant_ids:
            add_entry(
                tournament,
                entry_type=entry_type,
                participant_id=participant_id,
                status="approved",
            )
        db.session.commit()
        entries = db.session.scalars(
            select(TournamentEntry)
            .where(TournamentEntry.tournament_id == tournament_id)
            .order_by(TournamentEntry.id)
        ).all()
        return [entry.id for entry in entries]


def _completed_match(
    app,
    tournament_id,
    side_a_entry_id,
    side_b_entry_id,
    score_summary,
    winner_side,
):
    with app.app_context():
        tournament = db.session.get(Tournament, tournament_id)
        match = create_manual_match(
            tournament,
            side_a_entry_id=side_a_entry_id,
            side_b_entry_id=side_b_entry_id,
            scheduled_at=datetime(2026, 12, 20, 10, 0),
            created_by_id=None,
        )
        match.status = "completed"
        match.score_summary = score_summary
        match.winner_side = winner_side
        db.session.commit()
        return match.id


def test_admin_can_create_tournament(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    response = admin_client.post(
        "/admin/tournaments/new",
        data={
            "name": "Gram Cup",
            "description": "Local football",
            "sport_id": str(sports["football"]),
            "category_id": str(categories["Open Football"]),
            "location_id": str(division_id),
            "venue_id": "",
            "ruleset_id": str(default_rulesets["football"]),
            "start_date": "2026-12-20",
            "end_date": "2026-12-21",
            "registration_deadline": "2026-12-15",
            "registration_fee": "500.00",
            "prize_info": "Trophy",
            "format": "round_robin",
            "status": "draft",
            "max_entries": "8",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        tournament = db.session.scalar(select(Tournament).where(Tournament.name == "Gram Cup"))
        assert tournament is not None
        assert tournament.slug == "gram-cup"
        staff = db.session.scalar(
            select(TournamentStaff).where(
                TournamentStaff.tournament_id == tournament.id,
                TournamentStaff.role == "organizer",
            )
        )
        assert staff is not None
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "tournament_created"))


def test_tournament_category_must_match_sport(
    admin_client, sports, categories, default_rulesets, division_id
):
    response = admin_client.post(
        "/admin/tournaments/new",
        data={
            "name": "Wrong Sport Cup",
            "sport_id": str(sports["football"]),
            "category_id": str(categories["Men's Singles"]),
            "location_id": str(division_id),
            "ruleset_id": str(default_rulesets["football"]),
            "start_date": "2026-12-20",
            "end_date": "2026-12-21",
            "format": "round_robin",
            "status": "draft",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "does not belong to the sport" in response.get_data(as_text=True)


def test_tournament_status_transition(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/status",
        data={"status": "registration_open"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Tournament, tournament_id).status == "registration_open"

    admin_client.post(
        f"/admin/tournaments/{tournament_id}/status",
        data={"status": "completed"},
        follow_redirects=False,
    )
    with app.app_context():
        assert db.session.get(Tournament, tournament_id).status == "registration_open"


def test_admin_can_add_entry_and_approve(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)
    team_id = _make_team(app, sports, division_id, "South Para FC")

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/entries/new",
        data={
            "entry_type": "team",
            "participant_id": str(team_id),
            "seed": "1",
            "status": "pending",
            "notes": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        entry = db.session.scalar(
            select(TournamentEntry).where(TournamentEntry.tournament_id == tournament_id)
        )
        assert entry is not None
        assert entry.status == "pending"
        entry_id = entry.id

    admin_client.post(
        f"/admin/tournaments/{tournament_id}/entries/{entry_id}/status",
        data={"status": "approved"},
        follow_redirects=False,
    )

    with app.app_context():
        assert db.session.get(TournamentEntry, entry_id).status == "approved"


def test_duplicate_entry_is_rejected(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)
    team_id = _make_team(app, sports, division_id, "South Para FC")
    _add_entries(app, tournament_id, "team", [team_id])

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/entries/new",
        data={
            "entry_type": "team",
            "participant_id": str(team_id),
            "status": "approved",
            "notes": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "already entered" in response.get_data(as_text=True)


def test_generate_round_robin_fixtures(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)
    team_ids = [
        _make_team(app, sports, division_id, name)
        for name in ("Team A", "Team B", "Team C", "Team D")
    ]
    _add_entries(app, tournament_id, "team", team_ids)

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/generate-fixtures",
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        matches = db.session.scalars(
            select(Match).where(Match.tournament_id == tournament_id)
        ).all()
        assert len(matches) == 6
        assert all(match.side("A") and match.side("B") for match in matches)
        assert db.session.scalar(select(AuditLog).where(AuditLog.action == "fixtures_generated"))


def test_generate_knockout_fixtures(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(
        app,
        sports,
        categories,
        default_rulesets,
        division_id,
        format="knockout",
    )
    team_ids = [
        _make_team(app, sports, division_id, name)
        for name in ("Team A", "Team B", "Team C", "Team D")
    ]
    _add_entries(app, tournament_id, "team", team_ids)

    admin_client.post(
        f"/admin/tournaments/{tournament_id}/generate-fixtures",
        follow_redirects=False,
    )

    with app.app_context():
        matches = db.session.scalars(
            select(Match).where(Match.tournament_id == tournament_id)
        ).all()
        assert len(matches) == 3
        final = next(match for match in matches if match.round_name == "Final")
        assert final.side("A").source_match_id is not None
        assert final.side("B").source_match_id is not None


def test_generate_group_knockout_fixtures(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(
        app,
        sports,
        categories,
        default_rulesets,
        division_id,
        format="group_knockout",
    )
    team_ids = [
        _make_team(app, sports, division_id, name)
        for name in ("Team A", "Team B", "Team C", "Team D")
    ]
    _add_entries(app, tournament_id, "team", team_ids)

    admin_client.post(
        f"/admin/tournaments/{tournament_id}/generate-fixtures",
        follow_redirects=False,
    )

    with app.app_context():
        matches = db.session.scalars(
            select(Match).where(Match.tournament_id == tournament_id)
        ).all()
        assert len(matches) == 5
        assert {match.group_name for match in matches if match.group_name} == {
            "Group A",
            "Group B",
        }


def test_generate_requires_approved_entries(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/generate-fixtures",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Approve at least two entries" in response.get_data(as_text=True)


def test_staff_add_and_remove(admin_client, app, sports, categories, default_rulesets, division_id):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)
    with app.app_context():
        scorer = make_user(username="scorer1", roles=("scorer",))
        scorer_id = scorer.id

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/staff/add",
        data={"user_id": str(scorer_id), "role": "scorer"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        staff = db.session.scalar(
            select(TournamentStaff).where(
                TournamentStaff.tournament_id == tournament_id,
                TournamentStaff.user_id == scorer_id,
            )
        )
        assert staff is not None
        staff_id = staff.id

    response = admin_client.post(
        f"/admin/tournaments/{tournament_id}/staff/{staff_id}/remove",
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(TournamentStaff, staff_id) is None


def test_tournament_detail_renders(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)
    team_ids = [_make_team(app, sports, division_id, name) for name in ("Team A", "Team B")]
    _add_entries(app, tournament_id, "team", team_ids)

    response = admin_client.get(f"/admin/tournaments/{tournament_id}?lang=en")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Test Cup" in body
    assert "Team A" in body
