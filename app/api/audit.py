"""Audit ledger, read-only, own tenant only, for auditors and admins.

- `GET /api/audit`: events newest first, with their hash-chain position. Filters: `event_type`
  (repeatable), `user_id`, `from` / `to` (occurred_at, `to` exclusive). Keyset pagination on
  chain_seq: pass `next_cursor` back as `cursor`. Query events carry who asked what, the
  status, the answer and the cited documents.
- `GET /api/audit/verify`: recompute the tenant's hash chain now (see app/audit/chain.py).

There is deliberately no endpoint that changes audit rows (the database forbids it anyway).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.api.pagination import BIGINT_MAX, decode_cursor, encode_cursor
from app.audit.chain import verify_chain
from app.auth.deps import get_engine, require_role
from app.auth.principal import Principal

router = APIRouter(prefix="/api", tags=["audit"])


class AuditUserOut(BaseModel):
    id: int
    name: str
    email: str


class CitedDocumentOut(BaseModel):
    id: UUID
    title: str | None  # None once the document has been deleted (its id stays in the ledger)


class QueryRecordOut(BaseModel):
    question: str | None
    status: str | None  # answered | insufficient_evidence | searched | error
    answer: str | None
    retrieved_chunks: int
    cited_chunk_ids: list[int]
    cited_documents: list[CitedDocumentOut]
    model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    timings_ms: dict[str, float]


class AuditEventOut(BaseModel):
    id: int
    chain_seq: int
    row_hash: str  # hex SHA-256
    occurred_at: datetime
    event_type: str
    request_id: str | None
    user: AuditUserOut | None
    details: dict[str, Any]
    query: QueryRecordOut | None  # set for event_type "query"


class AuditList(BaseModel):
    events: list[AuditEventOut]
    next_cursor: str | None


class ChainOut(BaseModel):
    verified: bool
    rows: int
    head_hash: str | None
    first_bad_seq: int | None
    problem: str | None
    checked_at: datetime


# Separation of duties is not modelled in the MVP: admins may read their tenant's ledger too.
AuditReader = Annotated[Principal, Depends(require_role("auditor", "admin"))]
EventType = Annotated[str, Query(pattern=r"^[a-z_]+(\.[a-z_]+)?$", max_length=64)]

# Every filter is a bound parameter; NULL means "no filter".
_EVENTS = text(
    """
    SELECT a.id, a.chain_seq, a.row_hash, a.occurred_at, a.event_type, a.request_id, a.details,
           a.question, a.status, a.answer, a.retrieved_chunk_ids, a.cited_chunk_ids, a.model,
           a.prompt_tokens, a.completion_tokens, a.timings_ms,
           u.id AS user_id, u.name AS user_name, u.email AS user_email
    FROM audit_log a
    LEFT JOIN users u ON u.id = a.user_id AND u.tenant_id = a.tenant_id
    WHERE a.tenant_id = :tenant_id
      AND (CAST(:before AS bigint) IS NULL OR a.chain_seq < CAST(:before AS bigint))
      AND (CAST(:user_id AS bigint) IS NULL OR a.user_id = CAST(:user_id AS bigint))
      AND (CAST(:types AS text[]) IS NULL OR a.event_type = ANY(CAST(:types AS text[])))
      AND (CAST(:since AS timestamptz) IS NULL OR a.occurred_at >= CAST(:since AS timestamptz))
      AND (CAST(:until AS timestamptz) IS NULL OR a.occurred_at < CAST(:until AS timestamptz))
    ORDER BY a.chain_seq DESC
    LIMIT :limit
    """
)
_TITLES = text(
    "SELECT id, title FROM documents WHERE tenant_id = :t AND id = ANY(CAST(:ids AS uuid[]))"
)


def _uuids(values: Any) -> list[UUID]:
    out: list[UUID] = []
    for value in values if isinstance(values, list) else []:
        try:
            out.append(UUID(str(value)))
        except ValueError:
            continue
    return out


def _query_record(r: Any, titles: dict[UUID, str]) -> QueryRecordOut | None:
    if r.event_type != "query":
        return None
    return QueryRecordOut(
        question=r.question,
        status=r.status,
        answer=r.answer,
        retrieved_chunks=len(r.retrieved_chunk_ids),
        cited_chunk_ids=list(r.cited_chunk_ids),
        cited_documents=[
            CitedDocumentOut(id=d, title=titles.get(d))
            for d in _uuids(r.details.get("cited_document_ids"))
        ],
        model=r.model,
        prompt_tokens=r.prompt_tokens,
        completion_tokens=r.completion_tokens,
        timings_ms=r.timings_ms,
    )


@router.get("/audit", response_model=AuditList)
def audit_events(
    principal: AuditReader,
    request: Request,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    event_type: Annotated[list[EventType] | None, Query(max_length=20)] = None,
    user_id: Annotated[int | None, Query(ge=1, le=BIGINT_MAX)] = None,
    since: Annotated[datetime | None, Query(alias="from")] = None,
    until: Annotated[datetime | None, Query(alias="to")] = None,
) -> AuditList:
    response.headers["Cache-Control"] = "no-store"
    before = decode_cursor(cursor, int)[0] if cursor else None
    with get_engine(request).connect() as conn:
        rows = conn.execute(
            _EVENTS,
            {
                "tenant_id": principal.tenant_id,
                "before": before,
                "user_id": user_id,
                "types": event_type,
                "since": since,
                "until": until,
                "limit": limit + 1,
            },
        ).all()
        page = rows[:limit]
        cited = {
            d
            for r in page
            if r.event_type == "query"
            for d in _uuids(r.details.get("cited_document_ids"))
        }
        titles: dict[UUID, str] = {}
        if cited:
            titles = {
                t.id: t.title
                for t in conn.execute(_TITLES, {"t": principal.tenant_id, "ids": list(cited)})
            }
    events = [
        AuditEventOut(
            id=r.id,
            chain_seq=r.chain_seq,
            row_hash=bytes(r.row_hash).hex(),
            occurred_at=r.occurred_at,
            event_type=r.event_type,
            request_id=r.request_id,
            user=(
                AuditUserOut(id=r.user_id, name=r.user_name, email=r.user_email)
                if r.user_id is not None
                else None
            ),
            details=r.details,
            query=_query_record(r, titles),
        )
        for r in page
    ]
    more = len(rows) > limit
    return AuditList(events=events, next_cursor=encode_cursor(page[-1].chain_seq) if more else None)


@router.get("/audit/verify", response_model=ChainOut)
def verify_audit_chain(principal: AuditReader, request: Request, response: Response) -> ChainOut:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        report = verify_chain(conn, principal.tenant_id)
    return ChainOut(
        verified=report.ok,
        rows=report.rows,
        head_hash=report.head_hash,
        first_bad_seq=report.first_bad_seq,
        problem=report.problem,
        checked_at=datetime.now(UTC),
    )
