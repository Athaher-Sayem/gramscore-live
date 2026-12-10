from __future__ import annotations

from app.extensions import db
from app.models import Match, Tournament
from sqlalchemy import select
from sqlalchemy.orm import selectinload


def _int_value(value, preferred: str | None = None) -> int | None:
    if isinstance(value, dict):
        if preferred and preferred in value:
            value = value[preferred]
        else:
            for key in ("goals", "score", "runs", "points", "games"):
                if key in value:
                    value = value[key]
                    break
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_value(value, preferred: str) -> float | None:
    if isinstance(value, dict):
        value = value.get(preferred)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _overs_value(value) -> float | None:
    """Convert an overs display such as ``12.4`` into 12 + 4/6 overs."""
    balls_per_over = 6
    if isinstance(value, dict):
        balls_per_over = int(value.get("balls_per_over") or 6)
        value = value.get("overs")
    if value is None:
        return None
    text = str(value)
    if "." in text:
        whole, balls = text.split(".", 1)
        try:
            return int(whole) + int(balls) / balls_per_over
        except (TypeError, ValueError):
            return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _new_row(entry) -> dict:
    return {
        "entry": entry,
        "group": None,
        "played": 0,
        "wins": 0,
        "draws": 0,
        "losses": 0,
        "ties": 0,
        "points": 0,
        "goals_for": 0,
        "goals_against": 0,
        "goal_difference": 0,
        "runs_for": 0,
        "runs_against": 0,
        "overs_for": 0.0,
        "overs_against": 0.0,
        "net_run_rate": None,
        "games_won": 0,
        "games_lost": 0,
        "games_difference": 0,
        "points_won": 0,
        "points_lost": 0,
        "points_difference": 0,
    }


def _win(row: dict, points: int = 3) -> None:
    row["wins"] += 1
    row["points"] += points


def _loss(row: dict) -> None:
    row["losses"] += 1


def _draw(row: dict, points: int = 1) -> None:
    row["draws"] += 1
    row["points"] += points


def compute_standings(tournament: Tournament) -> list[dict]:
    entries = tournament.approved_entries
    rows = {entry.id: _new_row(entry) for entry in entries}
    matches = db.session.scalars(
        select(Match)
        .where(Match.tournament_id == tournament.id, Match.status == "completed")
        .options(selectinload(Match.sides))
    ).all()

    sport = tournament.sport.code
    for match in matches:
        side_a = match.side("A")
        side_b = match.side("B")
        if not side_a or not side_b or not side_a.entry_id or not side_b.entry_id:
            continue
        if side_a.entry_id not in rows or side_b.entry_id not in rows:
            continue
        row_a = rows[side_a.entry_id]
        row_b = rows[side_b.entry_id]
        if match.group_name:
            row_a["group"] = match.group_name
            row_b["group"] = match.group_name
        row_a["played"] += 1
        row_b["played"] += 1
        summary = match.score_summary or {}

        if sport == "football":
            goals_a = _int_value(summary.get("a"), "goals")
            goals_b = _int_value(summary.get("b"), "goals")
            if goals_a is not None and goals_b is not None:
                row_a["goals_for"] += goals_a
                row_a["goals_against"] += goals_b
                row_b["goals_for"] += goals_b
                row_b["goals_against"] += goals_a
                if goals_a > goals_b:
                    _win(row_a)
                    _loss(row_b)
                elif goals_b > goals_a:
                    _win(row_b)
                    _loss(row_a)
                else:
                    _draw(row_a)
                    _draw(row_b)
            elif match.winner_side == "A":
                _win(row_a)
                _loss(row_b)
            elif match.winner_side == "B":
                _win(row_b)
                _loss(row_a)

        elif sport == "cricket":
            runs_a = _int_value(summary.get("a"), "runs")
            runs_b = _int_value(summary.get("b"), "runs")
            overs_a = _overs_value(summary.get("a"))
            overs_b = _overs_value(summary.get("b"))
            if runs_a is not None:
                row_a["runs_for"] += runs_a
                row_b["runs_against"] += runs_a
            if runs_b is not None:
                row_b["runs_for"] += runs_b
                row_a["runs_against"] += runs_b
            if overs_a:
                row_a["overs_for"] += overs_a
                row_b["overs_against"] += overs_a
            if overs_b:
                row_b["overs_for"] += overs_b
                row_a["overs_against"] += overs_b
            if match.winner_side == "A":
                _win(row_a, points=2)
                _loss(row_b)
            elif match.winner_side == "B":
                _win(row_b, points=2)
                _loss(row_a)
            elif runs_a is not None and runs_b is not None:
                if runs_a > runs_b:
                    _win(row_a, points=2)
                    _loss(row_b)
                elif runs_b > runs_a:
                    _win(row_b, points=2)
                    _loss(row_a)
                else:
                    row_a["ties"] += 1
                    row_b["ties"] += 1
                    row_a["points"] += 1
                    row_b["points"] += 1

        elif sport == "badminton":
            games_a = _int_value(summary.get("a"), "games")
            games_b = _int_value(summary.get("b"), "games")
            points_a = _int_value(summary.get("a"), "points")
            points_b = _int_value(summary.get("b"), "points")
            if games_a is not None:
                row_a["games_won"] += games_a
                row_b["games_lost"] += games_a
            if games_b is not None:
                row_b["games_won"] += games_b
                row_a["games_lost"] += games_b
            if points_a is not None:
                row_a["points_won"] += points_a
                row_b["points_lost"] += points_a
            if points_b is not None:
                row_b["points_won"] += points_b
                row_a["points_lost"] += points_b
            if match.winner_side == "A" or (
                games_a is not None and games_b is not None and games_a > games_b
            ):
                _win(row_a, points=0)
                _loss(row_b)
            elif match.winner_side == "B" or (
                games_a is not None and games_b is not None and games_b > games_a
            ):
                _win(row_b, points=0)
                _loss(row_a)

    for row in rows.values():
        row["goal_difference"] = row["goals_for"] - row["goals_against"]
        row["games_difference"] = row["games_won"] - row["games_lost"]
        row["points_difference"] = row["points_won"] - row["points_lost"]
        if row["overs_for"] and row["overs_against"]:
            row["net_run_rate"] = round(
                row["runs_for"] / row["overs_for"] - row["runs_against"] / row["overs_against"],
                3,
            )

    def sort_key(row: dict):
        if sport == "football":
            return (
                -row["points"],
                -row["goal_difference"],
                -row["goals_for"],
                row["entry"].display_name,
            )
        if sport == "cricket":
            return (
                -row["points"],
                -(row["net_run_rate"] if row["net_run_rate"] is not None else -999),
                -row["wins"],
                row["entry"].display_name,
            )
        if sport == "badminton":
            return (
                -row["wins"],
                -row["games_difference"],
                -row["points_difference"],
                row["entry"].display_name,
            )
        return row["entry"].display_name

    return sorted(rows.values(), key=sort_key)
