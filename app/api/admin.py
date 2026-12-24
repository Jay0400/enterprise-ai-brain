"""Tenant administration (admin role only; CSRF on every change via `get_current_user`).

- Users: `GET /api/admin/users` (cursor pages), `POST /api/admin/users`,
  `PATCH /api/admin/users/{id}`
- Groups: `GET /api/admin/groups` (cursor pages), `POST /api/admin/groups`
- Documents: `PATCH /api/admin/documents/{id}/access`, `DELETE /api/admin/documents/{id}`
  (the listing and uploads live in documents.py)
- `POST /api/admin/acl/preview`: the Blast-Radius Simulator. A dry run of a document access
  change or a user change: who would gain or lose which documents, and how many chunks. It
  writes nothing (not even an audit row: it changes nothing).

Every change writes its audit row in the same transaction. Request bodies carry slugs and
fields only (`extra="forbid"`): never a tenant id.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import text

from app.admin.blast_radius import DocRef, Impact, UserImpact
from app.admin.service import (
    change_document_access,
    create_group,
    create_user,
    delete_document,
    preview_document_access,
    preview_user_change,
    update_user,
)
from app.api.pagination import BIGINT_MAX, decode_cursor, encode_cursor
from app.auth.deps import get_engine, require_role
from app.auth.principal import Principal, Role

router = APIRouter(prefix="/api/admin", tags=["admin"])

AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]
Slugs = Annotated[list[Slug], Field(max_length=20)]
Limit = Annotated[int, Query(ge=1, le=200)]
Cursor = Annotated[str | None, Query(max_length=512)]


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- blast radius output --------------------------------------------------------------------


class DocRefOut(BaseModel):
    id: UUID
    title: str
    chunks: int


class UserImpactOut(BaseModel):
    id: int
    name: str
    email: str
    documents: list[DocRefOut]
    chunks: int


class ImpactOut(BaseModel):
    users_gaining: list[UserImpactOut]
    users_losing: list[UserImpactOut]
    documents_unlocked: list[DocRefOut]
    documents_revoked: list[DocRefOut]
    chunks_unlocked: int
    chunks_revoked: int
    unchanged: bool


def _doc(ref: DocRef) -> DocRefOut:
    return DocRefOut(id=ref.id, title=ref.title, chunks=ref.chunks)


def _user_impact(u: UserImpact) -> UserImpactOut:
    return UserImpactOut(
        id=u.id,
        name=u.name,
        email=u.email,
        documents=[_doc(d) for d in u.documents],
        chunks=u.chunks,
    )


def impact_out(impact: Impact) -> ImpactOut:
    return ImpactOut(
        users_gaining=[_user_impact(u) for u in impact.users_gaining],
        users_losing=[_user_impact(u) for u in impact.users_losing],
        documents_unlocked=[_doc(d) for d in impact.documents_unlocked],
        documents_revoked=[_doc(d) for d in impact.documents_revoked],
        chunks_unlocked=impact.chunks_unlocked,
        chunks_revoked=impact.chunks_revoked,
        unchanged=impact.unchanged,
    )


# ---- users ------------------------------------------------------------------------------------


class GroupRefOut(BaseModel):
    slug: str
    name: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: Role
    is_active: bool
    created_at: datetime
    groups: list[GroupRefOut]


class UserList(BaseModel):
    users: list[UserOut]
    next_cursor: str | None


_USERS = text(
    """
    SELECT u.id, u.email, u.name, u.role, u.is_active, u.created_at,
           COALESCE(
               (SELECT json_agg(json_build_object('slug', g.slug, 'name', g.name) ORDER BY g.name)
                FROM user_groups ug
                JOIN groups g ON g.id = ug.group_id AND g.tenant_id = ug.tenant_id
                WHERE ug.user_id = u.id AND ug.tenant_id = u.tenant_id),
               '[]'::json
           ) AS groups
    FROM users u
    WHERE u.tenant_id = :t AND u.id > :after
    ORDER BY u.id
    LIMIT :limit
    """
)


@router.get("/users", response_model=UserList)
def list_users(
    admin: AdminUser,
    request: Request,
    response: Response,
    limit: Limit = 100,
    cursor: Cursor = None,
) -> UserList:
    response.headers["Cache-Control"] = "no-store"
    after = decode_cursor(cursor, int)[0] if cursor else 0
    with get_engine(request).connect() as conn:
        rows = conn.execute(_USERS, {"t": admin.tenant_id, "after": after, "limit": limit + 1})
        users = [
            UserOut(
                id=r.id,
                email=r.email,
                name=r.name,
                role=r.role,
                is_active=r.is_active,
                created_at=r.created_at,
                groups=r.groups,
            )
            for r in rows
        ]
    page = users[:limit]
    return UserList(
        users=page, next_cursor=encode_cursor(page[-1].id) if len(users) > limit else None
    )


Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class UserCreate(_Strict):
    email: Email
    name: Name
    password: str = Field(min_length=12, max_length=128)
    role: Role
    groups: Slugs = Field(default_factory=list)


class Created(BaseModel):
    id: int
    audit_id: int | None = None


@router.post("/users", status_code=201, response_model=Created)
def add_user(admin: AdminUser, body: UserCreate, request: Request) -> Created:
    user_id = create_user(
        get_engine(request),
        admin,
        email=body.email,
        name=body.name,
        password=body.password,
        role=body.role,
        group_slugs=body.groups,
        request_id=_request_id(request),
    )
    return Created(id=user_id)


class UserPatch(_Strict):
    role: Role | None = None
    groups: Slugs | None = None
    is_active: bool | None = None


class ChangeOut(BaseModel):
    audit_id: int | None  # null when nothing changed
    impact: ImpactOut


@router.patch("/users/{user_id}", response_model=ChangeOut)
def patch_user(
    admin: AdminUser,
    user_id: Annotated[int, Path(ge=1, le=BIGINT_MAX)],
    body: UserPatch,
    request: Request,
) -> ChangeOut:
    change = update_user(
        get_engine(request),
        admin,
        user_id,
        role=body.role,
        group_slugs=body.groups,
        is_active=body.is_active,
        request_id=_request_id(request),
    )
    return ChangeOut(audit_id=change.audit_id, impact=impact_out(change.impact))


# ---- groups -----------------------------------------------------------------------------------


class GroupOut(BaseModel):
    id: int
    slug: str
    name: str
    kind: Literal["department", "project"]
    members: int
    documents: int  # documents whose ACL set names this group


class GroupList(BaseModel):
    groups: list[GroupOut]
    next_cursor: str | None


_GROUPS = text(
    """
    SELECT g.id, g.slug, g.name, g.kind,
           (SELECT count(*) FROM user_groups ug
            WHERE ug.group_id = g.id AND ug.tenant_id = g.tenant_id) AS members,
           (SELECT count(*) FROM documents d
            JOIN acl_sets a ON a.id = d.acl_set_id AND a.tenant_id = d.tenant_id
            WHERE d.tenant_id = g.tenant_id AND g.id = ANY(a.group_ids)) AS documents
    FROM groups g
    WHERE g.tenant_id = :t AND g.id > :after
    ORDER BY g.id
    LIMIT :limit
    """
)


@router.get("/groups", response_model=GroupList)
def list_groups(
    admin: AdminUser,
    request: Request,
    response: Response,
    limit: Limit = 100,
    cursor: Cursor = None,
) -> GroupList:
    response.headers["Cache-Control"] = "no-store"
    after = decode_cursor(cursor, int)[0] if cursor else 0
    with get_engine(request).connect() as conn:
        rows = conn.execute(_GROUPS, {"t": admin.tenant_id, "after": after, "limit": limit + 1})
        groups = [
            GroupOut(
                id=r.id,
                slug=r.slug,
                name=r.name,
                kind=r.kind,
                members=r.members,
                documents=r.documents,
            )
            for r in rows
        ]
    page = groups[:limit]
    return GroupList(
        groups=page, next_cursor=encode_cursor(page[-1].id) if len(groups) > limit else None
    )


class GroupCreate(_Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    kind: Literal["department", "project"]


class GroupCreated(BaseModel):
    id: int
    slug: str


@router.post("/groups", status_code=201, response_model=GroupCreated)
def add_group(admin: AdminUser, body: GroupCreate, request: Request) -> GroupCreated:
    group_id, slug = create_group(
        get_engine(request), admin, body.name, body.kind, _request_id(request)
    )
    return GroupCreated(id=group_id, slug=slug)


# ---- documents --------------------------------------------------------------------------------


class AccessPatch(_Strict):
    visibility: Literal["tenant", "groups"]
    groups: Slugs = Field(default_factory=list)


class AccessChangeOut(ChangeOut):
    document_id: UUID
    visibility: Literal["tenant", "groups"]
    groups: list[str]


@router.patch("/documents/{document_id}/access", response_model=AccessChangeOut)
def patch_document_access(
    admin: AdminUser, document_id: UUID, body: AccessPatch, request: Request
) -> AccessChangeOut:
    change = change_document_access(
        get_engine(request),
        admin,
        document_id,
        body.visibility,
        body.groups,
        _request_id(request),
    )
    return AccessChangeOut(
        audit_id=change.audit_id,
        impact=impact_out(change.impact),
        document_id=change.document_id,
        visibility=change.visibility,
        groups=change.group_slugs,
    )


@router.delete("/documents/{document_id}", status_code=204)
def remove_document(admin: AdminUser, document_id: UUID, request: Request) -> Response:
    delete_document(get_engine(request), admin, document_id, _request_id(request))
    return Response(status_code=204)


# ---- blast-radius preview ---------------------------------------------------------------------


class DocumentAccessPreview(AccessPatch):
    change: Literal["document_access"]
    document_id: UUID


class UserPreview(_Strict):
    change: Literal["user"]
    user_id: Annotated[int, Field(ge=1, le=BIGINT_MAX)]
    groups: Slugs | None = None
    is_active: bool | None = None


Preview = Annotated[DocumentAccessPreview | UserPreview, Field(discriminator="change")]


@router.post("/acl/preview", response_model=ImpactOut)
def preview(admin: AdminUser, body: Preview, request: Request, response: Response) -> ImpactOut:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        if isinstance(body, DocumentAccessPreview):
            impact = preview_document_access(
                conn, admin.tenant_id, body.document_id, body.visibility, body.groups
            )
        else:
            impact = preview_user_change(
                conn,
                admin.tenant_id,
                body.user_id,
                group_slugs=body.groups,
                is_active=body.is_active,
            )
    return impact_out(impact)
