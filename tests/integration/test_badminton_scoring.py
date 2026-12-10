from datetime import date, datetime
from uuid import uuid4

import pytest
from app.extensions import db
from app.models import (
    BadmintonGame,
    BadmintonMatchState,
    BadmintonRally,
    Match,
    MatchEvent,
    User,
)
from app.services.badminton_scoring import (
    BadmintonVersionConflict,
    record_rally,
    setup_match,
    start_next_game,
    state_payload,
    undo_last_event,
)
from app.services.fixtures import create_manual_match
from app.services.pairs import create_pair
from app.services.players import create_player
from app.services.scoring.rules import BadmintonRules, create_ruleset
from app.services.tournaments import add_entry, create_tournament
from sqlalchemy import func, select
from tests.factories import make_user
from tests.integration.test_auth import login


def _create_match(app, sports, categories, division_id, doubles=False):
    with app.app_context():
        organizer = make_user(username="organizer", roles=("admin",))
        ruleset = create_ruleset(
            sport_id=sports["badminton"],
            name="Quick badminton test",
            version=1,
            config=BadmintonRules(
                best_of=3,
                points_to_win=5,
                win_by=1,
                max_points=5,
                interval_at=3,
                change_ends_at=3,
            ).model_dump(),
        )
        category_name = "Men's Doubles" if doubles else "Men's Singles"
        tournament = create_tournament(
            name="Badminton Test",
            sport_id=sports["badminton"],
            category_id=categories[category_name],
            organizer_id=organizer.id,
            location_id=division_id,
            venue_id=None,
            ruleset_id=ruleset.id,
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 21),
            format="knockout",
            status="draft",
            max_entries=8,
        )
        players = []
        for index in range(4 if doubles else 2):
            player = create_player(
                full_name=f"Badminton Player {index + 1}",
                display_name=f"BP{index + 1}",
                primary_sport_id=sports["badminton"],
            )
            db.session.flush()
            players.append(player)

        if doubles:
            pair_a = create_pair(
                name="Pair A",
                player_a_id=players[0].id,
                player_b_id=players[1].id,
            )
            pair_b = create_pair(
                name="Pair B",
                player_a_id=players[2].id,
                player_b_id=players[3].id,
            )
            entry_a = add_entry(
                tournament,
                entry_type="pair",
                participant_id=pair_a.id,
                status="approved",
            )
            entry_b = add_entry(
                tournament,
                entry_type="pair",
                participant_id=pair_b.id,
                status="approved",
            )
            side_a_players = [players[0].id, players[1].id]
            side_b_players = [players[2].id, players[3].id]
        else:
            entry_a = add_entry(
                tournament,
                entry_type="player",
                participant_id=players[0].id,
                status="approved",
            )
            entry_b = add_entry(
                tournament,
                entry_type="player",
                participant_id=players[1].id,
                status="approved",
            )
            side_a_players = [players[0].id]
            side_b_players = [players[1].id]

        db.session.flush()
        match = create_manual_match(
            tournament,
            side_a_entry_id=entry_a.id,
            side_b_entry_id=entry_b.id,
            scheduled_at=datetime(2026, 12, 20, 10, 0),
            created_by_id=organizer.id,
            round_name="Final",
            stage="knockout",
        )
        db.session.commit()
        return match.id, organizer.id, side_a_players, side_b_players


def _setup(app, sports, categories, division_id, doubles=False):
    match_id, actor_id, players_a, players_b = _create_match(
        app, sports, categories, division_id, doubles=doubles
    )
    with app.app_context():
        match = db.session.get(Match, match_id)
        setup_match(
            match,
            first_server_side="A",
            first_server_player_id=players_a[0],
            first_receiver_player_id=players_b[0],
        )
        db.session.commit()
    return match_id, actor_id, players_a, players_b


def _rally(app, match_id, actor_id, scoring_side, client_uuid=None, expected_version=None):
    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        return record_rally(
            match_id,
            actor=actor,
            scoring_side=scoring_side,
            client_uuid=client_uuid or str(uuid4()),
            expected_version=expected_version if expected_version is not None else match.version,
        )


