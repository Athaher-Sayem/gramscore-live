from __future__ import annotations

from app.extensions import db
from app.models import AuditLog
from flask import has_request_context, request


def record_audit(
    actor,
    action: str,
    entity_type: str,
    entity_id: int | str | None = None,
    before_data: dict | None = None,
    after_data: dict | None = None,
) -> AuditLog:
    log = AuditLog(
        user_id=(
            actor.id if actor is not None and getattr(actor, "is_authenticated", False) else None
        ),
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before_data=before_data,
        after_data=after_data,
        ip=request.remote_addr if has_request_context() else None,
        user_agent=(
            request.user_agent.string[:255]
            if has_request_context() and request.user_agent
            else None
        ),
    )
    db.session.add(log)
    return log
