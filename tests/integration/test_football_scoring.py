from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest
from app.extensions import db
from app.models import FootballEvent, Match, MatchEvent, User
from app.services.fixtures import create_manual_match
from app.services.football_scoring import (
    VersionConflict,
    career_player_stats,
    record_event,
    save_lineups,
    undo_event,
)
from app.services.players import create_player
from app.services.scoring.rules import FootballRules, create_ruleset
from app.services.teams import add_member, create_team
from app.services.tournaments import add_entry, create_tournament
from sqlalchemy import func, select
from tests.factories import make_user
from tests.integration.test_auth import login


def _setup(app, sports, categories, division_id):
    with app.app_context():
        organizer = make_user(username="organizer", roles=("admin",))
        ruleset = create_ruleset(
            sport_id=sports["football"],
            name="5-a-side test",
            version=1,
            config=FootballRules(
                players_per_side=5,
                max_substitutes=3,
                period_minutes=20,
            ).model_dump(),
        )
        tournament = create_tournament(
            name="Football Test",
            sport_id=sports["football"],
            category_id=categories["5-a-side"],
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
                sport_id=sports["football"],
                home_location_id=division_id,
            )
            db.session.flush()
            player_ids = []
            for index in range(8):
                player = create_player(
                    full_name=f"{team_name} Player {index + 1}",
                    display_name=f"{team_name} P{index + 1}",
                    primary_sport_id=sports["football"],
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
        db.session.flush()
        for side, entry in (("A", entries[0]), ("B", entries[1])):
            ids = team_players[entry.team_id]
            save_lineups(
                match,
                side=side,
                starters=ids[:5],
                substitutes=ids[5:8],
                captain_id=ids[0],
                goalkeeper_id=ids[1],
            )
        db.session.commit()
        return (
            match.id,
            organizer.id,
            team_players[entries[0].team_id],
            team_players[entries[1].team_id],
        )


def _event(
    app,
    match_id,
    actor_id,
    event_type,
    payload=None,
    client_uuid=None,
    expected_version=None,
):
    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        return record_event(
            match_id,
            actor=actor,
            event_type=event_type,
            payload=payload or {},
            client_uuid=client_uuid or str(uuid4()),
            expected_version=expected_version if expected_version is not None else match.version,
        )


def test_record_goal_updates_score_and_player_stats(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")

    state = _event(
        app,
        match_id,
        actor_id,
        "goal",
        {
            "side": "A",
            "player_id": players_a[0],
            "related_player_id": players_a[1],
        },
    )

    assert state["score"]["a"] == 1
    assert state["status"] == "live"
    scorer = next(row for row in state["stats"] if row["player_id"] == players_a[0])
    assister = next(row for row in state["stats"] if row["player_id"] == players_a[1])
    assert scorer["goals"] == 1
    assert assister["assists"] == 1
    with app.app_context():
        match = db.session.get(Match, match_id)
        assert match.score_summary == {"a": 1, "b": 0}
        career = career_player_stats(players_a[0])
        assert career["goals"] == 1
        assert career["appearances"] == 1


def test_event_is_idempotent(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")
    client_uuid = str(uuid4())
    _event(
        app,
        match_id,
        actor_id,
        "goal",
        {"side": "A", "player_id": players_a[0]},
        client_uuid=client_uuid,
    )
    state = _event(
        app,
        match_id,
        actor_id,
        "goal",
        {"side": "A", "player_id": players_a[0]},
        client_uuid=client_uuid,
    )

    assert state["score"]["a"] == 1
    with app.app_context():
        count = db.session.scalar(
            select(func.count(MatchEvent.id)).where(MatchEvent.match_id == match_id)
        )
        assert count == 2


def test_version_conflict_is_rejected(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")

    with pytest.raises(VersionConflict):
        _event(
            app,
            match_id,
            actor_id,
            "goal",
            {"side": "A", "player_id": players_a[0]},
            expected_version=1,
        )


def test_undo_goal_voids_the_event_and_score(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")
    state = _event(
        app,
        match_id,
        actor_id,
        "goal",
        {"side": "A", "player_id": players_a[0]},
    )
    goal_event = next(event for event in state["events"] if event["event_type"] == "goal")

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_event(
            match_id,
            actor=actor,
            target_event_id=goal_event["id"],
            reason="Wrong player",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )

    assert state["score"]["a"] == 0
    with app.app_context():
        target = db.session.get(MatchEvent, goal_event["id"])
        assert target.voided_at is not None
        football_event = db.session.scalar(
            select(FootballEvent).where(FootballEvent.event_id == target.id)
        )
        assert football_event.is_void is True
        career = career_player_stats(players_a[0])
        assert career["goals"] == 0


def test_clock_events_cannot_be_undone(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id)
    state = _event(app, match_id, actor_id, "match_start")
    start_event = next(event for event in state["events"] if event["event_type"] == "match_start")

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        with pytest.raises(ValueError):
            undo_event(
                match_id,
                actor=actor,
                target_event_id=start_event["id"],
                reason="Mistake",
                client_uuid=str(uuid4()),
                expected_version=match.version,
            )


def test_own_goal_credits_the_opponent(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")
    state = _event(
        app,
        match_id,
        actor_id,
        "own_goal",
        {"side": "A", "player_id": players_a[0]},
    )

    assert state["score"]["a"] == 0
    assert state["score"]["b"] == 1


def test_substitution_records_both_players(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, players_a, _ = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")
    state = _event(
        app,
        match_id,
        actor_id,
        "substitution",
        {
            "side": "A",
            "player_id": players_a[0],
            "related_player_id": players_a[5],
        },
    )
    event = next(item for item in state["events"] if item["event_type"] == "substitution")

    assert event["payload"]["player_id"] == players_a[0]
    assert event["payload"]["related_player_id"] == players_a[5]
    assert event["payload"]["player_name"]
    assert event["payload"]["related_player_name"]


def test_api_state_and_event_flow(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, players_a, _ = _setup(app, sports, categories, division_id)

    response = admin_client.get(f"/api/v1/matches/{match_id}/state")
    assert response.status_code == 200
    state = response.get_json()
    assert state["score"]["a"] == 0
    version = state["match"]["version"]

    response = admin_client.post(
        f"/api/v1/football/matches/{match_id}/events",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": version,
            "event_type": "match_start",
            "payload": {},
        },
    )
    assert response.status_code == 200
    version = response.get_json()["match"]["version"]

    response = admin_client.post(
        f"/api/v1/football/matches/{match_id}/events",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": version,
            "event_type": "goal",
            "payload": {"side": "A", "player_id": players_a[0]},
        },
    )
    assert response.status_code == 200
    assert response.get_json()["score"]["a"] == 1

    response = admin_client.get(f"/api/v1/matches/{match_id}/state")
    etag = response.headers["ETag"]
    cached = admin_client.get(f"/api/v1/matches/{match_id}/state", headers={"If-None-Match": etag})
    assert cached.status_code == 304


def test_unassigned_user_cannot_score(
    client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, players_a, _ = _setup(app, sports, categories, division_id)
    with app.app_context():
        make_user(username="random", roles=())
    login(client, username="random")

    response = client.post(
        f"/api/v1/football/matches/{match_id}/events",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": 1,
            "event_type": "goal",
            "payload": {"side": "A", "player_id": players_a[0]},
        },
    )

    assert response.status_code == 403


def test_public_state_and_scorer_pages(
    admin_client, client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id)

    public_state = client.get(f"/api/v1/matches/{match_id}/state")
    assert public_state.status_code == 200
    assert public_state.get_json()["match"]["id"] == match_id

    console = admin_client.get(f"/scorer/matches/{match_id}?lang=en")
    assert console.status_code == 200
    assert "Record an event" in console.get_data(as_text=True)

    lineups = admin_client.get(f"/scorer/matches/{match_id}/lineups?lang=en")
    assert lineups.status_code == 200
    assert "Confirm lineups" in lineups.get_data(as_text=True)


def test_events_kept_by_an_offline_phone_get_the_right_minute(app, sports, categories, division_id):
    match_id, actor_id, players_a, _players_b = _setup(app, sports, categories, division_id)
    _event(app, match_id, actor_id, "match_start")
    with app.app_context():
        match = db.session.get(Match, match_id)
        match.football_state.clock_started_at -= timedelta(minutes=10)
        db.session.commit()
        actor = db.session.get(User, actor_id)

        def goal(seconds_ago):
            state = record_event(
                match_id,
                actor=actor,
                event_type="goal",
                payload={"side": "A", "player_id": players_a[2]},
                client_uuid=str(uuid4()),
                expected_version=match.version,
                seconds_ago=seconds_ago,
            )
            return state["events"][-1]["payload"]["minute"]

        assert goal(0) == 11
        assert goal(6 * 60) == 5
        # Longer ago than the match itself: counted at the start, not before it.
        assert goal(10**9) == 1
