from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_login import current_user

from app.extensions import db
from app.models import Match
from app.services.badminton_scoring import (
    BadmintonVersionConflict,
    record_rally,
    start_next_game,
    state_payload,
    undo_last_event,
)
from app.services.scoring.access import can_score_match, can_view_match

badminton_api_bp = Blueprint("badminton_api", __name__, url_prefix="/api/v1")


def _badminton_match(match_id: int) -> Match | None:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "badminton":
        return None
    return match


def _error(code: str, message: str, status: int, state=None):
    payload = {"error": {"code": code, "message": message}}
    if state is not None:
        payload["state"] = state
    return jsonify(payload), status


@badminton_api_bp.get("/badminton/matches/<int:match_id>/state")
def state(match_id: int):
    match = _badminton_match(match_id)
    if match is None or not can_view_match(current_user, match):
        return _error("not_found", "Badminton match not found.", 404)
    payload = state_payload(match)
    db.session.commit()
    etag = payload["etag"]
    if request.headers.get("If-None-Match") == etag:
        return "", 304, {"ETag": etag}
    response = jsonify(payload)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "no-cache"
    return response


@badminton_api_bp.post("/badminton/matches/<int:match_id>/rallies")
def rallies(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _badminton_match(match_id)
    if match is None:
        return _error("not_found", "Badminton match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    scoring_side = data.get("scoring_side")
    if not isinstance(client_uuid, str) or not isinstance(expected_version, int):
        return _error("invalid_request", "client_uuid and expected_version are required.", 400)
    try:
        state_data = record_rally(
            match.id,
            actor=current_user,
            scoring_side=scoring_side,
            client_uuid=client_uuid,
            expected_version=expected_version,
        )
    except BadmintonVersionConflict:
        return _error(
            "version_conflict",
            "The match changed. Reload the current state.",
            409,
            state_payload(match),
        )
    except ValueError as error:
        db.session.rollback()
        return _error("invalid_rally", str(error), 400)
    return jsonify(state_data)


@badminton_api_bp.post("/badminton/matches/<int:match_id>/games/start")
def game_start(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _badminton_match(match_id)
    if match is None:
        return _error("not_found", "Badminton match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    if not isinstance(client_uuid, str) or not isinstance(expected_version, int):
        return _error("invalid_request", "client_uuid and expected_version are required.", 400)
    try:
        state_data = start_next_game(
            match.id,
            actor=current_user,
            client_uuid=client_uuid,
            expected_version=expected_version,
        )
    except BadmintonVersionConflict:
        return _error(
            "version_conflict",
            "The match changed. Reload the current state.",
            409,
            state_payload(match),
        )
    except ValueError as error:
        db.session.rollback()
        return _error("invalid_game_start", str(error), 400)
    return jsonify(state_data)


@badminton_api_bp.post("/badminton/matches/<int:match_id>/undo")
def undo(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _badminton_match(match_id)
    if match is None:
        return _error("not_found", "Badminton match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    reason = data.get("reason") or "Scorer correction"
    if not isinstance(client_uuid, str) or not isinstance(expected_version, int):
        return _error("invalid_request", "client_uuid and expected_version are required.", 400)
    try:
        state_data = undo_last_event(
            match.id,
            actor=current_user,
            reason=reason,
            client_uuid=client_uuid,
            expected_version=expected_version,
        )
    except BadmintonVersionConflict:
        return _error(
            "version_conflict",
            "The match changed. Reload the current state.",
            409,
            state_payload(match),
        )
    except ValueError as error:
        db.session.rollback()
        return _error("invalid_undo", str(error), 400)
    return jsonify(state_data)
