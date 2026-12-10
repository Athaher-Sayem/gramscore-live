from __future__ import annotations

from datetime import datetime

CLOCK_EVENT_TYPES = {
    "match_start",
    "clock_pause",
    "clock_resume",
    "period_end",
    "period_start",
    "extra_time_start",
    "stoppage_time",
    "full_time",
}

SCORING_EVENT_TYPES = {
    "goal",
    "own_goal",
    "penalty_goal",
    "missed_penalty",
    "shootout_goal",
    "shootout_miss",
}

DISCIPLINE_EVENT_TYPES = {
    "yellow_card",
    "red_card",
    "substitution",
    "injury",
}

FOOTBALL_EVENT_TYPES = CLOCK_EVENT_TYPES | SCORING_EVENT_TYPES | DISCIPLINE_EVENT_TYPES

SIDE_EVENT_TYPES = SCORING_EVENT_TYPES | DISCIPLINE_EVENT_TYPES

PLAYER_EVENT_TYPES = {
    "goal",
    "own_goal",
    "penalty_goal",
    "missed_penalty",
    "yellow_card",
    "red_card",
    "substitution",
    "injury",
    "shootout_goal",
    "shootout_miss",
}


def new_state(period_length_seconds: int = 45 * 60) -> dict:
    return {
        "period": 1,
        "period_length_seconds": period_length_seconds,
        "period_base_seconds": 0,
        "accumulated_seconds": 0,
        "clock_started_at": None,
        "is_clock_running": False,
        "stoppage_seconds": 0,
        "score_a": 0,
        "score_b": 0,
        "shootout_a": 0,
        "shootout_b": 0,
        "status": "scheduled",
    }


def elapsed_seconds(state: dict, now: datetime) -> int:
    total = int(state["accumulated_seconds"])
    started = state.get("clock_started_at")
    if state.get("is_clock_running") and started is not None:
        total += max(0, int((now - started).total_seconds()))
    return total


def period_elapsed_seconds(state: dict, now: datetime) -> int:
    return max(0, elapsed_seconds(state, now) - int(state["period_base_seconds"]))


def match_minute(state: dict, now: datetime) -> int:
    return max(1, elapsed_seconds(state, now) // 60 + 1)


def clock_payload(state: dict, now: datetime) -> dict:
    total = elapsed_seconds(state, now)
    period_elapsed = max(0, total - int(state["period_base_seconds"]))
    return {
        "period": state["period"],
        "elapsed_seconds": total,
        "period_elapsed_seconds": period_elapsed,
        "is_running": state["is_clock_running"],
        "stoppage_seconds": state["stoppage_seconds"],
        "minute": max(1, total // 60 + 1),
        "clock": _format_clock(period_elapsed),
    }


def _format_clock(seconds: int) -> str:
    minutes, remainder = divmod(max(0, seconds), 60)
    return f"{minutes:02d}:{remainder:02d}"


def _require_side(payload: dict) -> str:
    side = payload.get("side")
    if side not in {"A", "B"}:
        raise ValueError("Choose side A or side B.")
    return side


def _pause_clock(state: dict, now: datetime) -> None:
    if not state["is_clock_running"] or state["clock_started_at"] is None:
        raise ValueError("The clock is not running.")
    state["accumulated_seconds"] = elapsed_seconds(state, now)
    state["clock_started_at"] = None
    state["is_clock_running"] = False


def apply_event(state: dict, event_type: str, payload: dict, now: datetime) -> dict:
    if event_type not in FOOTBALL_EVENT_TYPES:
        raise ValueError("Unknown football event type.")

    updated = dict(state)
    payload = payload or {}

    if event_type == "match_start":
        if updated["status"] not in {"scheduled", "ready"}:
            raise ValueError("The match has already started.")
        updated.update(
            period=1,
            period_base_seconds=0,
            accumulated_seconds=0,
            clock_started_at=now,
            is_clock_running=True,
            status="live",
        )

    elif event_type == "clock_pause":
        _pause_clock(updated, now)
        updated["status"] = "paused"

    elif event_type == "clock_resume":
        if updated["is_clock_running"]:
            raise ValueError("The clock is already running.")
        updated["clock_started_at"] = now
        updated["is_clock_running"] = True
        updated["status"] = "live"

    elif event_type == "period_end":
        if updated["is_clock_running"]:
            _pause_clock(updated, now)
        updated["status"] = "interval"

    elif event_type == "period_start":
        period = payload.get("period")
        if not isinstance(period, int) or period < 1 or period > 5:
            raise ValueError("Choose a valid period.")
        updated.update(
            period=period,
            period_base_seconds=elapsed_seconds(updated, now),
            clock_started_at=now,
            is_clock_running=True,
            status="live",
        )

    elif event_type == "extra_time_start":
        if updated["is_clock_running"]:
            _pause_clock(updated, now)
        updated.update(
            period=max(3, int(updated["period"]) + 1),
            period_base_seconds=updated["accumulated_seconds"],
            clock_started_at=now,
            is_clock_running=True,
            status="live",
        )

    elif event_type == "stoppage_time":
        seconds = payload.get("seconds")
        if not isinstance(seconds, int) or seconds < 0 or seconds > 1800:
            raise ValueError("Stoppage time must be between 0 and 30 minutes.")
        updated["stoppage_seconds"] = seconds

    elif event_type == "full_time":
        if updated["is_clock_running"]:
            _pause_clock(updated, now)
        updated["status"] = "completed"

    elif event_type == "goal" or event_type == "penalty_goal":
        side = _require_side(payload)
        updated["score_a" if side == "A" else "score_b"] += 1

    elif event_type == "own_goal":
        side = _require_side(payload)
        target = "B" if side == "A" else "A"
        updated["score_a" if target == "A" else "score_b"] += 1

    elif event_type == "missed_penalty":
        _require_side(payload)

    elif event_type == "shootout_goal":
        side = _require_side(payload)
        updated["shootout_a" if side == "A" else "shootout_b"] += 1

    elif event_type == "shootout_miss" or event_type in {
        "yellow_card",
        "red_card",
        "substitution",
        "injury",
    }:
        _require_side(payload)

    return updated


def winner_side(state: dict) -> str | None:
    if state["score_a"] > state["score_b"]:
        return "A"
    if state["score_b"] > state["score_a"]:
        return "B"
    if state["shootout_a"] > state["shootout_b"]:
        return "A"
    if state["shootout_b"] > state["shootout_a"]:
        return "B"
    return None
