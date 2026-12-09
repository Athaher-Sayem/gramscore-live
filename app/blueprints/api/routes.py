from flask import Blueprint, current_app, jsonify

from app.services.health import check_database

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")


def _health_response():
    database_ok = check_database()
    payload = {
        "status": "ok" if database_ok else "error",
        "database": "ok" if database_ok else "unavailable",
        "app": current_app.config["APP_NAME"],
        "version": current_app.config["APP_VERSION"],
    }
    response = jsonify(payload)
    response.status_code = 200 if database_ok else 503
    response.headers["Cache-Control"] = "no-store"
    return response


@api_bp.get("/health")
def api_health():
    return _health_response()


def healthz():
    return _health_response()
