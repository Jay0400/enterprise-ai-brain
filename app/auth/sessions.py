"""Server-side sessions. The browser holds a random token; the database stores only its hash.

A stolen database therefore yields no usable session tokens, and any session can be revoked at
once by setting revoked_at.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import Connection, text

SESSION_COOKIE = "brain_session"
# Where a session may be used (migration 0005): the web API, or the MCP server.
SessionScope = Literal["web", "mcp"]
CSRF_HEADER = "X-CSRF-Token"


def hash_token(token: str) -> bytes:
    """SHA-256 of the token (32 bytes). Tokens are 256-bit random values, so no salt is needed."""
    return hashlib.sha256(token.encode("utf-8")).digest()


@dataclass(frozen=True)
class NewSession:
    token: str  # goes into the cookie only; never stored or logged
    csrf_token: str
    expires_at: datetime


def create_session(
    conn: Connection, user_id: int, ttl: timedelta, scope: SessionScope = "web"
) -> NewSession:
    """`scope="web"` is the browser cookie; `"mcp"` is a token for the MCP server only."""
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = conn.execute(
        text(
            """
            INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, scope)
            VALUES (:token_hash, :user_id, :csrf_token, now() + :ttl, :scope)
            RETURNING expires_at
            """
        ),
        {
            "token_hash": hash_token(token),
            "user_id": user_id,
            "csrf_token": csrf_token,
            "ttl": ttl,
            "scope": scope,
        },
    ).scalar_one()
    return NewSession(token=token, csrf_token=csrf_token, expires_at=expires_at)


def revoke_session(conn: Connection, session_id: int) -> None:
    conn.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL"),
        {"id": session_id},
    )


def revoke_token(conn: Connection, token: str) -> None:
    """Revoke the session behind a token, if any (used when logging in over an old session)."""
    conn.execute(
        text(
            "UPDATE sessions SET revoked_at = now() "
            "WHERE token_hash = :token_hash AND revoked_at IS NULL"
        ),
        {"token_hash": hash_token(token)},
    )
