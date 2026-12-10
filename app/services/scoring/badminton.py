from __future__ import annotations

from dataclasses import dataclass

SIDES = {"A", "B"}


@dataclass(frozen=True)
class MatchSetup:
    side_a_players: tuple[int, ...]
    side_b_players: tuple[int, ...]
    first_server_side: str
    first_server_player_id: int
    first_receiver_player_id: int
    best_of: int = 3
    points_to_win: int = 21
    win_by: int = 2
    max_points: int = 30
    interval_at: int = 11
    change_ends_at: int = 11


def other_side(side: str) -> str:
    return "B" if side == "A" else "A"


def _players(setup: MatchSetup, side: str) -> tuple[int, ...]:
    return setup.side_a_players if side == "A" else setup.side_b_players


def _validate_setup(setup: MatchSetup) -> None:
    for side, players in (
        ("A", setup.side_a_players),
        ("B", setup.side_b_players),
    ):
        if len(players) not in (1, 2):
            raise ValueError(f"Side {side} must have one or two players.")
        if len(set(players)) != len(players):
            raise ValueError("A player cannot appear twice on the same side.")
    if setup.first_server_side not in SIDES:
        raise ValueError("Choose the first serving side.")
    if setup.first_server_player_id not in _players(setup, setup.first_server_side):
        raise ValueError("The first server must be on the first serving side.")
    if setup.first_receiver_player_id not in _players(setup, other_side(setup.first_server_side)):
        raise ValueError("The first receiver must be on the receiving side.")
    if setup.best_of % 2 == 0:
        raise ValueError("The match format must have an odd number of games.")
    if setup.points_to_win < 1 or setup.max_points < setup.points_to_win:
        raise ValueError("The scoring target and cap are invalid.")


def _initial_courts(setup: MatchSetup) -> dict[str, dict[str, int]]:
    courts: dict[str, dict[str, int]] = {}
    for side, players in (
        ("A", setup.side_a_players),
        ("B", setup.side_b_players),
    ):
        if len(players) == 1:
            courts[side] = {"right": players[0], "left": players[0]}
        else:
            courts[side] = {"right": players[0], "left": players[1]}

    server_side = setup.first_server_side
    if courts[server_side]["right"] != setup.first_server_player_id:
        courts[server_side]["right"], courts[server_side]["left"] = (
            courts[server_side]["left"],
            courts[server_side]["right"],
        )
    receiver_side = other_side(server_side)
    if courts[receiver_side]["right"] != setup.first_receiver_player_id:
        courts[receiver_side]["right"], courts[receiver_side]["left"] = (
            courts[receiver_side]["left"],
            courts[receiver_side]["right"],
        )
    return courts


def new_state(setup: MatchSetup) -> dict:
    _validate_setup(setup)
    courts = _initial_courts(setup)
    return {
        "players": {
            "A": list(setup.side_a_players),
            "B": list(setup.side_b_players),
        },
        "courts": courts,
        "games_a": 0,
        "games_b": 0,
        "current_game": 1,
        "points_a": 0,
        "points_b": 0,
        "serving_side": setup.first_server_side,
        "server_player_id": setup.first_server_player_id,
        "receiver_player_id": setup.first_receiver_player_id,
        "status": "in_progress",
        "completed": False,
        "game_break": False,
        "interval_state": False,
        "change_ends_state": False,
        "game_winner": None,
        "match_winner": None,
        "last_game_points": None,
        "best_of": setup.best_of,
        "points_to_win": setup.points_to_win,
        "win_by": setup.win_by,
        "max_points": setup.max_points,
        "interval_at": setup.interval_at,
        "change_ends_at": setup.change_ends_at,
    }


def _score(state: dict, side: str) -> int:
    return state["points_a"] if side == "A" else state["points_b"]


def _server_for(state: dict, side: str) -> int:
    court = "right" if _score(state, side) % 2 == 0 else "left"
    return state["courts"][side][court]


