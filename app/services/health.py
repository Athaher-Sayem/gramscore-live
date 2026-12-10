from __future__ import annotations

import logging

from app.extensions import db
from sqlalchemy import text

logger = logging.getLogger(__name__)


def check_database() -> bool:
    try:
        db.session.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.exception("Database health check failed")
        db.session.rollback()
        return False
