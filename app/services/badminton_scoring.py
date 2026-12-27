from __future__ import annotations

from datetime import UTC, datetime

from app.extensions import db
from app.models import (
    BadmintonGame,
    BadmintonMatchState,
    BadmintonRally,
    Match,
    MatchEvent,
    Player,
)
from app.services.progression import update_later_rounds
from app.services.scoring import badminton as engine
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload


class BadmintonVersionConflict(Exception):
    def __init__(self, current_version: int):
        self.current_version = current_version
        super().__init__("The match has changed since this action was prepared.")


def get_or_create_state(match: Match) -> BadmintonMatchState:
    state = db.session.get(BadmintonMatchState, match.id)
    if state is not None:
        return state
    state = BadmintonMatchState(match_id=match.id, status="setup")
    db.session.add(state)
    db.session.flush()
    return state


def side_players(match: Match, side: str) -> list[Player]:
    match_side = match.side(side)
    if match_side is None or match_side.entry is None:
        raise ValueError("Badminton scoring requires player or pair entries.")
    entry = match_side.entry
    if entry.entry_type == "player" and entry.player is not None:
        return [entry.player]
    if entry.entry_type == "pair" and entry.pair is not None:
        return [entry.pair.player_a, entry.pair.player_b]
    raise ValueError("Badminton scoring requires player or pair entries.")


def player_choices(match: Match) -> list[tuple[int, str]]:
    choices = []
    for side in ("A", "B"):
        for player in side_players(match, side):
            choices.append((player.id, f"{side} — {player.display_name}"))
    return choices


def _engine_setup(match: Match, state: BadmintonMatchState) -> engine.MatchSetup:
    rules = match.ruleset_snapshot or {}
    if (
        state.first_server_side is None
        or state.first_server_player_id is None
        or state.first_receiver_player_id is None
    ):
        raise ValueError("Set up the first server and receiver before scoring.")
    return engine.MatchSetup(
        side_a_players=tuple(player.id for player in side_players(match, "A")),
        side_b_players=tuple(player.id for player in side_players(match, "B")),
        first_server_side=state.first_server_side,
        first_server_player_id=state.first_server_player_id,
        first_receiver_player_id=state.first_receiver_player_id,
        best_of=int(rules.get("best_of", 3)),
        points_to_win=int(rules.get("points_to_win", 21)),
        win_by=int(rules.get("win_by", 2)),
        max_points=int(rules.get("max_points", 30)),
        interval_at=int(rules.get("interval_at", 11)),
        change_ends_at=int(rules.get("change_ends_at", 11)),
    )


def _events(match: Match) -> list[dict]:
    rows = db.session.scalars(
        select(MatchEvent)
        .where(
            MatchEvent.match_id == match.id,
            MatchEvent.event_type.in_(("badminton_rally", "badminton_game_start")),
            MatchEvent.voided_at.is_(None),
        )
        .order_by(MatchEvent.seq)
    ).all()
    events = []
    for row in rows:
        if row.event_type == "badminton_game_start":
            events.append({"type": "game_start"})
        else:
            events.append({"scoring_side": (row.payload or {}).get("scoring_side")})
    return events


def replay_state(match: Match, state: BadmintonMatchState) -> dict:
    return engine.replay(_engine_setup(match, state), _events(match))


def _player_name(player_id: int | None) -> str | None:
    if not player_id:
        return None
    player = db.session.get(Player, player_id)
    return player.display_name if player else None


def _game(match: Match, game_number: int) -> BadmintonGame | None:
    return db.session.scalar(
        select(BadmintonGame).where(
            BadmintonGame.match_id == match.id,
            BadmintonGame.game_number == game_number,
        )
    )


