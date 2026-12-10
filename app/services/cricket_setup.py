from __future__ import annotations

from datetime import UTC, datetime

from app.extensions import db
from app.models import CricketInnings, CricketLineup, Match
from app.services.cricket_common import (
    get_or_create_state,
    lineups,
    side_team,
    team_roster,
)


def _validate_lineup(match: Match, side: str, player_ids: list[int]) -> None:
    team = side_team(match, side)
    roster = {membership.player_id for membership in team_roster(team.id)}
    if len(player_ids) != len(set(player_ids)):
        raise ValueError("A player cannot appear twice in the same lineup.")
    if any(player_id not in roster for player_id in player_ids):
        raise ValueError("Every selected player must be on the team roster.")


def setup_match(
    match: Match,
    *,
    side_a_players: list[int],
    side_b_players: list[int],
    toss_winner_side: str,
    toss_decision: str,
    opening_striker_id: int,
    opening_non_striker_id: int,
    opening_bowler_id: int,
    captain_ids: dict[str, int] | None = None,
    wicketkeeper_ids: dict[str, int] | None = None,
) -> None:
    if match.status not in {"scheduled", "ready"}:
        raise ValueError("The match has already started.")
    state = get_or_create_state(match)
    if state.status != "setup":
        raise ValueError("The match setup has already been completed.")
    rules = match.ruleset_snapshot or {}
    required = int(rules.get("players_per_side", 11))
    if len(side_a_players) != required or len(side_b_players) != required:
        raise ValueError(f"Select exactly {required} players per side.")
    if toss_winner_side not in {"A", "B"} or toss_decision not in {"bat", "bowl"}:
        raise ValueError("Choose the toss winner and decision.")

    _validate_lineup(match, "A", side_a_players)
    _validate_lineup(match, "B", side_b_players)

    for row in lineups(match):
        db.session.delete(row)
    db.session.flush()

    captain_ids = captain_ids or {}
    wicketkeeper_ids = wicketkeeper_ids or {}
    for side, player_ids in (("A", side_a_players), ("B", side_b_players)):
        for order, player_id in enumerate(player_ids, start=1):
            db.session.add(
                CricketLineup(
                    match_id=match.id,
                    side=side,
                    player_id=player_id,
                    batting_order=order,
                    is_captain=player_id == captain_ids.get(side),
                    is_wicketkeeper=player_id == wicketkeeper_ids.get(side),
                )
            )
    db.session.flush()

    batting_side = (
        toss_winner_side if toss_decision == "bat" else ("B" if toss_winner_side == "A" else "A")
    )
    bowling_side = "B" if batting_side == "A" else "A"
    batting_lineup = {row.player_id for row in lineups(match, batting_side)}
    bowling_lineup = {row.player_id for row in lineups(match, bowling_side)}
    if opening_striker_id not in batting_lineup or opening_non_striker_id not in batting_lineup:
        raise ValueError("The opening batters must be in the batting lineup.")
    if opening_striker_id == opening_non_striker_id:
        raise ValueError("The opening batters must be different.")
    if opening_bowler_id not in bowling_lineup:
        raise ValueError("The opening bowler must be in the bowling lineup.")

    innings = CricketInnings(
        match_id=match.id,
        innings_number=1,
        batting_side=batting_side,
        bowling_side=bowling_side,
        opening_striker_id=opening_striker_id,
        opening_non_striker_id=opening_non_striker_id,
        opening_bowler_id=opening_bowler_id,
        max_overs=int(rules.get("overs", 20)),
        max_wickets=int(rules.get("wickets", required - 1)),
        balls_per_over=int(rules.get("balls_per_over", 6)),
        status="in_progress",
        started_at=datetime.now(UTC),
    )
    db.session.add(innings)
    db.session.flush()

    state.current_innings_id = innings.id
    state.innings_number = 1
    state.target = None
    state.toss_winner_side = toss_winner_side
    state.toss_decision = toss_decision
    state.status = "live"
    match.status = "live"
    match.started_at = match.started_at or datetime.now(UTC)
    match.version += 1
    db.session.flush()


def setup_second_innings(
    match: Match,
    *,
    opening_striker_id: int,
    opening_non_striker_id: int,
    opening_bowler_id: int,
) -> None:
    state = get_or_create_state(match)
    innings = state.current_innings
    if innings is None or innings.status != "pending_setup":
        raise ValueError("The second innings is not waiting for setup.")
    batting_lineup = {row.player_id for row in lineups(match, innings.batting_side)}
    bowling_lineup = {row.player_id for row in lineups(match, innings.bowling_side)}
    if opening_striker_id not in batting_lineup or opening_non_striker_id not in batting_lineup:
        raise ValueError("The opening batters must be in the batting lineup.")
    if opening_striker_id == opening_non_striker_id:
        raise ValueError("The opening batters must be different.")
    if opening_bowler_id not in bowling_lineup:
        raise ValueError("The opening bowler must be in the bowling lineup.")
    innings.opening_striker_id = opening_striker_id
    innings.opening_non_striker_id = opening_non_striker_id
    innings.opening_bowler_id = opening_bowler_id
    innings.status = "in_progress"
    innings.started_at = datetime.now(UTC)
    state.status = "live"
    match.status = "live"
    match.version += 1
    db.session.flush()
