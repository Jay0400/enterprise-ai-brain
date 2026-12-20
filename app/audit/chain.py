"""Verify a tenant's audit hash chain (see migration 0003).

The database computes the hashes on insert; this module recomputes them in Python and checks
the links, so a row edited, deleted or reordered without rewriting every later hash is found.
The canonical row text comes from the same `app.audit_log_payload` SQL function the trigger
uses, so both sides hash exactly the same bytes.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import Connection, text

_ROWS = text(
    """
    SELECT a.chain_seq, a.prev_hash, a.row_hash, app.audit_log_payload(a) AS payload
    FROM app.audit_log a
    WHERE a.tenant_id = :tenant_id
    ORDER BY a.chain_seq
    """
)


@dataclass(frozen=True)
class ChainReport:
    ok: bool
    rows: int
    head_hash: str | None  # hex row_hash of the last row checked
    first_bad_seq: int | None
    problem: str | None


def row_hash(prev_hash: bytes | None, payload: str) -> bytes:
    return hashlib.sha256((prev_hash or b"") + payload.encode("utf-8")).digest()


def verify_chain(conn: Connection, tenant_id: int) -> ChainReport:
    """Walk the tenant's chain in order. Stops at the first broken row."""
    expected_seq = 1
    previous: bytes | None = None
    for r in conn.execute(_ROWS, {"tenant_id": tenant_id}):
        prev_hash = bytes(r.prev_hash) if r.prev_hash is not None else None
        stored = bytes(r.row_hash)
        problem: str | None = None
        if r.chain_seq != expected_seq:
            problem = f"expected row {expected_seq}, found row {r.chain_seq} (missing rows)"
        elif prev_hash != previous:
            problem = "does not link to the previous row"
        elif row_hash(prev_hash, r.payload) != stored:
            problem = "contents do not match the stored hash (row was changed)"
        if problem is not None:
            return ChainReport(
                ok=False,
                rows=expected_seq - 1,
                head_hash=previous.hex() if previous else None,
                first_bad_seq=expected_seq,
                problem=problem,
            )
        previous = stored
        expected_seq += 1
    return ChainReport(
        ok=True,
        rows=expected_seq - 1,
        head_hash=previous.hex() if previous else None,
        first_bad_seq=None,
        problem=None,
    )