def _side_payload(match: Match, side: str) -> dict:
    match_side = match.side(side)
    if match_side is None:
        return {"display_name": "TBD", "entry_id": None, "entry_type": None, "players": []}
    try:
        players = [
            {"id": player.id, "name": player.display_name} for player in side_players(match, side)
        ]
    except ValueError:
        players = []
    return {
        "display_name": match_side.display_name_snapshot,
        "entry_id": match_side.entry_id,
        "entry_type": match_side.entry.entry_type if match_side.entry else None,
        "players": players,
    }


def _games_payload(match: Match) -> list[dict]:
    games = db.session.scalars(
        select(BadmintonGame)
        .where(BadmintonGame.match_id == match.id)
        .order_by(BadmintonGame.game_number)
    ).all()
    return [
        {
            "game_number": game.game_number,
            "points_a": game.points_a,
            "points_b": game.points_b,
            "winner_side": game.winner_side,
            "status": game.status,
        }
        for game in games
    ]


def _recent_payload(match: Match) -> list[dict]:
    rallies = db.session.scalars(
        select(BadmintonRally)
        .where(
            BadmintonRally.match_id == match.id,
            BadmintonRally.is_void.is_(False),
        )
        .options(
            joinedload(BadmintonRally.game),
            joinedload(BadmintonRally.server),
            joinedload(BadmintonRally.receiver),
        )
        .order_by(BadmintonRally.id.desc())
        .limit(12)
    ).all()
    return [
        {
            "rally_number": rally.rally_number,
            "game_number": rally.game.game_number,
            "scoring_side": rally.scoring_side,
            "server_side": rally.server_side,
            "server": rally.server.display_name if rally.server else None,
            "receiver": rally.receiver.display_name if rally.receiver else None,
            "points_a": rally.points_a_after,
            "points_b": rally.points_b_after,
        }
        for rally in reversed(rallies)
    ]


def state_payload(match: Match) -> dict:
    state = get_or_create_state(match)
    now = datetime.now(UTC)
    payload = {
        "match": {
            "id": match.id,
            "slug": match.slug,
            "status": match.status,
            "version": match.version,
            "tournament": match.tournament.name if match.tournament else None,
            "round": match.round_name,
            "result_summary": match.result_summary,
        },
        "sides": {
            "A": _side_payload(match, "A"),
            "B": _side_payload(match, "B"),
        },
        "games": _games_payload(match),
        "recent": _recent_payload(match),
        "score": {
            "a": {"games": 0, "points": 0},
            "b": {"games": 0, "points": 0},
        },
        "server_time": now.isoformat(),
        "etag": f'W/"badminton-{match.id}-v{match.version}"',
        "state": {
            "status": state.status,
            "current_game": 1,
            "games_a": 0,
            "games_b": 0,
            "points_a": 0,
            "points_b": 0,
            "serving_side": None,
            "server_player_id": None,
            "receiver_player_id": None,
            "server": None,
            "receiver": None,
            "interval_state": False,
            "change_ends_state": False,
            "game_break": False,
            "game_winner": None,
            "match_winner": None,
        },
    }
    if state.status == "setup" or state.first_server_side is None:
        return payload
    current = replay_state(match, state)
    payload["state"] = {
        "status": state.status,
        "current_game": current["current_game"],
        "games_a": current["games_a"],
        "games_b": current["games_b"],
        "points_a": current["points_a"],
        "points_b": current["points_b"],
        "serving_side": current["serving_side"],
        "server_player_id": current["server_player_id"],
        "receiver_player_id": current["receiver_player_id"],
        "server": _player_name(current["server_player_id"]),
        "receiver": _player_name(current["receiver_player_id"]),
        "interval_state": current["interval_state"],
        "change_ends_state": current["change_ends_state"],
        "game_break": current["game_break"],
        "game_winner": current["game_winner"],
        "match_winner": current["match_winner"],
    }
    payload["score"] = engine.score_summary(current)
    return payload


