"""The only code that writes audit rows. The database allows INSERT only (see migration 0001),
and a trigger chains every row into the tenant's hash chain (migration 0003)."""

from __future__ import annotations

import json
from typing import Any, Literal

from sqlalchemy import Connection, text

AuthEvent = Literal["auth.login_success", "auth.login_failed", "auth.logout"]
DocumentEvent = Literal["admin.document_upload", "ingest.document"]

_INSERT = text(
    """
    INSERT INTO audit_log (tenant_id, user_id, event_type, request_id, details)
    VALUES (:tenant_id, :user_id, :event_type, :request_id, CAST(:details AS jsonb))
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
) -> None:
    conn.execute(
        _INSERT,
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "event_type": event_type,
            "request_id": request_id,
            "details": json.dumps(details or {}),
        },
    )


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
