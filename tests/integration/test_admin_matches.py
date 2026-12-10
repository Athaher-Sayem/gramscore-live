from datetime import date, datetime

from app.extensions import db
from app.models import Match, MatchOfficial, TournamentEntry
from app.services.fixtures import create_manual_match
from app.services.teams import create_team
from app.services.tournaments import add_entry, create_tournament
from sqlalchemy import select
from tests.factories import make_user


def _setup_match(app, sports, categories, default_rulesets, division_id):
    with app.app_context():
        organizer = make_user(username="organizer", roles=("admin",))
        tournament = create_tournament(
            name="Match Cup",
            sport_id=sports["football"],
            category_id=categories["Open Football"],
            organizer_id=organizer.id,
            location_id=division_id,
            venue_id=None,
            ruleset_id=default_rulesets["football"],
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 21),
            format="knockout",
            status="draft",
            max_entries=8,
        )
        teams = [
            create_team(
                name=name,
                sport_id=sports["football"],
                home_location_id=division_id,
            )
            for name in ("Team A", "Team B")
        ]
        db.session.flush()
        for index, team in enumerate(teams):
            add_entry(
                tournament,
                entry_type="team",
                participant_id=team.id,
                seed=index + 1,
                status="approved",
            )
        db.session.commit()
        entries = db.session.scalars(
            select(TournamentEntry)
            .where(TournamentEntry.tournament_id == tournament.id)
            .order_by(TournamentEntry.id)
        ).all()
        match = create_manual_match(
            tournament,
            side_a_entry_id=entries[0].id,
            side_b_entry_id=entries[1].id,
            scheduled_at=datetime(2026, 12, 20, 10, 0),
            created_by_id=organizer.id,
            round_name="Final",
            stage="knockout",
        )
        db.session.commit()
        return tournament.id, match.id


def test_admin_can_edit_match(admin_client, app, sports, categories, default_rulesets, division_id):
    tournament_id, match_id = _setup_match(app, sports, categories, default_rulesets, division_id)
    with app.app_context():
        scorer = make_user(username="scorer1", roles=("scorer",))
        referee = make_user(username="referee1", roles=("referee",))
        scorer_id = scorer.id
        referee_id = referee.id
        entries = db.session.scalars(
            select(TournamentEntry)
            .where(TournamentEntry.tournament_id == tournament_id)
            .order_by(TournamentEntry.id)
        ).all()

    response = admin_client.post(
        f"/admin/matches/{match_id}/edit",
        data={
            "scheduled_at": "2026-12-20T12:30",
            "status": "ready",
            "side_a_entry_id": str(entries[0].id),
            "side_b_entry_id": str(entries[1].id),
            "side_a_label": "",
            "side_b_label": "",
            "venue_id": "",
            "scorer_id": str(scorer_id),
            "official_id": str(referee_id),
            "round_name": "Final",
            "group_name": "",
            "stage": "knockout",
            "winner_side": "A",
            "result_summary": "Team A won the final.",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        match = db.session.get(Match, match_id)
        assert match.status == "ready"
        assert match.round_name == "Final"
        assert match.winner_side == "A"
        assert match.result_summary == "Team A won the final."
        official = db.session.scalar(
            select(MatchOfficial).where(
                MatchOfficial.match_id == match_id,
                MatchOfficial.user_id == referee_id,
            )
        )
        assert official is not None
        assert official.role == "referee"


def test_match_list_renders(admin_client, app, sports, categories, default_rulesets, division_id):
    _setup_match(app, sports, categories, default_rulesets, division_id)

    response = admin_client.get("/admin/matches/?lang=en")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Team A" in body
    assert "Team B" in body


def test_match_edit_renders(admin_client, app, sports, categories, default_rulesets, division_id):
    _, match_id = _setup_match(app, sports, categories, default_rulesets, division_id)

    response = admin_client.get(f"/admin/matches/{match_id}/edit?lang=en")

    assert response.status_code == 200
    assert "Edit match" in response.get_data(as_text=True)
