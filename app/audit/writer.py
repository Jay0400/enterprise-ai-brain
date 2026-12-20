"""The only code that writes audit rows. The database allows INSERT only (see migration 0001)."""

from __future__ import annotations

import json
from typing import Any, Literal

from sqlalchemy import Connection, text

AuthEvent = Literal["auth.login_success", "auth.login_failed", "auth.logout"]

_INSERT = text(
    """
    INSERT INTO audit_log (tenant_id, user_id, event_type, request_id, details)
    VALUES (:tenant_id, :user_id, :event_type, :request_id, CAST(:details AS jsonb))
    """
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