def setup_match(
    match: Match,
    *,
    first_server_side: str,
    first_server_player_id: int,
    first_receiver_player_id: int,
) -> None:
    if match.status not in {"scheduled", "ready"}:
        raise ValueError("The match has already started.")
    state = get_or_create_state(match)
    if state.status != "setup":
        raise ValueError("The match setup has already been completed.")
    if first_server_side not in ("A", "B"):
        raise ValueError("Choose the first serving side.")

    players_a = side_players(match, "A")
    players_b = side_players(match, "B")
    server_ids = {player.id for player in (players_a if first_server_side == "A" else players_b)}
    receiver_ids = {player.id for player in (players_b if first_server_side == "A" else players_a)}
    if first_server_player_id not in server_ids:
        raise ValueError("The first server must be on the first serving side.")
    if first_receiver_player_id not in receiver_ids:
        raise ValueError("The first receiver must be on the receiving side.")

    rules = match.ruleset_snapshot or {}
    setup = engine.MatchSetup(
        side_a_players=tuple(player.id for player in players_a),
        side_b_players=tuple(player.id for player in players_b),
        first_server_side=first_server_side,
        first_server_player_id=first_server_player_id,
        first_receiver_player_id=first_receiver_player_id,
        best_of=int(rules.get("best_of", 3)),
        points_to_win=int(rules.get("points_to_win", 21)),
        win_by=int(rules.get("win_by", 2)),
        max_points=int(rules.get("max_points", 30)),
        interval_at=int(rules.get("interval_at", 11)),
        change_ends_at=int(rules.get("change_ends_at", 11)),
    )
    engine.new_state(setup)

    state.first_server_side = first_server_side
    state.first_server_player_id = first_server_player_id
    state.first_receiver_player_id = first_receiver_player_id
    state.current_game_number = 1
    state.games_a = 0
    state.games_b = 0
    state.serving_side = first_server_side
    state.server_player_id = first_server_player_id
    state.receiver_player_id = first_receiver_player_id
    state.interval_state = False
    state.change_ends_state = False
    state.game_break = False
    state.status = "live"
    match.status = "live"
    match.started_at = match.started_at or datetime.now(UTC)
    match.version += 1
    db.session.add(
        BadmintonGame(
            match_id=match.id,
            game_number=1,
            status="in_progress",
            started_at=datetime.now(UTC),
        )
    )
    db.session.flush()


def _set_state_from_engine(state: BadmintonMatchState, current: dict) -> None:
    state.current_game_number = current["current_game"]
    state.games_a = current["games_a"]
    state.games_b = current["games_b"]
    state.serving_side = current["serving_side"]
    state.server_player_id = current["server_player_id"]
    state.receiver_player_id = current["receiver_player_id"]
    state.interval_state = current["interval_state"]
    state.change_ends_state = current["change_ends_state"]
    state.game_break = current["game_break"]
    if current["completed"]:
        state.status = "completed"
    elif current["game_break"]:
        state.status = "game_break"
    else:
        state.status = "live"


def _result_summary(match: Match, current: dict) -> str:
    winner = current["match_winner"]
    name = match.side(winner).display_name_snapshot if winner else "Match"
    return f"{name} won {current['games_a']}-{current['games_b']}"


