from datetime import date, datetime
from uuid import uuid4

import pytest
from app.extensions import db
from app.models import (
    CricketDelivery,
    CricketInnings,
    CricketLineup,
    CricketMatchState,
    CricketWicket,
    Match,
    MatchEvent,
    User,
)
from app.services.cricket_scoring import (
    CricketVersionConflict,
    record_delivery,
    setup_match,
    setup_second_innings,
    state_payload,
    undo_last_delivery,
)
from app.services.fixtures import create_manual_match
from app.services.players import create_player
from app.services.scoring.rules import CricketRules, create_ruleset
from app.services.teams import add_member, create_team
from app.services.tournaments import add_entry, create_tournament
from sqlalchemy import func, select
from tests.factories import make_user
from tests.integration.test_auth import login


def _create_match(app, sports, categories, division_id):
    with app.app_context():
        organizer = make_user(username="organizer", roles=("admin",))
        ruleset = create_ruleset(
            sport_id=sports["cricket"],
            name="Short cricket test",
            version=1,
            config=CricketRules(
                overs=2,
                balls_per_over=6,
                wickets=3,
                players_per_side=5,
                bowler_max_overs=1,
            ).model_dump(),
        )
        tournament = create_tournament(
            name="Cricket Test",
            sport_id=sports["cricket"],
            category_id=categories["Tennis Ball Cricket"],
            organizer_id=organizer.id,
            location_id=division_id,
            venue_id=None,
            ruleset_id=ruleset.id,
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 21),
            format="round_robin",
            status="draft",
            max_entries=8,
        )
        team_players = {}
        teams = []
        for team_name in ("Team A", "Team B"):
            team = create_team(
                name=team_name,
                sport_id=sports["cricket"],
                home_location_id=division_id,
            )
            db.session.flush()
            player_ids = []
            for index in range(7):
                player = create_player(
                    full_name=f"{team_name} Player {index + 1}",
                    display_name=f"{team_name} P{index + 1}",
                    primary_sport_id=sports["cricket"],
                )
                db.session.flush()
                add_member(team, player_id=player.id, jersey_number=index + 1)
                player_ids.append(player.id)
            teams.append(team)
            team_players[team.id] = player_ids

        entries = []
        for team in teams:
            entries.append(
                add_entry(
                    tournament,
                    entry_type="team",
                    participant_id=team.id,
                    status="approved",
                )
            )
        db.session.flush()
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
        players_a = team_players[entries[0].team_id]
        players_b = team_players[entries[1].team_id]
        return match.id, organizer.id, players_a, players_b


def _setup(app, sports, categories, division_id):
    match_id, actor_id, players_a, players_b = _create_match(app, sports, categories, division_id)
    with app.app_context():
        match = db.session.get(Match, match_id)
        setup_match(
            match,
            side_a_players=players_a[:5],
            side_b_players=players_b[:5],
            toss_winner_side="A",
            toss_decision="bat",
            opening_striker_id=players_a[0],
            opening_non_striker_id=players_a[1],
            opening_bowler_id=players_b[0],
        )
        db.session.commit()
    return match_id, actor_id, players_a, players_b


def _delivery(
    app,
    match_id,
    actor_id,
    payload=None,
    client_uuid=None,
    expected_version=None,
):
    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        return record_delivery(
            match_id,
            actor=actor,
            payload=payload or {},
            client_uuid=client_uuid or str(uuid4()),
            expected_version=expected_version if expected_version is not None else match.version,
        )


def _ball(
    app,
    match_id,
    actor_id,
    *,
    runs=0,
    extras_type=None,
    extras_runs=0,
    new_bowler_id=None,
    client_uuid=None,
):
    payload = {
        "runs_batter": runs,
        "extras_type": extras_type,
        "extras_runs": extras_runs,
        "new_bowler_id": new_bowler_id,
    }
    return _delivery(
        app,
        match_id,
        actor_id,
        payload=payload,
        client_uuid=client_uuid,
    )


def _current(app, match_id):
    with app.app_context():
        match = db.session.get(Match, match_id)
        return state_payload(match)


