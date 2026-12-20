"""Audit ledger, read-only, own tenant only, for auditors and admins.

- `GET /api/audit`: the latest events, newest first, with their hash-chain position.
  Filters and cursor pagination come in T11.
- `GET /api/audit/verify`: recompute the tenant's hash chain (see app/audit/chain.py).

There is deliberately no endpoint that changes audit rows (the database forbids it anyway).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.audit.chain import verify_chain
from app.auth.deps import get_engine, require_role
from app.auth.principal import Principal

router = APIRouter(prefix="/api", tags=["audit"])


class AuditUserOut(BaseModel):
    id: int
    name: str
    email: str


class AuditEventOut(BaseModel):
    id: int
    chain_seq: int
    row_hash: str  # hex SHA-256
    occurred_at: datetime
    event_type: str
    user: AuditUserOut | None
    details: dict[str, Any]


class AuditList(BaseModel):
    events: list[AuditEventOut]


class ChainOut(BaseModel):
    ok: bool
    rows: int
    head_hash: str | None
    first_bad_seq: int | None
    problem: str | None


# Separation of duties is not modelled in the MVP: admins may read their tenant's ledger too.
AuditReader = Annotated[Principal, Depends(require_role("auditor", "admin"))]


_EVENTS = text(
    """
    SELECT a.id, a.chain_seq, a.row_hash, a.occurred_at, a.event_type, a.details,
           u.id AS user_id, u.name AS user_name, u.email AS user_email
    FROM audit_log a
    LEFT JOIN users u ON u.id = a.user_id AND u.tenant_id = a.tenant_id
    WHERE a.tenant_id = :tenant_id
    ORDER BY a.chain_seq DESC
    LIMIT :limit
    """
)


@router.get("/audit", response_model=AuditList)
def audit_events(
    principal: AuditReader,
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
                chain_seq=r.chain_seq,
                row_hash=bytes(r.row_hash).hex(),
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


@router.get("/audit/verify", response_model=ChainOut)
def verify_audit_chain(principal: AuditReader, request: Request, response: Response) -> ChainOut:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        report = verify_chain(conn, principal.tenant_id)
    return ChainOut(
        ok=report.ok,
        rows=report.rows,
        head_hash=report.head_hash,
        first_bad_seq=report.first_bad_seq,
        problem=report.problem,
    )
