"""The principal: who is making this request, loaded from the database on every request.

Nothing about the user (role, tenant, groups) is cached in the session or the cookie, so a change
by an admin, or a deactivation, takes effect on the very next request.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import Connection, text

from app.auth.sessions import SessionScope, hash_token

Role = Literal["employee", "admin", "auditor"]
GroupKind = Literal["department", "project"]


@dataclass(frozen=True)
class GroupRef:
    id: int
    slug: str
    name: str
    kind: GroupKind


@dataclass(frozen=True)
class Principal:
    session_id: int
    user_id: int
    email: str
    name: str
    role: Role
    tenant_id: int
    tenant_slug: str
    tenant_name: str
    groups: tuple[GroupRef, ...]
    csrf_token: str
    session_expires_at: datetime

    @property
    def group_ids(self) -> tuple[int, ...]:
        return tuple(g.id for g in self.groups)


_SESSION_USER = text(
    """
    SELECT s.id AS session_id, s.csrf_token, s.expires_at,
           u.id AS user_id, u.email, u.name, u.role,
           t.id AS tenant_id, t.slug AS tenant_slug, t.name AS tenant_name
    FROM sessions s
    JOIN users u ON u.id = s.user_id
    JOIN tenants t ON t.id = u.tenant_id
    WHERE s.token_hash = :token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > now()
      AND s.scope = :scope
      AND u.is_active
    """
)

# Both conditions on tenant_id are redundant with the composite foreign keys; they are kept so
# that this query can never return another tenant's groups even if a constraint were dropped.
_USER_GROUPS = text(
    """
    SELECT g.id, g.slug, g.name, g.kind
    FROM user_groups ug
    JOIN groups g ON g.id = ug.group_id AND g.tenant_id = ug.tenant_id
    WHERE ug.user_id = :user_id AND ug.tenant_id = :tenant_id
    ORDER BY g.slug
    """
)


def load_principal(conn: Connection, token: str, scope: SessionScope = "web") -> Principal | None:
    """The principal for a session token, or None if the session is unknown, expired, revoked,
    issued for another scope (an MCP token is not a web session, and the reverse), or belongs
    to an inactive user."""
    row = conn.execute(_SESSION_USER, {"token_hash": hash_token(token), "scope": scope}).first()
    if row is None:
        return None
    groups = tuple(
        GroupRef(id=g.id, slug=g.slug, name=g.name, kind=g.kind)
        for g in conn.execute(_USER_GROUPS, {"user_id": row.user_id, "tenant_id": row.tenant_id})
    )
    return Principal(
        session_id=row.session_id,
        user_id=row.user_id,
        email=row.email,
        name=row.name,
        role=row.role,
        tenant_id=row.tenant_id,
        tenant_slug=row.tenant_slug,
        tenant_name=row.tenant_name,
        groups=groups,
        csrf_token=row.csrf_token,
        session_expires_at=row.expires_at,
    )