def test_setup_creates_lineups_and_starts_the_match(
    app, sports, categories, default_rulesets, division_id
):
    match_id, _, players_a, players_b = _setup(app, sports, categories, division_id)
    state = _current(app, match_id)

    assert state["state"]["status"] == "live"
    assert len(state["lineups"]) == 10
    assert state["score"]["a"] == {
        "runs": 0,
        "wickets": 0,
        "overs": "0.0",
        "balls_per_over": 6,
    }
    assert state["scorecard"]["current"]["striker_id"] == players_a[0]
    assert state["scorecard"]["current"]["bowler_id"] == players_b[0]
    batting = {row["player_id"]: row for row in state["scorecard"]["batting"]}
    assert batting[players_a[0]]["dismissal"] == "not out"
    assert batting[players_a[4]]["dismissal"] == "did not bat"


def test_delivery_updates_score_and_rotates_strike(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    state = _ball(app, match_id, actor_id, runs=1)

    assert state["score"]["a"]["runs"] == 1
    assert state["score"]["a"]["overs"] == "0.1"
    assert state["scorecard"]["current"]["striker_id"] == players_a[1]
    with app.app_context():
        match = db.session.get(Match, match_id)
        assert match.version == 3
        event = db.session.scalar(select(MatchEvent).where(MatchEvent.match_id == match_id))
        assert event.event_type == "cricket_delivery"
        assert event.seq == 1
        delivery = db.session.scalar(
            select(CricketDelivery).where(CricketDelivery.match_id == match_id)
        )
        assert delivery.is_legal_ball is True


def test_wide_does_not_advance_the_over(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id)
    state = _ball(app, match_id, actor_id, extras_type="wide", extras_runs=1)

    assert state["score"]["a"]["runs"] == 1
    assert state["score"]["a"]["overs"] == "0.0"
    assert state["scorecard"]["extras"]["wides"] == 1

    state = _ball(app, match_id, actor_id)
    assert state["score"]["a"]["overs"] == "0.1"


def test_delivery_is_idempotent(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id)
    client_uuid = str(uuid4())
    _ball(app, match_id, actor_id, runs=2, client_uuid=client_uuid)
    state = _ball(app, match_id, actor_id, runs=2, client_uuid=client_uuid)

    assert state["score"]["a"]["runs"] == 2
    with app.app_context():
        count = db.session.scalar(
            select(func.count(MatchEvent.id)).where(MatchEvent.match_id == match_id)
        )
        assert count == 1


def test_stale_version_is_rejected(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id)
    _ball(app, match_id, actor_id, runs=1)

    with pytest.raises(CricketVersionConflict):
        _delivery(
            app,
            match_id,
            actor_id,
            payload={"runs_batter": 1},
            expected_version=1,
        )


def test_wicket_creates_projection_and_replaces_batter(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, players_b = _setup(app, sports, categories, division_id)
    state = _delivery(
        app,
        match_id,
        actor_id,
        payload={
            "runs_batter": 0,
            "is_wicket": True,
            "wicket_type": "caught",
            "dismissed_player_id": players_a[0],
            "new_batter_id": players_a[2],
            "fielder_id": players_b[1],
        },
    )

    assert state["score"]["a"]["wickets"] == 1
    assert state["scorecard"]["current"]["striker_id"] == players_a[2]
    assert state["scorecard"]["fall_of_wickets"][0]["wickets"] == 1
    with app.app_context():
        wicket = db.session.scalar(select(CricketWicket).where(CricketWicket.match_id == match_id))
        assert wicket.wicket_type == "caught"
        assert wicket.bowler_id == players_b[0]
        assert wicket.fielder_id == players_b[1]


def test_undo_voids_the_last_delivery(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id)
    _ball(app, match_id, actor_id, runs=2)
    _ball(app, match_id, actor_id, runs=4)

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_last_delivery(
            match_id,
            actor=actor,
            reason="Wrong runs",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )
        delivery = db.session.scalar(
            select(CricketDelivery)
            .where(CricketDelivery.match_id == match_id)
            .order_by(CricketDelivery.id.desc())
        )
        assert delivery.is_void is True
        target_event = db.session.get(MatchEvent, delivery.event_id)
        assert target_event.voided_at is not None
        assert target_event.voided_by_id == actor_id
        undo_event = db.session.scalar(
            select(MatchEvent).where(
                MatchEvent.match_id == match_id,
                MatchEvent.event_type == "undo",
            )
        )
        assert undo_event.reason == "Wrong runs"

    assert state["score"]["a"]["runs"] == 2


def test_over_completion_requires_a_new_bowler(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, _, players_b = _setup(app, sports, categories, division_id)
    for _ in range(6):
        _ball(app, match_id, actor_id)

    state = _current(app, match_id)
    assert state["score"]["a"]["overs"] == "1.0"
    assert state["scorecard"]["current"]["bowler_id"] is None

    with pytest.raises(ValueError, match="consecutive overs"):
        _ball(app, match_id, actor_id, new_bowler_id=players_b[0])

    state = _ball(app, match_id, actor_id, new_bowler_id=players_b[1])
    assert state["score"]["a"]["overs"] == "1.1"


def test_first_innings_completion_creates_the_second_innings(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, _, players_b = _setup(app, sports, categories, division_id)
    for _ in range(6):
        _ball(app, match_id, actor_id)
    for _ in range(6):
        _ball(app, match_id, actor_id, new_bowler_id=players_b[1])

    state = _current(app, match_id)
    assert state["state"]["status"] == "interval"
    assert state["scorecard"]["innings"]["status"] == "pending_setup"
    assert state["scorecard"]["innings"]["target"] == 1
    with app.app_context():
        innings = db.session.scalars(
            select(CricketInnings)
            .where(CricketInnings.match_id == match_id)
            .order_by(CricketInnings.innings_number)
        ).all()
        assert [row.innings_number for row in innings] == [1, 2]


def test_second_innings_chase_completes_the_match(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, players_b = _setup(app, sports, categories, division_id)
    for _ in range(6):
        _ball(app, match_id, actor_id)
    for _ in range(6):
        _ball(app, match_id, actor_id, new_bowler_id=players_b[1])

    with app.app_context():
        match = db.session.get(Match, match_id)
        setup_second_innings(
            match,
            opening_striker_id=players_b[0],
            opening_non_striker_id=players_b[1],
            opening_bowler_id=players_a[2],
        )
        db.session.commit()

    state = _ball(app, match_id, actor_id, runs=1)
    assert state["match"]["status"] == "completed"
    assert state["state"]["status"] == "completed"
    with app.app_context():
        match = db.session.get(Match, match_id)
        assert match.winner_side == "B"
        assert "won by" in match.result_summary


def test_undo_after_innings_completion_restores_the_first_innings(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, _, players_b = _setup(app, sports, categories, division_id)
    for _ in range(6):
        _ball(app, match_id, actor_id)
    for _ in range(6):
        _ball(app, match_id, actor_id, new_bowler_id=players_b[1])

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_last_delivery(
            match_id,
            actor=actor,
            reason="Last ball was wrong",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )

    assert state["state"]["status"] == "live"
    assert state["score"]["a"]["overs"] == "1.5"
    with app.app_context():
        state_row = db.session.get(CricketMatchState, match_id)
        innings = db.session.scalars(
            select(CricketInnings)
            .where(CricketInnings.match_id == match_id)
            .order_by(CricketInnings.innings_number)
        ).all()
        assert len(innings) == 1
        assert state_row.current_innings_id == innings[0].id
        match = db.session.get(Match, match_id)
        assert match.status == "live"


def test_undo_after_match_completion_reopens_the_chase(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, players_b = _setup(app, sports, categories, division_id)
    for _ in range(6):
        _ball(app, match_id, actor_id)
    for _ in range(6):
        _ball(app, match_id, actor_id, new_bowler_id=players_b[1])

    with app.app_context():
        match = db.session.get(Match, match_id)
        setup_second_innings(
            match,
            opening_striker_id=players_b[0],
            opening_non_striker_id=players_b[1],
            opening_bowler_id=players_a[2],
        )
        db.session.commit()

    state = _ball(app, match_id, actor_id, runs=1)
    assert state["match"]["status"] == "completed"

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_last_delivery(
            match_id,
            actor=actor,
            reason="Winning run was wrong",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )

    assert state["match"]["status"] == "live"
    assert state["state"]["status"] == "live"
    with app.app_context():
        match = db.session.get(Match, match_id)
        assert match.status == "live"
        assert match.winner_side is None
        assert match.result_summary is None
        second = db.session.scalar(
            select(CricketInnings).where(
                CricketInnings.match_id == match_id,
                CricketInnings.innings_number == 2,
            )
        )
        assert second.status == "in_progress"
        assert second.ended_at is None


def test_api_state_and_delivery_flow(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, _, players_b = _setup(app, sports, categories, division_id)

    response = admin_client.get(f"/api/v1/cricket/matches/{match_id}/state")
    assert response.status_code == 200
    state = response.get_json()
    assert state["score"]["a"]["runs"] == 0
    etag = response.headers["ETag"]
    version = state["match"]["version"]

    response = admin_client.get(
        f"/api/v1/cricket/matches/{match_id}/state",
        headers={"If-None-Match": etag},
    )
    assert response.status_code == 304

    response = admin_client.post(
        f"/api/v1/cricket/matches/{match_id}/deliveries",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": version,
            "payload": {"runs_batter": 4},
        },
    )
    assert response.status_code == 200
    state = response.get_json()
    assert state["score"]["a"]["runs"] == 4

    response = admin_client.post(
        f"/api/v1/cricket/matches/{match_id}/undo",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": state["match"]["version"],
            "reason": "Boundary was wrong",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["score"]["a"]["runs"] == 0


def test_scorer_console_renders(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id)

    response = admin_client.get(f"/scorer/cricket/matches/{match_id}")
    assert response.status_code == 200
    assert b"cricket-scorer" in response.data
    assert b"Record a delivery" in response.data


def test_setup_form_starts_the_match(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, players_a, players_b = _create_match(app, sports, categories, division_id)

    response = admin_client.get(f"/scorer/cricket/matches/{match_id}/setup?lang=en")
    assert response.status_code == 200
    assert b"Cricket match setup" in response.data

    response = admin_client.post(
        f"/scorer/cricket/matches/{match_id}/setup?lang=en",
        data={
            "side_a_players": [str(player_id) for player_id in players_a[:5]],
            "side_b_players": [str(player_id) for player_id in players_b[:5]],
            "toss_winner_side": "A",
            "toss_decision": "bat",
            "opening_striker_id": str(players_a[0]),
            "opening_non_striker_id": str(players_a[1]),
            "opening_bowler_id": str(players_b[0]),
        },
    )
    assert response.status_code == 302

    with app.app_context():
        state = db.session.get(CricketMatchState, match_id)
        assert state.status == "live"
        lineup_count = db.session.scalar(
            select(func.count(CricketLineup.id)).where(CricketLineup.match_id == match_id)
        )
        assert lineup_count == 10


def test_second_innings_setup_form(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, players_b = _setup(app, sports, categories, division_id)
    for _ in range(6):
        _ball(app, match_id, actor_id)
    for _ in range(6):
        _ball(app, match_id, actor_id, new_bowler_id=players_b[1])

    response = admin_client.get(f"/scorer/cricket/matches/{match_id}/innings/setup?lang=en")
    assert response.status_code == 200
    assert b"Second innings setup" in response.data

    response = admin_client.post(
        f"/scorer/cricket/matches/{match_id}/innings/setup?lang=en",
        data={
            "opening_striker_id": str(players_b[0]),
            "opening_non_striker_id": str(players_b[1]),
            "opening_bowler_id": str(players_a[2]),
        },
    )
    assert response.status_code == 302

    with app.app_context():
        state = db.session.get(CricketMatchState, match_id)
        assert state.current_innings.innings_number == 2
        assert state.current_innings.status == "in_progress"


def test_shared_scorer_url_redirects_to_cricket_console(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id)

    response = admin_client.get(f"/scorer/matches/{match_id}")
    assert response.status_code == 302
    assert f"/scorer/cricket/matches/{match_id}" in response.headers["Location"]


def test_unassigned_user_cannot_score(
    app, client, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id)
    with app.app_context():
        make_user(username="viewer", roles=("team_manager",))
    login(client, "viewer", "secret123")

    response = client.post(
        f"/api/v1/cricket/matches/{match_id}/deliveries",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": 1,
            "payload": {"runs_batter": 1},
        },
    )
    assert response.status_code == 403
