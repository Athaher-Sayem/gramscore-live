from datetime import date, datetime

from app.extensions import db
from app.models import Tournament, TournamentEntry
from app.services.fixtures import create_manual_match
from app.services.players import create_player
from app.services.standings import compute_standings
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
    name="Standings Cup",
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
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 21),
            format="round_robin",
            status="draft",
            max_entries=16,
        )
        db.session.commit()
        return tournament.id


def _make_team(app, sports, division_id, name, sport="football"):
    with app.app_context():
        team = create_team(name=name, sport_id=sports[sport], home_location_id=division_id)
        db.session.commit()
        return team.id


def _make_player(app, sports, name):
    with app.app_context():
        player = create_player(
            full_name=name, display_name=name, primary_sport_id=sports["badminton"]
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
    app, tournament_id, side_a_entry_id, side_b_entry_id, score_summary, winner_side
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


def test_football_standings(app, sports, categories, default_rulesets, division_id):
    tournament_id = _make_tournament(app, sports, categories, default_rulesets, division_id)
    teams = [
        _make_team(app, sports, division_id, name)
        for name in ("Team A", "Team B", "Team C", "Team D")
    ]
    entries = _add_entries(app, tournament_id, "team", teams)
    _completed_match(app, tournament_id, entries[0], entries[1], {"a": 2, "b": 1}, "A")
    _completed_match(app, tournament_id, entries[2], entries[3], {"a": 3, "b": 0}, "A")
    _completed_match(app, tournament_id, entries[0], entries[2], {"a": 1, "b": 1}, None)

    with app.app_context():
        standings = compute_standings(db.session.get(Tournament, tournament_id))

    assert [row["entry"].display_name for row in standings] == [
        "Team C",
        "Team A",
        "Team B",
        "Team D",
    ]
    assert standings[0]["points"] == 4
    assert standings[0]["goal_difference"] == 3
    assert standings[1]["goal_difference"] == 1


def test_cricket_standings_and_net_run_rate(app, sports, categories, default_rulesets, division_id):
    tournament_id = _make_tournament(
        app,
        sports,
        categories,
        default_rulesets,
        division_id,
        sport="cricket",
        category_name="T20",
        name="Cricket Cup",
    )
    teams = [
        _make_team(app, sports, division_id, name, sport="cricket") for name in ("Team A", "Team B")
    ]
    entries = _add_entries(app, tournament_id, "team", teams)
    _completed_match(
        app,
        tournament_id,
        entries[0],
        entries[1],
        {"a": {"runs": 160, "overs": 20.0}, "b": {"runs": 140, "overs": 20.0}},
        "A",
    )

    with app.app_context():
        standings = compute_standings(db.session.get(Tournament, tournament_id))

    assert standings[0]["entry"].display_name == "Team A"
    assert standings[0]["points"] == 2
    assert standings[0]["net_run_rate"] == 1.0
    assert standings[1]["net_run_rate"] == -1.0


def test_badminton_standings(app, sports, categories, default_rulesets, division_id):
    tournament_id = _make_tournament(
        app,
        sports,
        categories,
        default_rulesets,
        division_id,
        sport="badminton",
        category_name="Men's Singles",
        name="Badminton Cup",
    )
    players = [_make_player(app, sports, name) for name in ("Rahim", "Karim")]
    entries = _add_entries(app, tournament_id, "player", players)
    _completed_match(
        app,
        tournament_id,
        entries[0],
        entries[1],
        {"a": {"games": 2, "points": 42}, "b": {"games": 1, "points": 35}},
        "A",
    )

    with app.app_context():
        standings = compute_standings(db.session.get(Tournament, tournament_id))

    assert standings[0]["entry"].display_name == "Rahim"
    assert standings[0]["wins"] == 1
    assert standings[0]["games_difference"] == 1
    assert standings[0]["points_difference"] == 7
