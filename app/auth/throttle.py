"""Per-email login throttling (stretch S3; table from migration 0006).

Policy: after `max_failures` failed sign-ins for one email within `window_minutes`, that email
is locked for `window_minutes`. While locked, login answers 429 before any password check, so
locked attempts cost no hashing and add no audit rows. A successful login clears the count.

Every call runs inside the login transaction. `seconds_locked` first takes a transaction-level
advisory lock on the email, so concurrent attempts for one email are counted one at a time.
"""

from __future__ import annotations

import hashlib
import math

from sqlalchemy import Connection, text

_LOCK = text("SELECT pg_advisory_xact_lock(:lock_key)")

_LOCKED_FOR = text(
    """
    SELECT extract(epoch FROM locked_until - now()) FROM login_throttle
    WHERE email_hash = :k AND locked_until > now()
    """
)

# A window that has ended restarts the count at 1. Reaching the limit locks the email.
_RECORD_FAILURE = text(
    """
    INSERT INTO login_throttle AS t (email_hash, failures, window_started_at, locked_until)
    VALUES (:k, 1, now(),
            CASE WHEN 1 >= :max THEN now() + make_interval(mins => :mins) END)
    ON CONFLICT (email_hash) DO UPDATE SET
        failures = CASE WHEN t.window_started_at <= now() - make_interval(mins => :mins)
                        THEN 1 ELSE t.failures + 1 END,
        window_started_at = CASE WHEN t.window_started_at <= now() - make_interval(mins => :mins)
                                 THEN now() ELSE t.window_started_at END,
        locked_until = CASE
            WHEN (CASE WHEN t.window_started_at <= now() - make_interval(mins => :mins)
                       THEN 1 ELSE t.failures + 1 END) >= :max
            THEN now() + make_interval(mins => :mins)
        END
    """
)

# Rows whose window and lock have both ended carry no information: drop them, so a spray of
# made-up emails cannot keep growing the table.
_PRUNE = text(
    """
    DELETE FROM login_throttle
    WHERE window_started_at <= now() - make_interval(mins => :mins)
      AND (locked_until IS NULL OR locked_until <= now())
    """
)

_CLEAR = text("DELETE FROM login_throttle WHERE email_hash = :k")


def email_key(email: str) -> bytes:
    """The stored key: SHA-256 of the normalised email (never the email itself)."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).digest()


def _lock_key(key: bytes) -> int:
    return int.from_bytes(key[:8], "big", signed=True)


def seconds_locked(conn: Connection, key: bytes) -> int:
    """Serialise attempts for this email, then return whole seconds left on its lock (0 = open)."""
    conn.execute(_LOCK, {"lock_key": _lock_key(key)})
    remaining = conn.execute(_LOCKED_FOR, {"k": key}).scalar()
    return max(1, math.ceil(float(remaining))) if remaining is not None else 0


def record_failure(conn: Connection, key: bytes, *, max_failures: int, window_minutes: int) -> None:
    params = {"k": key, "max": max_failures, "mins": window_minutes}
    conn.execute(_RECORD_FAILURE, params)
    conn.execute(_PRUNE, {"mins": window_minutes})


def clear(conn: Connection, key: bytes) -> None:
    conn.execute(_CLEAR, {"k": key})
