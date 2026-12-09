from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

import click
from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError

from app.blueprints.api import api_bp
from app.blueprints.api.routes import healthz
from app.blueprints.public import public_bp
from app.config import CONFIG_MAP, validate_production_config
from app.extensions import babel, csrf, db, limiter, migrate
from app.utils.i18n import format_datetime, get_locale, get_timezone

__version__ = "0.1.0"

CSP = (
    "default-src 'self'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'"
)


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or "development"
    if config_name not in CONFIG_MAP:
        raise ValueError(f"Unknown configuration: {config_name}")

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(CONFIG_MAP[config_name])

    if config_name == "production":
        validate_production_config(app.config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    # Flask-Login is initialized in Phase 2 together with the User model.
    csrf.init_app(app)
    babel.init_app(app, locale_selector=get_locale, timezone_selector=get_timezone)
    limiter.init_app(app)

    # Import models so Alembic sees the metadata.
    from app import models  # noqa: F401

    app.register_blueprint(public_bp)
    app.register_blueprint(api_bp)
    app.add_url_rule("/healthz", "healthz", healthz)

    _register_error_handlers(app)
    _register_security_headers(app)
    _register_template_context(app)
    _register_cli(app)

    app.logger.setLevel(logging.INFO)
    return app


def _register_error_handlers(app: Flask) -> None:
    def wants_json() -> bool:
        return (
            request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"
        )

    @app.errorhandler(404)
    def not_found(error):
        if wants_json():
            return jsonify(error={"code": "not_found", "message": "Resource not found."}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(error):
        if wants_json():
            return jsonify(error={"code": "forbidden", "message": "Permission denied."}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(400)
    def bad_request(error):
        if wants_json():
            return jsonify(error={"code": "bad_request", "message": "Invalid request."}), 400
        return render_template("errors/400.html"), 400

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        if wants_json():
            return jsonify(error={"code": "csrf_failed", "message": error.description}), 400
        return render_template("errors/400.html", message=error.description), 400

    @app.errorhandler(500)
    def server_error(error):
        app.logger.exception("Unhandled server error")
        if wants_json():
            return jsonify(error={"code": "server_error", "message": "Internal server error."}), 500
        return render_template("errors/500.html"), 500


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        response.headers.setdefault("Content-Security-Policy", CSP)
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def _register_template_context(app: Flask) -> None:
    @app.context_processor
    def inject_template_globals():
        return {
            "app_name": app.config["APP_NAME"],
            "app_tagline": app.config["APP_TAGLINE"],
            "app_version": app.config["APP_VERSION"],
            "current_locale": get_locale(),
            "supported_locales": [("bn", "বাংলা"), ("en", "English")],
            "current_year": datetime.now(UTC).year,
        }

    app.jinja_env.filters["datetime"] = format_datetime


def _register_cli(app: Flask) -> None:
    @app.cli.command("check-db")
    def check_db_command():
        """Verify that the configured database is reachable."""
        from app.services.health import check_database

        if check_database():
            click.echo("Database OK")
        else:
            raise click.ClickException("Database unavailable")