def _current(app, match_id):
    with app.app_context():
        match = db.session.get(Match, match_id)
        return state_payload(match)


def test_setup_creates_the_first_game(app, sports, categories, default_rulesets, division_id):
    match_id, _, players_a, players_b = _setup(app, sports, categories, division_id, doubles=True)
    state = _current(app, match_id)

    assert state["state"]["status"] == "live"
    assert state["state"]["current_game"] == 1
    assert state["state"]["serving_side"] == "A"
    assert state["state"]["server_player_id"] == players_a[0]
    assert state["state"]["receiver_player_id"] == players_b[0]
    assert state["games"] == [
        {
            "game_number": 1,
            "points_a": 0,
            "points_b": 0,
            "winner_side": None,
            "status": "in_progress",
        }
    ]


def test_rally_updates_points_and_doubles_serve(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, players_a, players_b = _setup(
        app, sports, categories, division_id, doubles=True
    )
    state = _rally(app, match_id, actor_id, "A")

    assert state["state"]["points_a"] == 1
    assert state["state"]["serving_side"] == "A"
    assert state["state"]["server_player_id"] == players_a[0]
    assert state["state"]["receiver_player_id"] == players_b[1]
    assert state["recent"][0]["points_a"] == 1
    assert state["recent"][0]["server"] == "BP1"
    assert state["recent"][0]["receiver"] == "BP3"


def test_game_break_then_next_game_and_match_completion(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    for _ in range(5):
        state = _rally(app, match_id, actor_id, "A")

    assert state["state"]["games_a"] == 1
    assert state["state"]["game_break"] is True
    assert state["state"]["status"] == "game_break"

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = start_next_game(
            match_id,
            actor=actor,
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )
    assert state["state"]["status"] == "live"
    assert state["state"]["current_game"] == 2
    assert state["state"]["points_a"] == 0

    for _ in range(5):
        state = _rally(app, match_id, actor_id, "A")
    assert state["state"]["status"] == "completed"
    assert state["state"]["games_a"] == 2
    assert state["state"]["match_winner"] == "A"
    with app.app_context():
        match = db.session.get(Match, match_id)
        assert match.status == "completed"
        assert match.winner_side == "A"
        assert "won" in match.result_summary


def test_rally_is_idempotent(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    client_uuid = str(uuid4())
    _rally(app, match_id, actor_id, "A", client_uuid=client_uuid)
    state = _rally(app, match_id, actor_id, "A", client_uuid=client_uuid)

    assert state["state"]["points_a"] == 1
    with app.app_context():
        event_count = db.session.scalar(
            select(func.count(MatchEvent.id)).where(MatchEvent.match_id == match_id)
        )
        rally_count = db.session.scalar(
            select(func.count(BadmintonRally.id)).where(BadmintonRally.match_id == match_id)
        )
        assert event_count == 1
        assert rally_count == 1


def test_stale_version_is_rejected(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    _rally(app, match_id, actor_id, "A")

    with pytest.raises(BadmintonVersionConflict):
        _rally(app, match_id, actor_id, "A", expected_version=1)


def test_undo_last_rally(app, sports, categories, default_rulesets, division_id):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    _rally(app, match_id, actor_id, "A")

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_last_event(
            match_id,
            actor=actor,
            reason="Wrong side",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )
        rally = db.session.scalar(select(BadmintonRally).where(BadmintonRally.match_id == match_id))
        assert rally.is_void is True
        target = db.session.get(MatchEvent, rally.event_id)
        assert target.voided_at is not None

    assert state["state"]["points_a"] == 0


def test_undo_game_winning_rally_restores_the_game(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    for _ in range(5):
        _rally(app, match_id, actor_id, "A")

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_last_event(
            match_id,
            actor=actor,
            reason="Wrong point",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )
        game = db.session.scalar(
            select(BadmintonGame).where(
                BadmintonGame.match_id == match_id,
                BadmintonGame.game_number == 1,
            )
        )
        assert game.status == "in_progress"
        assert game.points_a == 4
        assert game.winner_side is None

    assert state["state"]["game_break"] is False
    assert state["state"]["games_a"] == 0
    assert state["state"]["points_a"] == 4


def test_undo_game_start_returns_to_the_break(
    app, sports, categories, default_rulesets, division_id
):
    match_id, actor_id, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    for _ in range(5):
        _rally(app, match_id, actor_id, "A")

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        start_next_game(
            match_id,
            actor=actor,
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )

    with app.app_context():
        match = db.session.get(Match, match_id)
        actor = db.session.get(User, actor_id)
        state = undo_last_event(
            match_id,
            actor=actor,
            reason="Started too early",
            client_uuid=str(uuid4()),
            expected_version=match.version,
        )
        game_two = db.session.scalar(
            select(BadmintonGame).where(
                BadmintonGame.match_id == match_id,
                BadmintonGame.game_number == 2,
            )
        )
        assert game_two is None

    assert state["state"]["game_break"] is True
    assert state["state"]["status"] == "game_break"
    assert state["state"]["current_game"] == 2


def test_api_state_and_rally_flow(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id, doubles=False)

    response = admin_client.get(f"/api/v1/badminton/matches/{match_id}/state")
    assert response.status_code == 200
    state = response.get_json()
    etag = response.headers["ETag"]
    version = state["match"]["version"]

    response = admin_client.get(
        f"/api/v1/badminton/matches/{match_id}/state",
        headers={"If-None-Match": etag},
    )
    assert response.status_code == 304

    response = admin_client.post(
        f"/api/v1/badminton/matches/{match_id}/rallies",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": version,
            "scoring_side": "A",
        },
    )
    assert response.status_code == 200
    state = response.get_json()
    assert state["state"]["points_a"] == 1

    response = admin_client.post(
        f"/api/v1/badminton/matches/{match_id}/undo",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": state["match"]["version"],
            "reason": "Wrong side",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["state"]["points_a"] == 0


def test_setup_form_starts_the_match(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, players_a, players_b = _create_match(
        app, sports, categories, division_id, doubles=False
    )

    response = admin_client.get(f"/scorer/badminton/matches/{match_id}/setup?lang=en")
    assert response.status_code == 200
    assert b"Badminton match setup" in response.data

    response = admin_client.post(
        f"/scorer/badminton/matches/{match_id}/setup?lang=en",
        data={
            "first_server_side": "A",
            "first_server_player_id": str(players_a[0]),
            "first_receiver_player_id": str(players_b[0]),
        },
    )
    assert response.status_code == 302

    with app.app_context():
        state = db.session.get(BadmintonMatchState, match_id)
        assert state.status == "live"
        game_count = db.session.scalar(
            select(func.count(BadmintonGame.id)).where(BadmintonGame.match_id == match_id)
        )
        assert game_count == 1


def test_console_renders(admin_client, app, sports, categories, default_rulesets, division_id):
    match_id, _, _, _ = _setup(app, sports, categories, division_id, doubles=True)

    response = admin_client.get(f"/scorer/badminton/matches/{match_id}")
    assert response.status_code == 200
    assert b"badminton-scorer" in response.data
    assert b"Record a rally" in response.data


def test_shared_scorer_url_redirects_to_badminton_console(
    admin_client, app, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id, doubles=False)

    response = admin_client.get(f"/scorer/matches/{match_id}")
    assert response.status_code == 302
    assert f"/scorer/badminton/matches/{match_id}" in response.headers["Location"]


def test_unassigned_user_cannot_score(
    app, client, sports, categories, default_rulesets, division_id
):
    match_id, _, _, _ = _setup(app, sports, categories, division_id, doubles=False)
    with app.app_context():
        make_user(username="viewer", roles=("team_manager",))
    login(client, "viewer", "secret123")

    response = client.post(
        f"/api/v1/badminton/matches/{match_id}/rallies",
        json={
            "client_uuid": str(uuid4()),
            "expected_version": 1,
            "scoring_side": "A",
        },
    )
    assert response.status_code == 403
