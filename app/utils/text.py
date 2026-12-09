from __future__ import annotations

import re
import unicodedata

from app.extensions import db
from sqlalchemy import select


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^\w\s-]", "", value).strip().lower()
    value = re.sub(r"[-\s]+", "-", value)
    return value.strip("-")


def unique_slug(model, name: str, fallback: str, exclude_id: int | None = None) -> str:
    base = slugify(name) or fallback
    candidate = base
    counter = 2
    while True:
        stmt = select(model.id).where(model.slug == candidate)
        if exclude_id is not None:
            stmt = stmt.where(model.id != exclude_id)
        if db.session.scalar(stmt) is None:
            return candidate
        candidate = f"{base}-{counter}"
        counter += 1


def is_hex_color(value: str | None) -> bool:
    return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value or ""))


def is_valid_year(value: int | None) -> bool:
    if value is None:
        return True
    return 1800 <= value <= 2100
