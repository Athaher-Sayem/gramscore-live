from urllib.parse import urlsplit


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
