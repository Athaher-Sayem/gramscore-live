from __future__ import annotations

from dataclasses import dataclass

EXTRAS_TYPES = {None, "wide", "no_ball", "bye", "leg_bye", "penalty"}

WICKET_TYPES = {
    "bowled",
    "caught",
    "lbw",
    "run_out",
    "stumped",
    "hit_wicket",
    "retired_hurt",
    "retired_out",
    "other",
}

BOWLER_CREDIT_TYPES = {"bowled", "caught", "lbw", "stumped", "hit_wicket"}


@dataclass(frozen=True)
class InningsSetup:
    batting_side: str
    bowling_side: str
    opening_striker_id: int | None
    opening_non_striker_id: int | None
    opening_bowler_id: int | None
    max_overs: int = 20
    max_wickets: int = 10
    balls_per_over: int = 6
    target: int | None = None


def new_state(setup: InningsSetup) -> dict:
    return {
        "batting_side": setup.batting_side,
        "bowling_side": setup.bowling_side,
        "runs": 0,
        "wickets": 0,
        "legal_balls": 0,
        "wides": 0,
        "no_balls": 0,
        "byes": 0,
        "leg_byes": 0,
        "penalty_runs": 0,
        "striker_id": setup.opening_striker_id,
        "non_striker_id": setup.opening_non_striker_id,
        "bowler_id": setup.opening_bowler_id,
        "last_bowler_id": None,
        "max_overs": setup.max_overs,
        "max_wickets": setup.max_wickets,
        "balls_per_over": setup.balls_per_over,
        "target": setup.target,
        "status": "in_progress" if setup.opening_striker_id else "pending_setup",
        "completed": False,
        "over_number": 1,
        "ball_in_over": 1,
    }


def next_ball(state: dict) -> tuple[int, int]:
    balls = int(state["legal_balls"])
    balls_per_over = int(state["balls_per_over"])
    return balls // balls_per_over + 1, balls % balls_per_over + 1


def _swap_strike(state: dict) -> None:
    state["striker_id"], state["non_striker_id"] = (
        state["non_striker_id"],
        state["striker_id"],
    )


def apply_delivery(state: dict, delivery: dict) -> dict:
    if state["status"] != "in_progress":
        raise ValueError("The innings is not in progress.")
    if not state["striker_id"] or not state["non_striker_id"]:
        raise ValueError("Select the batting pair first.")
    if not state["bowler_id"] and not delivery.get("bowler_id"):
        raise ValueError("Select the bowler first.")

    if state["bowler_id"] is None:
        bowler_id = delivery.get("bowler_id")
        if bowler_id == state["last_bowler_id"]:
            raise ValueError("A bowler cannot bowl consecutive overs.")
        state["bowler_id"] = bowler_id
    elif delivery.get("bowler_id") not in (None, state["bowler_id"]):
        raise ValueError("The delivery does not match the current bowler.")

    if delivery.get("batter_id") not in (None, state["striker_id"]):
        raise ValueError("The delivery does not match the striker.")
    if delivery.get("non_striker_id") not in (None, state["non_striker_id"]):
        raise ValueError("The delivery does not match the non-striker.")

    runs_batter = int(delivery.get("runs_batter") or 0)
    extras_type = delivery.get("extras_type")
    extras_runs = int(delivery.get("extras_runs") or 0)
    if extras_type not in EXTRAS_TYPES:
        raise ValueError("Choose a valid extra type.")
    if not 0 <= runs_batter <= 6:
        raise ValueError("Batter runs must be between 0 and 6.")
    if extras_runs < 0 or extras_runs > 12:
        raise ValueError("Extra runs must be between 0 and 12.")

    is_legal = True
    total = 0

    if extras_type == "wide":
        if runs_batter != 0:
            raise ValueError("A wide cannot have batter runs.")
        if extras_runs < 1:
            raise ValueError("A wide must include at least one penalty run.")
        is_legal = False
        total = extras_runs
        state["wides"] += 1
        if (extras_runs - 1) % 2 == 1:
            _swap_strike(state)
    elif extras_type == "no_ball":
        if extras_runs < 1:
            raise ValueError("A no-ball must include at least one penalty run.")
        is_legal = False
        total = runs_batter + extras_runs
        state["no_balls"] += 1
        if (runs_batter + extras_runs - 1) % 2 == 1:
            _swap_strike(state)
    elif extras_type == "bye":
        if extras_runs < 1:
            raise ValueError("A bye must include at least one run.")
        total = extras_runs
        state["byes"] += extras_runs
        if total % 2 == 1:
            _swap_strike(state)
    elif extras_type == "leg_bye":
        if extras_runs < 1:
            raise ValueError("A leg bye must include at least one run.")
        total = extras_runs
        state["leg_byes"] += extras_runs
        if total % 2 == 1:
            _swap_strike(state)
    elif extras_type == "penalty":
        if extras_runs < 1:
            raise ValueError("Penalty runs must be at least one.")
        is_legal = False
        total = extras_runs
        state["penalty_runs"] += extras_runs
    else:
        total = runs_batter
        if runs_batter % 2 == 1:
            _swap_strike(state)

    state["runs"] += total
    if is_legal:
        state["legal_balls"] += 1

    if delivery.get("is_wicket"):
        wicket_type = delivery.get("wicket_type")
        dismissed_id = delivery.get("dismissed_player_id")
        if wicket_type not in WICKET_TYPES:
            raise ValueError("Choose a valid wicket type.")
        if dismissed_id not in (state["striker_id"], state["non_striker_id"]):
            raise ValueError("The dismissed player must be one of the two batters.")
        new_batter_id = delivery.get("new_batter_id")
        if new_batter_id in (state["striker_id"], state["non_striker_id"]):
            raise ValueError("The incoming batter is already at the crease.")
        if wicket_type != "retired_hurt":
            state["wickets"] += 1

        balls_per_over = int(state["balls_per_over"])
        innings_ends = (
            state["wickets"] >= state["max_wickets"]
            or (is_legal and state["legal_balls"] >= state["max_overs"] * balls_per_over)
            or (state["target"] is not None and state["runs"] >= state["target"])
        )
        if not new_batter_id and not innings_ends:
            raise ValueError("Select the incoming batter.")

        if dismissed_id == state["striker_id"]:
            state["striker_id"] = new_batter_id
        else:
            state["non_striker_id"] = new_batter_id

    balls_per_over = int(state["balls_per_over"])
    if is_legal and state["legal_balls"] % balls_per_over == 0:
        _swap_strike(state)
        state["last_bowler_id"] = state["bowler_id"]
        state["bowler_id"] = None

    state["over_number"], state["ball_in_over"] = next_ball(state)

    if state["wickets"] >= state["max_wickets"]:
        state["status"] = "all_out"
        state["completed"] = True
    elif state["legal_balls"] >= state["max_overs"] * balls_per_over:
        state["status"] = "overs_completed"
        state["completed"] = True
    elif state["target"] is not None and state["runs"] >= state["target"]:
        state["status"] = "target_reached"
        state["completed"] = True

    return state


def replay(setup: InningsSetup, deliveries: list[dict]) -> dict:
    state = new_state(setup)
    for delivery in deliveries:
        if delivery.get("is_void"):
            continue
        if state["completed"]:
            break
        apply_delivery(state, delivery)
    return state


def bowler_overs(state: dict) -> float:
    return state["legal_balls"] / state["balls_per_over"]
