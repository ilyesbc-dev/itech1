"""Modification history (audit trail)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditLog


def audit(db: Session, user, action: str, entity: str, entity_id, details: dict | None = None,
          commit: bool = False) -> None:
    db.add(AuditLog(username=getattr(user, "username", None) or "system", action=action, entity=entity,
                    entity_id=str(entity_id), details=details or {}))
    if commit:
        db.commit()
