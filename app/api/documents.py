"""Document listings.

- `GET /api/documents`: the documents the caller can read (any role), filtered by `access.py`.
- `GET /api/admin/documents`: every document in the admin's tenant with its access settings.
  Metadata only: admins get no read bypass for content.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import Connection, text

from app.access import allowed_acl_set_ids
from app.auth.deps import CurrentUser, get_engine, require_role
from app.auth.principal import Principal

router = APIRouter(prefix="/api", tags=["documents"])


class GroupRefOut(BaseModel):
    slug: str
    name: str


class AccessOut(BaseModel):
    visibility: Literal["tenant", "groups"]
    groups: list[GroupRefOut]


class DocumentOut(BaseModel):
    id: UUID
    title: str
    filename: str
    mime_type: str
    size_bytes: int
    updated_at: datetime
    access: AccessOut


class DocumentList(BaseModel):
    documents: list[DocumentOut]


# Group names come from the same tenant as the ACL set (composite keys guarantee it; the
# tenant condition is repeated so this query can never mix tenants).
_DOCUMENTS = """
    SELECT d.id, d.title, d.filename, d.mime_type, d.size_bytes, d.updated_at,
           a.visibility,
           COALESCE(
               (SELECT json_agg(json_build_object('slug', g.slug, 'name', g.name) ORDER BY g.name)
                FROM groups g
                WHERE g.tenant_id = a.tenant_id AND g.id = ANY(a.group_ids)),
               '[]'::json
           ) AS groups
    FROM documents d
    JOIN acl_sets a ON a.id = d.acl_set_id AND a.tenant_id = d.tenant_id
    WHERE d.tenant_id = :tenant_id {extra}
    ORDER BY d.title, d.id
"""


def _list(conn: Connection, principal: Principal, *, only_readable: bool) -> DocumentList:
    params: dict[str, object] = {"tenant_id": principal.tenant_id}
    extra = ""
    if only_readable:
        params["allowed"] = allowed_acl_set_ids(conn, principal)
        extra = "AND d.acl_set_id = ANY(CAST(:allowed AS bigint[]))"
    rows = conn.execute(text(_DOCUMENTS.format(extra=extra)), params)
    return DocumentList(
        documents=[
            DocumentOut(
                id=r.id,
                title=r.title,
                filename=r.filename,
                mime_type=r.mime_type,
                size_bytes=r.size_bytes,
                updated_at=r.updated_at,
                access=AccessOut(visibility=r.visibility, groups=r.groups),
            )
            for r in rows
        ]
    )


@router.get("/documents", response_model=DocumentList)
def readable_documents(
    principal: CurrentUser, request: Request, response: Response
) -> DocumentList:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        return _list(conn, principal, only_readable=True)


@router.get("/admin/documents", response_model=DocumentList)
def all_tenant_documents(
    principal: Annotated[Principal, Depends(require_role("admin"))],
    request: Request,
    response: Response,
) -> DocumentList:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        return _list(conn, principal, only_readable=False)
