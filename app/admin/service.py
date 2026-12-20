"""Admin changes to users, groups and document access, each in one transaction with its audit
row. Every statement is scoped to the admin's own tenant: an id from another tenant is "not
found", and a group slug from another tenant is "unknown".

Changes take effect on the very next request: the principal (role, groups, active flag) is read
from the database per request, and a document's access moves its chunks in the same statement
(`ON UPDATE CASCADE` on the chunks foreign key).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from app.admin.blast_radius import DocState, Impact, TenantState, UserState, Visibility, compare
from app.audit.writer import record_admin_event
from app.auth.passwords import hash_password
from app.auth.principal import Principal, Role
from app.core.errors import AppError
from app.db.catalog import acl_set_id
from app.retrieval.access import tenant_chunk_counts

GroupKind = Literal["department", "project"]


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class InvalidChangeError(AppError):
    status_code = 422
    code = "validation_error"


# ---- tenant snapshot (for the blast radius) ---------------------------------------------------

_USERS_STATE = text(
    """
    SELECT u.id, u.name, u.email, u.is_active,
           COALESCE(array_agg(ug.group_id) FILTER (WHERE ug.group_id IS NOT NULL), '{}') AS groups
    FROM users u
    LEFT JOIN user_groups ug ON ug.user_id = u.id AND ug.tenant_id = u.tenant_id
    WHERE u.tenant_id = :t
    GROUP BY u.id
    """
)
_DOCS_STATE = text(
    """
    SELECT d.id, d.title, a.visibility, a.group_ids
    FROM documents d
    JOIN acl_sets a ON a.id = d.acl_set_id AND a.tenant_id = d.tenant_id
    WHERE d.tenant_id = :t
    """
)


def load_state(conn: Connection, tenant_id: int) -> TenantState:
    counts = tenant_chunk_counts(conn, tenant_id)
    users = tuple(
        UserState(r.id, r.name, r.email, r.is_active, frozenset(int(g) for g in r.groups))
        for r in conn.execute(_USERS_STATE, {"t": tenant_id})
    )
    docs = tuple(
        DocState(
            r.id,
            r.title,
            r.visibility,
            frozenset(int(g) for g in r.group_ids),
            counts.get(r.id, 0),
        )
        for r in conn.execute(_DOCS_STATE, {"t": tenant_id})
    )
    return TenantState(users=users, documents=docs)


# ---- groups -------------------------------------------------------------------------------------

_GROUPS_BY_SLUG = text(
    "SELECT id, slug FROM groups WHERE tenant_id = :t AND slug = ANY(CAST(:slugs AS text[]))"
)
_SLUGS_BY_ID = text(
    "SELECT id, slug FROM groups WHERE tenant_id = :t AND id = ANY(CAST(:ids AS bigint[]))"
)


def group_ids(conn: Connection, tenant_id: int, slugs: Sequence[str]) -> list[int]:
    """IDs for the slugs, in the admin's tenant only (422 for any unknown slug)."""
    unique = sorted(set(slugs))
    if not unique:
        return []
    rows = conn.execute(_GROUPS_BY_SLUG, {"t": tenant_id, "slugs": unique}).all()
    if len(rows) != len(unique):
        raise InvalidChangeError("One or more groups do not exist in your organisation.")
    return sorted(int(r.id) for r in rows)


def _slugs(conn: Connection, tenant_id: int, ids: Sequence[int]) -> list[str]:
    rows = conn.execute(_SLUGS_BY_ID, {"t": tenant_id, "ids": list(ids)})
    return sorted(r.slug for r in rows)


def _access_ids(
    conn: Connection, tenant_id: int, visibility: Visibility, slugs: Sequence[str]
) -> list[int]:
    if visibility == "tenant" and slugs:
        raise InvalidChangeError("A tenant-wide document cannot also name groups.")
    if visibility == "groups" and not slugs:
        raise InvalidChangeError("Choose at least one group, or make the document tenant-wide.")
    return group_ids(conn, tenant_id, slugs)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-")


def create_group(
    engine: Engine, admin: Principal, name: str, kind: GroupKind, request_id: str | None
) -> tuple[int, str]:
    slug = slugify(name)
    if not slug:
        raise InvalidChangeError("The group name needs at least one letter or digit.")
    try:
        with engine.begin() as conn:
            group_id = int(
                conn.execute(
                    text(
                        "INSERT INTO groups (tenant_id, slug, name, kind) "
                        "VALUES (:t, :s, :n, :k) RETURNING id"
                    ),
                    {"t": admin.tenant_id, "s": slug, "n": name, "k": kind},
                ).scalar_one()
            )
            record_admin_event(
                conn,
                event_type="admin.group_change",
                tenant_id=admin.tenant_id,
                user_id=admin.user_id,
                request_id=request_id,
                details={"action": "create", "group_id": group_id, "slug": slug, "kind": kind},
            )
    except IntegrityError as exc:
        raise ConflictError("A group with this name already exists.") from exc
    return group_id, slug


# ---- documents ----------------------------------------------------------------------------------

