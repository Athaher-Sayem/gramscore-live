import pytest
from app.services.scoring.badminton import (
    MatchSetup,
    apply_rally,
    new_state,
    replay,
    score_summary,
    start_next_game,
)


def setup(**overrides) -> MatchSetup:
    values = {
        "side_a_players": (101, 102),
        "side_b_players": (201, 202),
        "first_server_side": "A",
        "first_server_player_id": 101,
        "first_receiver_player_id": 201,
        "best_of": 3,
        "points_to_win": 21,
        "win_by": 2,
        "max_points": 30,
        "interval_at": 11,
        "change_ends_at": 11,
    }
    values.update(overrides)
    return MatchSetup(**values)


def quick_setup(**overrides) -> MatchSetup:
    values = {
        "points_to_win": 1,
        "win_by": 1,
        "max_points": 1,
        "interval_at": 1,
        "change_ends_at": 1,
    }
    values.update(overrides)
    return setup(**values)


def test_new_state_assigns_courts_and_first_server():
    state = new_state(setup())
    assert state["courts"]["A"] == {"right": 101, "left": 102}
    assert state["courts"]["B"] == {"right": 201, "left": 202}
    assert state["serving_side"] == "A"
    assert state["server_player_id"] == 101
    assert state["receiver_player_id"] == 201
    assert state["points_a"] == 0
    assert state["points_b"] == 0


def test_serving_side_win_keeps_the_server_and_changes_the_receiver():
    state = new_state(setup())
    state = apply_rally(state, "A")
    assert state["points_a"] == 1
    assert state["server_player_id"] == 101
    assert state["receiver_player_id"] == 202

    state = apply_rally(state, "A")
    assert state["points_a"] == 2
    assert state["server_player_id"] == 101
    assert state["receiver_player_id"] == 201


def test_receiving_side_win_passes_the_serve_to_the_partner():
    state = new_state(setup())
    state = apply_rally(state, "B")
    assert state["points_b"] == 1
    assert state["serving_side"] == "B"
    assert state["server_player_id"] == 202
    assert state["receiver_player_id"] == 102

    state = apply_rally(state, "B")
    assert state["points_b"] == 2
    assert state["server_player_id"] == 202
    assert state["receiver_player_id"] == 101


def test_singles_rotation():
    state = new_state(
        setup(
            side_a_players=(101,),
            side_b_players=(201,),
            first_server_player_id=101,
            first_receiver_player_id=201,
        )
    )
    state = apply_rally(state, "A")
    assert state["server_player_id"] == 101
    assert state["receiver_player_id"] == 201

    state = apply_rally(state, "B")
    assert state["serving_side"] == "B"
    assert state["server_player_id"] == 201
    assert state["receiver_player_id"] == 101


def test_game_is_won_with_a_two_point_lead():
    state = new_state(setup())
    state["points_a"] = 20
    state["points_b"] = 19
    state = apply_rally(state, "A")
    assert state["game_winner"] == "A"
    assert state["games_a"] == 1
    assert state["game_break"] is True
    assert state["current_game"] == 2
    assert state["points_a"] == 0
    assert state["points_b"] == 0


def test_twenty_all_needs_a_two_point_lead():
    state = new_state(setup())
    state["points_a"] = 20
    state["points_b"] = 20
    state = apply_rally(state, "A")
    assert state["game_winner"] is None
    assert state["points_a"] == 21

    state = apply_rally(state, "A")
    assert state["game_winner"] == "A"
    assert state["last_game_points"] == (22, 20)


def test_twenty_nine_all_is_won_by_the_next_point():
    state = new_state(setup())
    state["points_a"] = 29
    state["points_b"] = 29
    state = apply_rally(state, "A")
    assert state["game_winner"] == "A"
    assert state["last_game_points"] == (30, 29)


def test_game_break_blocks_rallies_until_the_next_game_starts():
    state = new_state(setup())
    state["points_a"] = 20
    state["points_b"] = 19
    state = apply_rally(state, "A")
    assert state["game_break"] is True

    with pytest.raises(ValueError, match="Start the next game"):
        apply_rally(state, "A")

    state = start_next_game(state)
    assert state["game_break"] is False
    assert state["current_game"] == 2
    state = apply_rally(state, "B")
    assert state["points_b"] == 1


def test_best_of_three_match_completion():
    state = new_state(quick_setup())
    state = apply_rally(state, "A")
    state = start_next_game(state)
    state = apply_rally(state, "A")
    assert state["completed"] is True
    assert state["match_winner"] == "A"
    assert state["games_a"] == 2
    assert state["status"] == "completed"


def test_interval_and_change_ends_flags():
    state = new_state(setup())
    state["current_game"] = 3
    state["points_a"] = 10
    state = apply_rally(state, "A")
    assert state["interval_state"] is True
    assert state["change_ends_state"] is True


def test_replay_includes_game_start_events():
    state = replay(
        quick_setup(),
        [
            {"scoring_side": "A"},
            {"type": "game_start"},
            {"scoring_side": "A"},
        ],
    )
    assert state["games_a"] == 2
    assert state["completed"] is True
    assert state["match_winner"] == "A"


def test_score_summary_uses_games_and_points():
    state = new_state(setup())
    state["points_a"] = 4
    state["points_b"] = 2
    assert score_summary(state) == {
        "a": {"games": 0, "points": 4},
        "b": {"games": 0, "points": 2},
    }


def test_setup_validation_rejects_a_server_from_the_wrong_side():
    with pytest.raises(ValueError, match="first server"):
        new_state(setup(first_server_player_id=201))