def record_rally(
    match_id: int,
    *,
    actor,
    scoring_side: str,
    client_uuid: str,
    expected_version: int,
) -> dict:
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None or match.sport.code != "badminton":
        raise ValueError("Badminton match not found.")
    if match.status in {"completed", "cancelled", "abandoned", "forfeited"}:
        raise ValueError("This match is no longer open for scoring.")
    existing = db.session.scalar(
        select(MatchEvent).where(
            MatchEvent.match_id == match.id,
            MatchEvent.client_uuid == client_uuid,
        )
    )
    if existing is not None:
        return state_payload(match)
    if expected_version != match.version:
        raise BadmintonVersionConflict(match.version)

    state = get_or_create_state(match)
    if state.status != "live":
        raise ValueError("Set up the match before scoring.")
    current = replay_state(match, state)
    if current["completed"]:
        raise ValueError("The match is complete.")
    if current["game_break"]:
        raise ValueError("Start the next game before scoring.")

    game_number = current["current_game"]
    pre_serving_side = current["serving_side"]
    pre_server_id = current["server_player_id"]
    pre_receiver_id = current["receiver_player_id"]
    new_state = engine.apply_rally(current, scoring_side)

    game = _game(match, game_number)
    if game is None:
        game = BadmintonGame(
            match_id=match.id,
            game_number=game_number,
            status="in_progress",
            started_at=datetime.now(UTC),
        )
        db.session.add(game)
        db.session.flush()
    if new_state["game_winner"] is not None:
        game.points_a, game.points_b = new_state["last_game_points"]
        game.winner_side = new_state["game_winner"]
        game.status = "completed"
        game.ended_at = datetime.now(UTC)
    else:
        game.points_a = new_state["points_a"]
        game.points_b = new_state["points_b"]

    seq = (
        int(
            db.session.scalar(
                select(func.max(MatchEvent.seq)).where(MatchEvent.match_id == match.id)
            )
            or 0
        )
        + 1
    )
    event = MatchEvent(
        match_id=match.id,
        seq=seq,
        client_uuid=client_uuid,
        event_type="badminton_rally",
        payload={
            "scoring_side": scoring_side,
            "game_number": game_number,
            "server_side": pre_serving_side,
            "server_player_id": pre_server_id,
            "receiver_player_id": pre_receiver_id,
        },
        actor_id=actor.id,
        match_version=match.version + 1,
    )
    db.session.add(event)
    db.session.flush()

    rally_count = int(
        db.session.scalar(
            select(func.count(BadmintonRally.id)).where(BadmintonRally.game_id == game.id)
        )
        or 0
    )
    db.session.add(
        BadmintonRally(
            match_id=match.id,
            game_id=game.id,
            event_id=event.id,
            rally_number=rally_count + 1,
            scoring_side=scoring_side,
            server_side=pre_serving_side,
            server_player_id=pre_server_id,
            receiver_player_id=pre_receiver_id,
            points_a_after=game.points_a,
            points_b_after=game.points_b,
        )
    )

    _set_state_from_engine(state, new_state)
    state.last_event_seq = seq
    match.version += 1
    match.score_summary = engine.score_summary(new_state)
    if new_state["completed"]:
        match.status = "completed"
        match.ended_at = datetime.now(UTC)
        match.winner_side = new_state["match_winner"]
        match.result_summary = _result_summary(match, new_state)
    else:
        match.status = "live"
    if match.status == "completed":
        update_later_rounds(match)
    db.session.commit()
    return state_payload(match)


def start_next_game(
    match_id: int,
    *,
    actor,
    client_uuid: str,
    expected_version: int,
) -> dict:
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None or match.sport.code != "badminton":
        raise ValueError("Badminton match not found.")
    existing = db.session.scalar(
        select(MatchEvent).where(
            MatchEvent.match_id == match.id,
            MatchEvent.client_uuid == client_uuid,
        )
    )
    if existing is not None:
        return state_payload(match)
    if expected_version != match.version:
        raise BadmintonVersionConflict(match.version)

    state = get_or_create_state(match)
    if state.status != "game_break":
        raise ValueError("The next game is not waiting to start.")
    current = replay_state(match, state)
    if not current["game_break"]:
        raise ValueError("The next game is not waiting to start.")
    new_state = engine.start_next_game(current)
    game_number = new_state["current_game"]
    game = _game(match, game_number)
    if game is None:
        db.session.add(
            BadmintonGame(
                match_id=match.id,
                game_number=game_number,
                status="in_progress",
                started_at=datetime.now(UTC),
            )
        )
    else:
        game.points_a = 0
        game.points_b = 0
        game.winner_side = None
        game.status = "in_progress"
        game.started_at = datetime.now(UTC)
        game.ended_at = None

    seq = (
        int(
            db.session.scalar(
                select(func.max(MatchEvent.seq)).where(MatchEvent.match_id == match.id)
            )
            or 0
        )
        + 1
    )
    db.session.add(
        MatchEvent(
            match_id=match.id,
            seq=seq,
            client_uuid=client_uuid,
            event_type="badminton_game_start",
            payload={"game_number": game_number},
            actor_id=actor.id,
            match_version=match.version + 1,
        )
    )
    _set_state_from_engine(state, new_state)
    state.last_event_seq = seq
    match.version += 1
    match.status = "live"
    match.score_summary = engine.score_summary(new_state)
    db.session.commit()
    return state_payload(match)