def _receiver_for(state: dict, serving_side: str) -> int:
    server_id = state["server_player_id"]
    server_court = "right" if state["courts"][serving_side]["right"] == server_id else "left"
    return state["courts"][other_side(serving_side)][server_court]


def _game_won(state: dict) -> str | None:
    points_a = state["points_a"]
    points_b = state["points_b"]
    for side, points, opponent in (
        ("A", points_a, points_b),
        ("B", points_b, points_a),
    ):
        if points >= state["max_points"]:
            return side
        if points >= state["points_to_win"] and points - opponent >= state["win_by"]:
            return side
    return None


def _reset_courts(state: dict, serving_side: str, first_server: int) -> None:
    players = state["players"][serving_side]
    partner = next(
        (player for player in players if player != first_server),
        first_server,
    )
    state["courts"][serving_side] = {"right": first_server, "left": partner}
    opponents = state["players"][other_side(serving_side)]
    if len(opponents) == 1:
        state["courts"][other_side(serving_side)] = {
            "right": opponents[0],
            "left": opponents[0],
        }
    else:
        state["courts"][other_side(serving_side)] = {
            "right": opponents[0],
            "left": opponents[1],
        }


def apply_rally(state: dict, scoring_side: str) -> dict:
    if state["completed"]:
        raise ValueError("The match is complete.")
    if state["game_break"]:
        raise ValueError("Start the next game before scoring.")
    if scoring_side not in SIDES:
        raise ValueError("Choose the side that won the rally.")

    serving_side = state["serving_side"]
    if scoring_side == serving_side:
        courts = state["courts"][serving_side]
        courts["right"], courts["left"] = courts["left"], courts["right"]

    if scoring_side == "A":
        state["points_a"] += 1
    else:
        state["points_b"] += 1

    state["serving_side"] = scoring_side
    state["server_player_id"] = _server_for(state, scoring_side)
    state["receiver_player_id"] = _receiver_for(state, scoring_side)

    winner = _game_won(state)
    if winner is None:
        leader = max(state["points_a"], state["points_b"])
        if not state["interval_state"] and leader >= state["interval_at"]:
            state["interval_state"] = True
        if (
            state["current_game"] == state["best_of"]
            and not state["change_ends_state"]
            and leader >= state["change_ends_at"]
        ):
            state["change_ends_state"] = True
        return state

    state["game_winner"] = winner
    state["last_game_points"] = (state["points_a"], state["points_b"])
    if winner == "A":
        state["games_a"] += 1
    else:
        state["games_b"] += 1

    if state["games_a"] > state["best_of"] // 2 or state["games_b"] > state["best_of"] // 2:
        state["completed"] = True
        state["status"] = "completed"
        state["match_winner"] = winner
        state["game_break"] = False
        return state

    first_server = state["server_player_id"]
    state["current_game"] += 1
    state["points_a"] = 0
    state["points_b"] = 0
    state["interval_state"] = False
    state["change_ends_state"] = False
    state["game_break"] = True
    state["status"] = "game_break"
    _reset_courts(state, winner, first_server)
    state["serving_side"] = winner
    state["server_player_id"] = first_server
    state["receiver_player_id"] = _receiver_for(state, winner)
    return state


def start_next_game(state: dict) -> dict:
    if not state["game_break"]:
        raise ValueError("The next game is not waiting to start.")
    state["game_break"] = False
    state["status"] = "in_progress"
    state["game_winner"] = None
    return state


def replay(setup: MatchSetup, events: list[dict]) -> dict:
    state = new_state(setup)
    for event in events:
        if event.get("type") == "game_start":
            start_next_game(state)
        else:
            apply_rally(state, event.get("scoring_side"))
    return state


def score_summary(state: dict) -> dict:
    return {
        "a": {"games": state["games_a"], "points": state["points_a"]},
        "b": {"games": state["games_b"], "points": state["points_b"]},
    }
