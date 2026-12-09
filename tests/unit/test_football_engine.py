from datetime import UTC, datetime, timedelta

import pytest
from app.services.scoring.football import (
    apply_event,
    clock_payload,
    elapsed_seconds,
    new_state,
    period_elapsed_seconds,
    winner_side,
)

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_match_start_starts_the_clock():
    state = apply_event(new_state(), "match_start", {}, NOW)

    assert state["status"] == "live"
    assert state["is_clock_running"] is True
    assert state["period"] == 1
    assert elapsed_seconds(state, NOW + timedelta(seconds=30)) == 30


def test_pause_and_resume_preserve_match_time():
    state = apply_event(new_state(), "match_start", {}, NOW)
    state = apply_event(state, "clock_pause", {}, NOW + timedelta(minutes=1))
    assert state["status"] == "paused"
    assert state["accumulated_seconds"] == 60

    state = apply_event(state, "clock_resume", {}, NOW + timedelta(minutes=2))
    assert state["status"] == "live"
    assert elapsed_seconds(state, NOW + timedelta(minutes=3)) == 120


def test_goal_own_goal_and_penalty():
    state = apply_event(new_state(), "match_start", {}, NOW)
    state = apply_event(state, "goal", {"side": "A"}, NOW)
    state = apply_event(state, "own_goal", {"side": "A"}, NOW)
    state = apply_event(state, "penalty_goal", {"side": "B"}, NOW)
    state = apply_event(state, "missed_penalty", {"side": "A"}, NOW)

    assert state["score_a"] == 1
    assert state["score_b"] == 2


def test_cards_and_substitution_do_not_change_the_score():
    state = apply_event(new_state(), "match_start", {}, NOW)
    state = apply_event(state, "yellow_card", {"side": "A"}, NOW)
    state = apply_event(state, "red_card", {"side": "B"}, NOW)
    state = apply_event(state, "substitution", {"side": "A"}, NOW)
    state = apply_event(state, "injury", {"side": "B"}, NOW)

    assert state["score_a"] == 0
    assert state["score_b"] == 0


def test_period_end_and_second_half_start():
    state = apply_event(new_state(), "match_start", {}, NOW)
    state = apply_event(state, "period_end", {}, NOW + timedelta(minutes=45))
    assert state["status"] == "interval"
    assert state["accumulated_seconds"] == 2700

    state = apply_event(state, "period_start", {"period": 2}, NOW + timedelta(minutes=50))
    assert state["period"] == 2
    assert state["period_base_seconds"] == 2700
    assert state["is_clock_running"] is True
    assert period_elapsed_seconds(state, NOW + timedelta(minutes=51)) == 60


def test_full_time_and_winner():
    state = apply_event(new_state(), "match_start", {}, NOW)
    state = apply_event(state, "goal", {"side": "A"}, NOW)
    state = apply_event(state, "goal", {"side": "A"}, NOW)
    state = apply_event(state, "goal", {"side": "B"}, NOW)
    state = apply_event(state, "full_time", {}, NOW + timedelta(minutes=90))

    assert state["status"] == "completed"
    assert state["is_clock_running"] is False
    assert winner_side(state) == "A"


def test_shootout_breaks_a_tie():
    state = new_state()
    state["score_a"] = 1
    state["score_b"] = 1
    state["shootout_a"] = 4
    state["shootout_b"] = 3

    assert winner_side(state) == "A"


def test_stoppage_time_is_stored():
    state = apply_event(new_state(), "match_start", {}, NOW)
    state = apply_event(state, "stoppage_time", {"seconds": 180}, NOW)

    assert state["stoppage_seconds"] == 180
    assert clock_payload(state, NOW)["stoppage_seconds"] == 180


def test_unknown_event_is_rejected():
    with pytest.raises(ValueError):
        apply_event(new_state(), "teleport", {}, NOW)