_DOC = text(
    """
    SELECT d.id, d.title, d.external_id, d.acl_set_id, a.visibility, a.group_ids
    FROM documents d
    JOIN acl_sets a ON a.id = d.acl_set_id AND a.tenant_id = d.tenant_id
    WHERE d.id = :id AND d.tenant_id = :t
    """
)
_DOC_FOR_UPDATE = text(
    """
    SELECT d.id, d.title, d.external_id, d.acl_set_id, a.visibility, a.group_ids
    FROM documents d
    JOIN acl_sets a ON a.id = d.acl_set_id AND a.tenant_id = d.tenant_id
    WHERE d.id = :id AND d.tenant_id = :t
    FOR UPDATE OF d
    """
)


def _document(conn: Connection, tenant_id: int, document_id: UUID, *, lock: bool) -> Any:
    query = _DOC_FOR_UPDATE if lock else _DOC
    row = conn.execute(query, {"id": document_id, "t": tenant_id}).first()
    if row is None:
        raise NotFoundError("Document not found.")
    return row


@dataclass(frozen=True)
class AccessChange:
    document_id: UUID
    title: str
    visibility: Visibility
    group_slugs: list[str]
    impact: Impact
    audit_id: int | None  # None when nothing changed


def preview_document_access(
    conn: Connection,
    tenant_id: int,
    document_id: UUID,
    visibility: Visibility,
    slugs: Sequence[str],
) -> Impact:
    _document(conn, tenant_id, document_id, lock=False)
    ids = _access_ids(conn, tenant_id, visibility, slugs)
    before = load_state(conn, tenant_id)
    return compare(before, before.with_document_access(document_id, visibility, ids))


def change_document_access(
    engine: Engine,
    admin: Principal,
    document_id: UUID,
    visibility: Visibility,
    slugs: Sequence[str],
    request_id: str | None,
) -> AccessChange:
    with engine.begin() as conn:
        doc = _document(conn, admin.tenant_id, document_id, lock=True)
        ids = _access_ids(conn, admin.tenant_id, visibility, slugs)
        before = load_state(conn, admin.tenant_id)
        impact = compare(before, before.with_document_access(document_id, visibility, ids))
        new_acl = acl_set_id(conn, admin.tenant_id, visibility, ids)
        new_slugs = _slugs(conn, admin.tenant_id, ids)
        if new_acl == doc.acl_set_id:
            return AccessChange(doc.id, doc.title, visibility, new_slugs, impact, None)
        # The chunks' acl_set_id follows through the cascading foreign key.
        conn.execute(
            text(
                "UPDATE documents SET acl_set_id = :acl, updated_at = now() "
                "WHERE id = :id AND tenant_id = :t"
            ),
            {"acl": new_acl, "id": document_id, "t": admin.tenant_id},
        )
        audit_id = record_admin_event(
            conn,
            event_type="admin.document_access_change",
            tenant_id=admin.tenant_id,
            user_id=admin.user_id,
            request_id=request_id,
            details={
                "document_id": str(doc.id),
                "title": doc.title,
                "before": {
                    "visibility": doc.visibility,
                    "groups": _slugs(conn, admin.tenant_id, list(doc.group_ids)),
                },
                "after": {"visibility": visibility, "groups": new_slugs},
                **impact.summary(),
            },
        )
    return AccessChange(doc.id, doc.title, visibility, new_slugs, impact, audit_id)


def delete_document(
    engine: Engine, admin: Principal, document_id: UUID, request_id: str | None
) -> int:
    """Delete a document and (by cascade) its chunks. Its audit rows stay, with the title
    copied into the delete event."""
    with engine.begin() as conn:
        doc = _document(conn, admin.tenant_id, document_id, lock=True)
        before = load_state(conn, admin.tenant_id)
        impact = compare(before, before.without_document(document_id))
        chunks = next((d.chunks for d in before.documents if d.id == document_id), 0)
        conn.execute(
            text("DELETE FROM documents WHERE id = :id AND tenant_id = :t"),
            {"id": document_id, "t": admin.tenant_id},
        )
        return record_admin_event(
            conn,
            event_type="admin.document_delete",
            tenant_id=admin.tenant_id,
            user_id=admin.user_id,
            request_id=request_id,
            details={
                "document_id": str(doc.id),
                "title": doc.title,
                "external_id": doc.external_id,
                "chunk_count": chunks,
                "readers": len(impact.users_losing),
            },
        )


# ---- users --------------------------------------------------------------------------------------

_USER = text("SELECT id, email, role, is_active FROM users WHERE id = :id AND tenant_id = :t")
_USER_FOR_UPDATE = text(
    "SELECT id, email, role, is_active FROM users WHERE id = :id AND tenant_id = :t FOR UPDATE"
)


def _user(conn: Connection, tenant_id: int, user_id: int, *, lock: bool) -> Any:
    row = conn.execute(_USER_FOR_UPDATE if lock else _USER, {"id": user_id, "t": tenant_id}).first()
    if row is None:
        raise NotFoundError("User not found.")
    return row


