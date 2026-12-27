from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_login import current_user

from app.extensions import db
from app.models import Match
from app.services.cricket_scoring import (
    CricketVersionConflict,
    record_delivery,
    state_payload,
    undo_last_delivery,
)
from app.services.scoring.access import can_score_match, can_view_match

cricket_api_bp = Blueprint("cricket_api", __name__, url_prefix="/api/v1")


def _cricket_match(match_id: int) -> Match | None:
    match = db.session.get(Match, match_id)
    if match is None or match.sport.code != "cricket":
        return None
    return match


def _error(code: str, message: str, status: int, state=None):
    payload = {"error": {"code": code, "message": message}}
    if state is not None:
        payload["state"] = state
    return jsonify(payload), status


@cricket_api_bp.get("/cricket/matches/<int:match_id>/state")
def state(match_id: int):
    match = _cricket_match(match_id)
    if match is None or not can_view_match(current_user, match):
        return _error("not_found", "Cricket match not found.", 404)
    payload = state_payload(match)
    db.session.commit()
    etag = payload["etag"]
    if request.headers.get("If-None-Match") == etag:
        return "", 304, {"ETag": etag}
    response = jsonify(payload)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "no-cache"
    return response


@cricket_api_bp.get("/cricket/matches/<int:match_id>/scorecard")
def scorecard(match_id: int):
    match = _cricket_match(match_id)
    if match is None or not can_view_match(current_user, match):
        return _error("not_found", "Cricket match not found.", 404)
    payload = state_payload(match)
    db.session.commit()
    return jsonify({"scorecard": payload["scorecard"]})


@cricket_api_bp.post("/cricket/matches/<int:match_id>/deliveries")
def deliveries(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _cricket_match(match_id)
    if match is None:
        return _error("not_found", "Cricket match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    payload = data.get("payload") or {}
    if not isinstance(client_uuid, str) or not isinstance(expected_version, int):
        return _error("invalid_request", "client_uuid and expected_version are required.", 400)
    if not isinstance(payload, dict):
        return _error("invalid_request", "payload must be an object.", 400)
    try:
        state_data = record_delivery(
            match.id,
            actor=current_user,
            payload=payload,
            client_uuid=client_uuid,
            expected_version=expected_version,
        )
    except CricketVersionConflict:
        return _error(
            "version_conflict",
            "The match changed. Reload the current state.",
            409,
            state_payload(match),
        )
    except ValueError as error:
        db.session.rollback()
        return _error("invalid_delivery", str(error), 400)
    return jsonify(state_data)


@cricket_api_bp.post("/cricket/matches/<int:match_id>/undo")
def undo(match_id: int):
    if not current_user.is_authenticated:
        return _error("authentication_required", "Sign in to score this match.", 401)
    match = _cricket_match(match_id)
    if match is None:
        return _error("not_found", "Cricket match not found.", 404)
    if not can_score_match(current_user, match):
        return _error("forbidden", "You are not assigned to score this match.", 403)

    data = request.get_json(silent=True) or {}
    client_uuid = data.get("client_uuid")
    expected_version = data.get("expected_version")
    reason = data.get("reason") or "Scorer correction"
    if not isinstance(client_uuid, str) or not isinstance(expected_version, int):
        return _error("invalid_request", "client_uuid and expected_version are required.", 400)
    try:
        state_data = undo_last_delivery(
            match.id,
            actor=current_user,
            reason=reason,
            client_uuid=client_uuid,
            expected_version=expected_version,
        )
    except CricketVersionConflict:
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
