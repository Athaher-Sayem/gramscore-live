from __future__ import annotations

from app.extensions import db
from app.models import CricketInnings, CricketWicket, Match
from app.services.cricket_common import (
    available_batters,
    deliveries_for_innings,
    lineups,
    overs_text,
)
from app.services.scoring import cricket as engine
from sqlalchemy import select
from sqlalchemy.orm import joinedload


def player_name(player_id: int | None) -> str | None:
    if not player_id:
        return None
    from app.models import Player

    player = db.session.get(Player, player_id)
    return player.display_name if player else None


def dismissal_text(wicket: CricketWicket) -> str:
    bowler = wicket.bowler.display_name if wicket.bowler else None
    fielder = wicket.fielder.display_name if wicket.fielder else None
    if wicket.wicket_type == "run_out":
        return f"run out ({fielder})" if fielder else "run out"
    if wicket.wicket_type == "caught":
        if fielder and bowler:
            return f"c ({fielder}) b ({bowler})"
        return "caught"
    if wicket.wicket_type == "stumped":
        if fielder and bowler:
            return f"st ({fielder}) b ({bowler})"
        return "stumped"
    if wicket.wicket_type in {"bowled", "lbw", "hit_wicket"}:
        if bowler:
            return f"{wicket.wicket_type.replace('_', ' ')} b ({bowler})"
        return wicket.wicket_type.replace("_", " ")
    return wicket.wicket_type.replace("_", " ")


