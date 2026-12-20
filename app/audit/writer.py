"""The only code that writes audit rows. The database allows INSERT only (see migration 0001),
and a trigger chains every row into the tenant's hash chain (migration 0003)."""

from __future__ import annotations

import json
from typing import Any, Literal

from sqlalchemy import Connection, text

AuthEvent = Literal["auth.login_success", "auth.login_failed", "auth.logout"]
DocumentEvent = Literal["admin.document_upload", "ingest.document"]
AdminEvent = Literal[
    "admin.document_access_change",
    "admin.document_delete",
    "admin.user_change",
    "admin.group_change",
]

_INSERT = text(
    """
    INSERT INTO audit_log (tenant_id, user_id, event_type, request_id, details)
    VALUES (:tenant_id, :user_id, :event_type, :request_id, CAST(:details AS jsonb))
    RETURNING id
    """
)


def _insert(
    conn: Connection,
    *,
    event_type: str,
    tenant_id: int,
    user_id: int | None,
    request_id: str | None,
    details: dict[str, Any] | None,
) -> int:
    row_id: int = conn.execute(
        _INSERT,
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "event_type": event_type,
            "request_id": request_id,
            "details": json.dumps(details or {}),
        },
    ).scalar_one()
    return row_id


def record_auth_event(
    conn: Connection,
    *,
    event_type: AuthEvent,
    tenant_id: int,
    user_id: int,
    request_id: str | None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append one authentication event. Never pass passwords, tokens or other secrets."""
    _insert(
        conn,
        event_type=event_type,
        tenant_id=tenant_id,
        user_id=user_id,
        request_id=request_id,
        details=details,
    )


def record_document_event(
    conn: Connection,
    *,
    event_type: DocumentEvent,
    tenant_id: int,
    user_id: int | None,
    request_id: str | None,
    details: dict[str, Any],
) -> None:
    """Append an upload (by an admin) or a bulk-ingest event (no user). Details hold IDs,
    titles and counts only, never document text."""
    _insert(
        conn,
        event_type=event_type,
        tenant_id=tenant_id,
        user_id=user_id,
        request_id=request_id,
        details=details,
    )


def record_admin_event(
    conn: Connection,
    *,
    event_type: AdminEvent,
    tenant_id: int,
    user_id: int,
    request_id: str | None,
    details: dict[str, Any],
) -> int:
    """Append one admin change, in the same transaction as the change itself, and return the
    row id. Details hold IDs, titles, slugs and counts, never passwords or document text."""
    return _insert(
        conn,
        event_type=event_type,
        tenant_id=tenant_id,
        user_id=user_id,
        request_id=request_id,
        details=details,
    )


# "searched": a search without an answer (the MCP tool returns passages, not an answer).
QueryStatus = Literal["answered", "insufficient_evidence", "searched", "error"]

_INSERT_QUERY = text(
    """
    INSERT INTO audit_log (
        tenant_id, user_id, event_type, request_id, question, status, answer,
        retrieved_chunk_ids, cited_chunk_ids, timings_ms, prompt_tokens, completion_tokens,
        model, details
    )
    VALUES (
        :tenant_id, :user_id, 'query', :request_id, :question, :status, :answer,
        CAST(:retrieved AS bigint[]), CAST(:cited AS bigint[]), CAST(:timings AS jsonb),
        :prompt_tokens, :completion_tokens, :model, CAST(:details AS jsonb)
    )
    RETURNING id
    """
)


def record_query_event(
    conn: Connection,
    *,
    tenant_id: int,
    user_id: int,
    request_id: str | None,
    question: str,
    status: QueryStatus,
    answer: str | None,
    retrieved_chunk_ids: list[int],
    cited_chunk_ids: list[int],
    timings_ms: dict[str, float],
    prompt_tokens: int | None,
    completion_tokens: int | None,
    model: str | None,
    details: dict[str, Any],
) -> int:
    """Append one question with its outcome and return the row id. The question and answer
    live here (auditors must see who asked what) and never in the logs."""
    row_id: int = conn.execute(
        _INSERT_QUERY,
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "request_id": request_id,
            "question": question,
            "status": status,
            "answer": answer,
            "retrieved": retrieved_chunk_ids,
            "cited": cited_chunk_ids,
            "timings": json.dumps(timings_ms),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "model": model,
            "details": json.dumps(details),
        },
    ).scalar_one()
    return row_id
