from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_login import current_user

from app.extensions import db
from app.models import Match
from app.services.football_scoring import (
    VersionConflict,
    match_player_stats,
    record_event,
    state_payload,
    undo_event,
)
from app.services.scoring.access import can_score_match, can_view_match

football_api_bp = Blueprint("football_api", __name__, url_prefix="/api/v1")


def _football_match(match_id: int) -> Match | None:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "football":
        return None
    return match


def _error(code: str, message: str, status: int, state=None):
    payload = {"error": {"code": code, "message": message}}
    if state is not None:
        payload["state"] = state
    return jsonify(payload), status


def _state_response(match: Match):
    state = state_payload(match)
    db.session.commit()
    etag = state["etag"]
    if request.headers.get("If-None-Match") == etag:
        return "", 304, {"ETag": etag}
    response = jsonify(state)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "no-cache"
    return response


@football_api_bp.get("/matches/<int:match_id>/state")
def state(match_id: int):
    match = _football_match(match_id)
    if match is None or not can_view_match(current_user, match):
        return _error("not_found", "Football match not found.", 404)
    return _state_response(match)


@football_api_bp.get("/football/matches/<int:match_id>/stats")
def stats(match_id: int):
    match = _football_match(match_id)
    if match is None or not can_view_match(current_user, match):
        return _error("not_found", "Football match not found.", 404)
    return jsonify({"stats": match_player_stats(match)})


@football_api_bp.post("/football/matches/<int:match_id>/events")
def events(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _football_match(match_id)
    if match is None:
        return _error("not_found", "Football match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    event_type = data.get("event_type")
    payload = data.get("payload") or {}
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    if not isinstance(event_type, str) or not isinstance(client_uuid, str):
        return _error("invalid_request", "event_type and client_uuid are required.", 400)
    if not isinstance(expected_version, int):
        return _error("invalid_request", "expected_version must be an integer.", 400)
    seconds_ago = data.get("seconds_ago", 0)
    if not isinstance(seconds_ago, int) or isinstance(seconds_ago, bool) or seconds_ago < 0:
        return _error("invalid_request", "seconds_ago must be a positive integer.", 400)
    if not isinstance(payload, dict):
        return _error("invalid_request", "payload must be an object.", 400)

    try:
        state_data = record_event(
            match.id,
            actor=current_user,
            event_type=event_type,
            payload=payload,
            client_uuid=client_uuid,
            expected_version=expected_version,
            seconds_ago=seconds_ago,
        )
    except VersionConflict:
        return _error(
            "version_conflict",
            "The match changed. Reload the current state.",
            409,
            state_payload(match),
        )
    except ValueError as error:
        db.session.rollback()
        return _error("invalid_event", str(error), 400)
    return jsonify(state_data)


@football_api_bp.post("/football/matches/<int:match_id>/undo")
def undo(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _football_match(match_id)
    if match is None:
        return _error("not_found", "Football match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    target_event_id = data.get("target_event_id")
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    reason = data.get("reason") or "Scorer correction"
    if not isinstance(target_event_id, int) or not isinstance(client_uuid, str):
        return _error("invalid_request", "target_event_id and client_uuid are required.", 400)
    if not isinstance(expected_version, int):
        return _error("invalid_request", "expected_version must be an integer.", 400)

    try:
        state_data = undo_event(
            match.id,
            actor=current_user,
            target_event_id=target_event_id,
            reason=reason,
            client_uuid=client_uuid,
            expected_version=expected_version,
        )
    except VersionConflict:
        return _error(
            "version_conflict",
            "The match changed. Reload the current state.",
            409,
            state_payload(match),
        )
    except ValueError as error:
        db.session.rollback()
        return _error("invalid_event", str(error), 400)
    return jsonify(state_data)
