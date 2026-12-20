"""`GET /api/audit`: recent audit events for the auditor's own tenant (read-only).

First version: the latest events, newest first. Filters and cursor pagination come in T11.
There is deliberately no endpoint that changes audit rows (the database forbids it anyway).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.auth.deps import get_engine, require_role
from app.auth.principal import Principal

router = APIRouter(prefix="/api", tags=["audit"])


class AuditUserOut(BaseModel):
    id: int
    name: str
    email: str


class AuditEventOut(BaseModel):
    id: int
    occurred_at: datetime
    event_type: str
    user: AuditUserOut | None
    details: dict[str, Any]


class AuditList(BaseModel):
    events: list[AuditEventOut]


_EVENTS = text(
    """
    SELECT a.id, a.occurred_at, a.event_type, a.details,
           u.id AS user_id, u.name AS user_name, u.email AS user_email
    FROM audit_log a
    LEFT JOIN users u ON u.id = a.user_id AND u.tenant_id = a.tenant_id
    WHERE a.tenant_id = :tenant_id
    ORDER BY a.occurred_at DESC, a.id DESC
    LIMIT :limit
    """
)


@router.get("/audit", response_model=AuditList)
def audit_events(
    principal: Annotated[Principal, Depends(require_role("auditor"))],
    request: Request,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> AuditList:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        rows = conn.execute(_EVENTS, {"tenant_id": principal.tenant_id, "limit": limit})
        events = [
            AuditEventOut(
                id=r.id,
                occurred_at=r.occurred_at,
                event_type=r.event_type,
                user=(
                    AuditUserOut(id=r.user_id, name=r.user_name, email=r.user_email)
                    if r.user_id is not None
                    else None
                ),
                details=r.details,
            )
            for r in rows
        ]
    return AuditList(events=events)
