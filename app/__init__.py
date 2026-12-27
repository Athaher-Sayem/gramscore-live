from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

import click
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, logout_user
from flask_wtf.csrf import CSRFError

from app.blueprints import (
    admin_blueprints,
    api_bp,
    badminton_api_bp,
    cricket_api_bp,
    football_api_bp,
    scorer_bp,
)
from app.blueprints.api.routes import healthz
from app.blueprints.authentication import auth_bp
from app.blueprints.public import public_bp
from app.config import CONFIG_MAP, validate_production_config
from app.extensions import babel, csrf, db, limiter, login_manager, migrate
from app.utils.http import page_url
from app.utils.i18n import format_datetime, format_day, get_locale, get_timezone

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

login_manager.login_view = "auth.login"
login_manager.login_message = None


@login_manager.user_loader
def load_user(user_id: str):
    from app.models import User

    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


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
    login_manager.init_app(app)
    csrf.init_app(app)
    babel.init_app(app, locale_selector=get_locale, timezone_selector=get_timezone)
    limiter.init_app(app)

    # Import models so Alembic sees the metadata.
    from app import models  # noqa: F401

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    for blueprint in admin_blueprints:
        app.register_blueprint(blueprint)
    app.register_blueprint(api_bp)
    app.register_blueprint(football_api_bp)
    app.register_blueprint(cricket_api_bp)
    app.register_blueprint(badminton_api_bp)
    app.register_blueprint(scorer_bp)
    app.add_url_rule("/healthz", "healthz", healthz)

    _register_error_handlers(app)
    _register_security_headers(app)
    _register_template_context(app)
    _register_active_user_guard(app)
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
            "page_url": page_url,
        }

    app.jinja_env.filters["datetime"] = format_datetime
    app.jinja_env.filters["day"] = format_day


def _register_active_user_guard(app: Flask) -> None:
    @app.before_request
    def enforce_active_user():
        if request.endpoint == "static":
            return None
        if current_user.is_authenticated and not current_user.is_active:
            logout_user()
            if request.path.startswith("/api/"):
                return (
                    jsonify(
                        error={
                            "code": "inactive_user",
                            "message": "This account is inactive.",
                        }
                    ),
                    401,
                )
            flash(_("Your account is inactive. Contact an administrator."), "danger")
            return redirect(url_for("auth.login"))
        return None


def _register_cli(app: Flask) -> None:
    @app.cli.command("check-db")
    def check_db_command():
        """Verify that the configured database is reachable."""
        from app.services.health import check_database

        if check_database():
            click.echo("Database OK")
        else:
            raise click.ClickException("Database unavailable")

    @app.cli.command("seed-roles")
    def seed_roles_command():
        """Create the built-in roles if they are missing."""
        from app.services.users import ensure_roles

        ensure_roles()
        db.session.commit()
        click.echo("Roles seeded.")

    @app.cli.command("seed-sports")
    def seed_sports_command():
        """Create the default sports, categories, and rulesets."""
        from app.services.scoring.rules import seed_rulesets
        from app.services.sports import seed_sports

        seed_sports()
        seed_rulesets()
        db.session.commit()
        click.echo("Sports, categories, and rulesets seeded.")

    @app.cli.command("seed-demo")
    @click.option(
        "--password", help="Also let the demo scorer sign in as demo_scorer with this password."
    )
    def seed_demo_command(password):
        """Add three demo tournaments with finished, live and coming matches."""
        from app.services.demo import seed_demo

        try:
            seed_demo(password=password)
        except ValueError as error:
            db.session.rollback()
            raise click.ClickException(str(error)) from error
        click.echo("Demo tournaments created.")

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--full-name", prompt="Full name")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin_command(username, email, full_name, password):
        """Create an initial super administrator."""
        from app.services.users import create_user, ensure_roles

        ensure_roles()
        try:
            user = create_user(
                username=username,
                email=email,
                full_name=full_name,
                password=password,
                role_names=("admin",),
                is_superadmin=True,
            )
            db.session.commit()
        except ValueError as error:
            db.session.rollback()
            raise click.ClickException(str(error)) from error
        click.echo(f"Super admin created: {user.username}")