def scorecard(match: Match, innings: CricketInnings, state: dict) -> dict:
    deliveries = deliveries_for_innings(innings)
    wickets = list(
        db.session.scalars(
            select(CricketWicket)
            .where(
                CricketWicket.innings_id == innings.id,
                CricketWicket.is_void.is_(False),
            )
            .options(
                joinedload(CricketWicket.dismissed_player),
                joinedload(CricketWicket.fielder),
                joinedload(CricketWicket.bowler),
            )
            .order_by(CricketWicket.id)
        ).all()
    )
    runs_by_batter: dict[int, int] = {}
    batted_ids: set[int] = set()
    for delivery in deliveries:
        if delivery.is_void:
            continue
        if delivery.batter_id is not None:
            batted_ids.add(delivery.batter_id)
            if delivery.extras_type != "wide":
                runs_by_batter[delivery.batter_id] = (
                    runs_by_batter.get(delivery.batter_id, 0) + delivery.runs_batter
                )
        if delivery.non_striker_id is not None:
            batted_ids.add(delivery.non_striker_id)

    batting_rows = []
    for row in lineups(match, innings.batting_side):
        player_id = row.player_id
        runs = runs_by_batter.get(player_id, 0)
        balls = sum(
            1
            for delivery in deliveries
            if delivery.batter_id == player_id
            and not delivery.is_void
            and (delivery.is_legal_ball or delivery.extras_type == "no_ball")
        )
        fours = sum(
            1
            for delivery in deliveries
            if delivery.batter_id == player_id
            and not delivery.is_void
            and delivery.runs_batter == 4
        )
        sixes = sum(
            1
            for delivery in deliveries
            if delivery.batter_id == player_id
            and not delivery.is_void
            and delivery.runs_batter == 6
        )
        dismissal = next(
            (wicket for wicket in wickets if wicket.dismissed_player_id == player_id),
            None,
        )
        at_crease = player_id in {
            state.get("striker_id"),
            state.get("non_striker_id"),
        }
        has_batted = player_id in batted_ids or at_crease
        if dismissal is not None:
            description = dismissal_text(dismissal)
        elif has_batted:
            description = "not out"
        else:
            description = "did not bat"
        batting_rows.append(
            {
                "player_id": player_id,
                "player_name": row.player.display_name,
                "runs": runs,
                "balls": balls,
                "fours": fours,
                "sixes": sixes,
                "strike_rate": round(runs / balls * 100, 2) if balls else 0,
                "dismissal": description,
                "not_out": dismissal is None,
                "did_not_bat": dismissal is None and not has_batted,
                "is_striker": player_id == state.get("striker_id"),
                "is_non_striker": player_id == state.get("non_striker_id"),
            }
        )

    bowling_rows = []
    for row in lineups(match, innings.bowling_side):
        player_id = row.player_id
        bowler_deliveries = [
            delivery
            for delivery in deliveries
            if delivery.bowler_id == player_id and not delivery.is_void
        ]
        if not bowler_deliveries:
            continue
        legal_balls = sum(1 for delivery in bowler_deliveries if delivery.is_legal_ball)
        runs_conceded = sum(
            delivery.runs_batter
            + (delivery.extras_runs if delivery.extras_type in {"wide", "no_ball"} else 0)
            for delivery in bowler_deliveries
        )
        bowler_wickets = sum(
            1
            for wicket in wickets
            if wicket.bowler_id == player_id and wicket.wicket_type in engine.BOWLER_CREDIT_TYPES
        )
        maidens = 0
        over_numbers = {delivery.over_number for delivery in bowler_deliveries}
        for over_number in over_numbers:
            over_deliveries = [
                delivery for delivery in bowler_deliveries if delivery.over_number == over_number
            ]
            over_legal_balls = sum(1 for delivery in over_deliveries if delivery.is_legal_ball)
            over_runs = sum(
                delivery.runs_batter
                + (delivery.extras_runs if delivery.extras_type in {"wide", "no_ball"} else 0)
                for delivery in over_deliveries
            )
            if over_legal_balls == innings.balls_per_over and over_runs == 0:
                maidens += 1
        bowling_rows.append(
            {
                "player_id": player_id,
                "player_name": row.player.display_name,
                "overs": overs_text(legal_balls, innings.balls_per_over),
                "legal_balls": legal_balls,
                "maidens": maidens,
                "runs": runs_conceded,
                "wickets": bowler_wickets,
                "wides": sum(1 for delivery in bowler_deliveries if delivery.extras_type == "wide"),
                "no_balls": sum(
                    1 for delivery in bowler_deliveries if delivery.extras_type == "no_ball"
                ),
                "economy": round(runs_conceded / (legal_balls / innings.balls_per_over), 2)
                if legal_balls
                else 0,
            }
        )

    recent = []
    for delivery in deliveries[-12:]:
        if delivery.is_void:
            continue
        recent.append(
            {
                "over": f"{delivery.over_number}.{delivery.ball_in_over}",
                "runs": delivery.runs_batter
                + (delivery.extras_runs if delivery.extras_type else 0),
                "extras": delivery.extras_type,
                "wicket": delivery.is_wicket,
                "batter": delivery.batter.display_name if delivery.batter else None,
                "bowler": delivery.bowler.display_name if delivery.bowler else None,
            }
        )

    target = innings.target
    remaining_balls = innings.max_overs * innings.balls_per_over - state["legal_balls"]
    required_runs = max(0, target - state["runs"]) if target else None
    current_run_rate = (
        round(state["runs"] / (state["legal_balls"] / innings.balls_per_over), 2)
        if state["legal_balls"]
        else 0
    )
    required_run_rate = (
        round(required_runs / (remaining_balls / innings.balls_per_over), 2)
        if target and remaining_balls > 0
        else None
    )
    return {
        "innings": {
            "number": innings.innings_number,
            "batting_side": innings.batting_side,
            "bowling_side": innings.bowling_side,
            "runs": state["runs"],
            "wickets": state["wickets"],
            "overs": overs_text(state["legal_balls"], innings.balls_per_over),
            "target": target,
            "status": state["status"],
        },
        "batting": batting_rows,
        "bowling": bowling_rows,
        "extras": {
            "wides": state["wides"],
            "no_balls": state["no_balls"],
            "byes": state["byes"],
            "leg_byes": state["leg_byes"],
            "penalty": state["penalty_runs"],
            "total": state["wides"]
            + state["no_balls"]
            + state["byes"]
            + state["leg_byes"]
            + state["penalty_runs"],
        },
        "fall_of_wickets": [
            {
                "runs": wicket.team_runs_at_dismissal,
                "wickets": index,
                "player": wicket.dismissed_player.display_name
                if wicket.dismissed_player
                else "Unknown",
            }
            for index, wicket in enumerate(wickets, start=1)
        ],
        "recent": recent,
        "current": {
            "striker_id": state.get("striker_id"),
            "non_striker_id": state.get("non_striker_id"),
            "bowler_id": state.get("bowler_id"),
            "striker": player_name(state.get("striker_id")),
            "non_striker": player_name(state.get("non_striker_id")),
            "bowler": player_name(state.get("bowler_id")),
            "required_runs": required_runs,
            "required_balls": remaining_balls,
            "current_run_rate": current_run_rate,
            "required_run_rate": required_run_rate,
            "last_bowler_id": state.get("last_bowler_id"),
        },
        "available_batters": available_batters(match, innings, state),
    }


def score_summary(match: Match, current_innings: CricketInnings, current_state: dict) -> dict:
    summary = {
        "a": {"runs": 0, "wickets": 0, "overs": "0.0", "balls_per_over": 6},
        "b": {"runs": 0, "wickets": 0, "overs": "0.0", "balls_per_over": 6},
    }
    innings_rows = db.session.scalars(
        select(CricketInnings)
        .where(CricketInnings.match_id == match.id)
        .order_by(CricketInnings.innings_number)
    ).all()
    for innings in innings_rows:
        if innings.id == current_innings.id:
            summary[innings.batting_side.lower()] = {
                "runs": current_state["runs"],
                "wickets": current_state["wickets"],
                "overs": overs_text(current_state["legal_balls"], innings.balls_per_over),
                "balls_per_over": innings.balls_per_over,
            }
        else:
            summary[innings.batting_side.lower()] = {
                "runs": innings.runs,
                "wickets": innings.wickets,
                "overs": innings.overs_display,
                "balls_per_over": innings.balls_per_over,
            }
    return summary
