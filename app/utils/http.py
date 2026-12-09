from urllib.parse import urlsplit

from flask import request, url_for


def page_url(page: int) -> str:
    """Build a pagination URL that preserves the current query filters."""
    args = request.args.to_dict()
    args["page"] = page
    return url_for(request.endpoint, **args)


def is_safe_next(value: str) -> bool:
    """Return True only for local absolute paths.

    Used for post-login and language-switch redirects to avoid open redirects.
    """
    if not value or not value.startswith("/"):
        return False
    if value.startswith("//") or value.startswith("/\\") or "\\" in value:
        return False
    parts = urlsplit(value)
    return not parts.scheme and not parts.netloc
