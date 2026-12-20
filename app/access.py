"""The single place that decides which documents a principal may read.

A document is readable when it is in the principal's tenant and its ACL set is either
tenant-wide or shares at least one group with the principal. Every reader of documents (and,
from T06, chunks) must filter through `allowed_acl_set_ids`. There is no role-based bypass:
admins and auditors read exactly what their own groups allow.
"""

from __future__ import annotations

from sqlalchemy import Connection, text

from app.auth.principal import Principal

_ALLOWED_ACL_SETS = text(
    """
    SELECT id FROM acl_sets
    WHERE tenant_id = :tenant_id
      AND (visibility = 'tenant' OR group_ids && CAST(:group_ids AS bigint[]))
    ORDER BY id
    """
)


def allowed_acl_set_ids(conn: Connection, principal: Principal) -> list[int]:
    """ACL sets this principal may read, loaded per request (never cached)."""
    rows = conn.execute(
        _ALLOWED_ACL_SETS,
        {"tenant_id": principal.tenant_id, "group_ids": list(principal.group_ids)},
    )
    return [int(r.id) for r in rows]
