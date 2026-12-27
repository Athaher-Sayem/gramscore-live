from __future__ import annotations

from zoneinfo import ZoneInfo

from babel.dates import format_date as babel_format_date
from babel.dates import format_datetime as babel_format_datetime
from flask import current_app, has_request_context, request, session


def get_locale() -> str:
    supported = current_app.config["BABEL_SUPPORTED_LOCALES"]
    if has_request_context():
        requested = request.args.get("lang")
        if requested in supported:
            session["locale"] = requested
        selected = session.get("locale")
        if selected in supported:
            return selected
    return current_app.config["BABEL_DEFAULT_LOCALE"]


def get_timezone() -> ZoneInfo:
    try:
        return ZoneInfo(current_app.config["APP_TIMEZONE"])
    except Exception:
        return ZoneInfo("UTC")


def format_datetime(value, format: str = "medium") -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("UTC"))
    return babel_format_datetime(value, format=format, tzinfo=get_timezone(), locale=get_locale())


def format_day(value) -> str:
    """A calendar day, such as a tournament date. No time zone applies."""
    return babel_format_date(value, format="d MMM y", locale=get_locale()) if value else ""
