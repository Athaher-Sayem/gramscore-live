from __future__ import annotations

from app.extensions import db
from app.models import (
    CricketDelivery,
    CricketInnings,
    CricketLineup,
    CricketMatchState,
    CricketWicket,
    Match,
    TeamMembership,
)
from app.services.scoring import cricket as engine
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload


def get_or_create_state(match: Match) -> CricketMatchState:
    state = db.session.get(CricketMatchState, match.id)
    if state is not None:
        return state
    state = CricketMatchState(match_id=match.id, status="setup")
    db.session.add(state)
    db.session.flush()
    return state


def lineups(match: Match, side: str | None = None) -> list[CricketLineup]:
    stmt = (
        select(CricketLineup)
        .where(CricketLineup.match_id == match.id)
        .options(joinedload(CricketLineup.player))
        .order_by(CricketLineup.side, CricketLineup.batting_order, CricketLineup.id)
    )
    if side:
        stmt = stmt.where(CricketLineup.side == side)
    return list(db.session.scalars(stmt).all())


def side_team(match: Match, side: str):
    match_side = match.side(side)
    if match_side is None or match_side.entry is None or match_side.entry.team_id is None:
        raise ValueError("Cricket scoring requires team entries.")
    return match_side.entry.team


def team_roster(team_id: int):
    return list(
        db.session.scalars(
            select(TeamMembership)
            .where(
                TeamMembership.team_id == team_id,
                TeamMembership.is_active.is_(True),
            )
            .options(joinedload(TeamMembership.player))
        ).all()
    )


def player_choices_for_side(match: Match, side: str):
    team = side_team(match, side)
    return [
        (membership.player_id, membership.player.display_name)
        for membership in team_roster(team.id)
    ]


def overs_text(legal_balls: int, balls_per_over: int) -> str:
    return f"{legal_balls // balls_per_over}.{legal_balls % balls_per_over}"


def innings_setup(innings: CricketInnings) -> engine.InningsSetup:
    return engine.InningsSetup(
        batting_side=innings.batting_side,
        bowling_side=innings.bowling_side,
        opening_striker_id=innings.opening_striker_id,
        opening_non_striker_id=innings.opening_non_striker_id,
        opening_bowler_id=innings.opening_bowler_id,
        max_overs=innings.max_overs,
        max_wickets=innings.max_wickets,
        balls_per_over=innings.balls_per_over,
        target=innings.target,
    )


def delivery_payload(delivery: CricketDelivery) -> dict:
    wicket = delivery.wicket
    return {
        "batter_id": delivery.batter_id,
        "non_striker_id": delivery.non_striker_id,
        "bowler_id": delivery.bowler_id,
        "runs_batter": delivery.runs_batter,
        "extras_type": delivery.extras_type,
        "extras_runs": delivery.extras_runs,
        "is_wicket": delivery.is_wicket,
        "wicket_type": wicket.wicket_type if wicket else None,
        "dismissed_player_id": wicket.dismissed_player_id if wicket else None,
        "new_batter_id": delivery.new_batter_id,
        "is_void": delivery.is_void,
    }


def deliveries_for_innings(innings: CricketInnings) -> list[CricketDelivery]:
    return list(
        db.session.scalars(
            select(CricketDelivery)
            .where(CricketDelivery.innings_id == innings.id)
            .options(joinedload(CricketDelivery.wicket))
            .order_by(CricketDelivery.id)
        ).all()
    )


def replay_innings(innings: CricketInnings) -> dict:
    return engine.replay(
        innings_setup(innings),
        [delivery_payload(delivery) for delivery in deliveries_for_innings(innings)],
    )


def out_ids(innings: CricketInnings) -> set[int]:
    return set(
        db.session.scalars(
            select(CricketWicket.dismissed_player_id).where(
                CricketWicket.innings_id == innings.id,
                CricketWicket.is_void.is_(False),
            )
        ).all()
    )


def available_batters(match: Match, innings: CricketInnings, state: dict):
    dismissed = out_ids(innings)
    at_crease = {state.get("striker_id"), state.get("non_striker_id")}
    return [
        (row.player_id, row.player.display_name)
        for row in lineups(match, innings.batting_side)
        if row.player_id not in dismissed and row.player_id not in at_crease
    ]


def batter_runs(innings: CricketInnings, player_id: int | None) -> int:
    if player_id is None:
        return 0
    return int(
        db.session.scalar(
            select(func.coalesce(func.sum(CricketDelivery.runs_batter), 0)).where(
                CricketDelivery.innings_id == innings.id,
                CricketDelivery.batter_id == player_id,
                CricketDelivery.is_void.is_(False),
                CricketDelivery.extras_type.is_distinct_from("wide"),
            )
        )
        or 0
    )


def as_int(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid numeric selection.") from error


def validate_bowler(
    innings: CricketInnings,
    bowler_id: int,
    last_bowler_id: int | None,
    max_overs: int,
) -> None:
    lineup = {row.player_id for row in lineups(innings.match, innings.bowling_side)}
    if bowler_id not in lineup:
        raise ValueError("Select a bowler from the bowling lineup.")
    if bowler_id == last_bowler_id:
        raise ValueError("A bowler cannot bowl consecutive overs.")
    legal_balls = int(
        db.session.scalar(
            select(func.count(CricketDelivery.id)).where(
                CricketDelivery.innings_id == innings.id,
                CricketDelivery.bowler_id == bowler_id,
                CricketDelivery.is_legal_ball.is_(True),
                CricketDelivery.is_void.is_(False),
            )
        )
        or 0
    )
    if legal_balls >= max_overs * innings.balls_per_over:
        raise ValueError("This bowler has reached the over limit.")