def _set_groups(conn: Connection, tenant_id: int, user_id: int, ids: Sequence[int]) -> None:
    conn.execute(
        text(
            "DELETE FROM user_groups WHERE tenant_id = :t AND user_id = :u "
            "AND NOT (group_id = ANY(CAST(:ids AS bigint[])))"
        ),
        {"t": tenant_id, "u": user_id, "ids": list(ids)},
    )
    conn.execute(
        text(
            "INSERT INTO user_groups (tenant_id, user_id, group_id) "
            "SELECT :t, :u, g FROM unnest(CAST(:ids AS bigint[])) AS g "
            "ON CONFLICT DO NOTHING"
        ),
        {"t": tenant_id, "u": user_id, "ids": list(ids)},
    )


def create_user(
    engine: Engine,
    admin: Principal,
    *,
    email: str,
    name: str,
    password: str,
    role: Role,
    group_slugs: Sequence[str],
    request_id: str | None,
) -> int:
    password_hash = hash_password(password)  # slow on purpose: outside the transaction
    try:
        with engine.begin() as conn:
            ids = group_ids(conn, admin.tenant_id, group_slugs)
            user_id = int(
                conn.execute(
                    text(
                        "INSERT INTO users (tenant_id, email, name, password_hash, role) "
                        "VALUES (:t, :e, :n, :h, :r) RETURNING id"
                    ),
                    {"t": admin.tenant_id, "e": email, "n": name, "h": password_hash, "r": role},
                ).scalar_one()
            )
            _set_groups(conn, admin.tenant_id, user_id, ids)
            record_admin_event(
                conn,
                event_type="admin.user_change",
                tenant_id=admin.tenant_id,
                user_id=admin.user_id,
                request_id=request_id,
                details={
                    "action": "create",
                    "target_user_id": user_id,
                    "role": role,
                    "groups": sorted(set(group_slugs)),
                },
            )
    except IntegrityError as exc:
        # Emails are unique across tenants; the message does not say where it is used.
        raise ConflictError("This email address is already in use.") from exc
    return user_id


@dataclass(frozen=True)
class UserChange:
    impact: Impact
    audit_id: int | None


def preview_user_change(
    conn: Connection,
    tenant_id: int,
    user_id: int,
    *,
    group_slugs: Sequence[str] | None,
    is_active: bool | None,
) -> Impact:
    _user(conn, tenant_id, user_id, lock=False)
    ids = None if group_slugs is None else group_ids(conn, tenant_id, group_slugs)
    before = load_state(conn, tenant_id)
    return compare(before, before.with_user(user_id, group_ids=ids, is_active=is_active))


def update_user(
    engine: Engine,
    admin: Principal,
    user_id: int,
    *,
    role: Role | None,
    group_slugs: Sequence[str] | None,
    is_active: bool | None,
    request_id: str | None,
) -> UserChange:
    if user_id == admin.user_id and (
        (role is not None and role != admin.role) or is_active is False
    ):
        raise ConflictError("You cannot change your own role or deactivate yourself.")
    with engine.begin() as conn:
        user = _user(conn, admin.tenant_id, user_id, lock=True)
        ids = None if group_slugs is None else group_ids(conn, admin.tenant_id, group_slugs)
        before = load_state(conn, admin.tenant_id)
        impact = compare(before, before.with_user(user_id, group_ids=ids, is_active=is_active))
        old_groups = next(u.group_ids for u in before.users if u.id == user_id)
        changes: dict[str, object] = {}
        if role is not None and role != user.role:
            conn.execute(
                text("UPDATE users SET role = :r WHERE id = :id AND tenant_id = :t"),
                {"r": role, "id": user_id, "t": admin.tenant_id},
            )
            changes["role"] = [user.role, role]
        if ids is not None and frozenset(ids) != old_groups:
            _set_groups(conn, admin.tenant_id, user_id, ids)
            old = set(_slugs(conn, admin.tenant_id, list(old_groups)))
            new = set(_slugs(conn, admin.tenant_id, ids))
            changes["groups"] = {"added": sorted(new - old), "removed": sorted(old - new)}
        if is_active is not None and is_active != user.is_active:
            conn.execute(
                text("UPDATE users SET is_active = :a WHERE id = :id AND tenant_id = :t"),
                {"a": is_active, "id": user_id, "t": admin.tenant_id},
            )
            if not is_active:
                # Belt and braces: an inactive user's sessions already fail to load.
                conn.execute(
                    text(
                        "UPDATE sessions SET revoked_at = now() "
                        "WHERE user_id = :id AND revoked_at IS NULL"
                    ),
                    {"id": user_id},
                )
            changes["is_active"] = [user.is_active, is_active]
        if not changes:
            return UserChange(impact, None)
        audit_id = record_admin_event(
            conn,
            event_type="admin.user_change",
            tenant_id=admin.tenant_id,
            user_id=admin.user_id,
            request_id=request_id,
            details={
                "action": "update",
                "target_user_id": user_id,
                "changes": changes,
                **impact.summary(),
            },
        )
    return UserChange(impact, audit_id)
