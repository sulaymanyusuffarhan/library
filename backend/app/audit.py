"""Audit logging helper — every administrative mutation writes a trail entry."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditLog


def audit(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str = "",
    entity_id: str | int = "",
    detail: dict | None = None,
    ip_address: str = "",
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        detail=detail or {},
        ip_address=ip_address,
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