def undo_last_event(
    match_id: int,
    *,
    actor,
    reason: str,
    client_uuid: str,
    expected_version: int,
) -> dict:
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None or match.sport.code != "badminton":
        raise ValueError("Badminton match not found.")
    existing = db.session.scalar(
        select(MatchEvent).where(
            MatchEvent.match_id == match.id,
            MatchEvent.client_uuid == client_uuid,
        )
    )
    if existing is not None:
        return state_payload(match)
    if expected_version != match.version:
        raise BadmintonVersionConflict(match.version)

    state = get_or_create_state(match)
    if state.status == "setup":
        raise ValueError("There is no scoring action to undo.")
    last_event = db.session.scalar(
        select(MatchEvent)
        .where(
            MatchEvent.match_id == match.id,
            MatchEvent.event_type.in_(("badminton_rally", "badminton_game_start")),
            MatchEvent.voided_at.is_(None),
        )
        .order_by(MatchEvent.seq.desc())
        .limit(1)
    )
    if last_event is None:
        raise ValueError("There is no scoring action to undo.")
    last_event.voided_at = datetime.now(UTC)
    last_event.voided_by_id = actor.id

    if last_event.event_type == "badminton_rally":
        rally = db.session.scalar(
            select(BadmintonRally).where(BadmintonRally.event_id == last_event.id)
        )
        if rally is not None:
            rally.is_void = True
    else:
        game_number = (last_event.payload or {}).get("game_number")
        game = _game(match, game_number) if game_number else None
        if game is not None and not game.rallies:
            db.session.delete(game)
            db.session.flush()

    new_state = replay_state(match, state)
    game = _game(match, new_state["current_game"])
    if game is not None and not new_state["game_break"]:
        game.points_a = new_state["points_a"]
        game.points_b = new_state["points_b"]
        game.status = "in_progress"
        game.winner_side = None
        game.ended_at = None

    extra_games = db.session.scalars(
        select(BadmintonGame).where(
            BadmintonGame.match_id == match.id,
            BadmintonGame.game_number > new_state["current_game"],
        )
    ).all()
    for extra in extra_games:
        if not extra.rallies:
            db.session.delete(extra)

    seq = (
        int(
            db.session.scalar(
                select(func.max(MatchEvent.seq)).where(MatchEvent.match_id == match.id)
            )
            or 0
        )
        + 1
    )
    db.session.add(
        MatchEvent(
            match_id=match.id,
            seq=seq,
            client_uuid=client_uuid,
            event_type="undo",
            payload={"target_event_id": last_event.id},
            actor_id=actor.id,
            match_version=match.version + 1,
            correction_of_id=last_event.id,
            reason=(reason or "").strip() or "Scorer correction",
        )
    )
    _set_state_from_engine(state, new_state)
    state.last_event_seq = seq
    match.version += 1
    match.status = "completed" if new_state["completed"] else "live"
    match.winner_side = new_state["match_winner"] if new_state["completed"] else None
    match.result_summary = _result_summary(match, new_state) if new_state["completed"] else None
    match.ended_at = datetime.now(UTC) if new_state["completed"] else None
    match.score_summary = engine.score_summary(new_state)
    update_later_rounds(match)
    db.session.commit()
    return state_payload(match)
