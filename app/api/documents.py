"""Document listings and uploads.

- `GET /api/documents`: the documents the caller can read (any role), filtered by `access.py`.
- `GET /api/admin/documents`: every document in the admin's tenant with its access settings and
  chunk count. Metadata only: admins get no read bypass for content.
- `POST /api/admin/documents`: upload one file (admin, CSRF-checked by `get_current_user`).
  The file is the raw request body; its name and access settings are query parameters. This
  avoids a multipart parser dependency, and lets the 5 MB cap apply while the body streams in.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, text
from starlette.concurrency import run_in_threadpool

from app.api.pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.auth.deps import CurrentUser, get_engine, require_role
from app.auth.principal import Principal
from app.ingest.parsing import MAX_BYTES, UnsupportedFileError, UploadTooLargeError
from app.ingest.pipeline import ingest_upload
from app.llm.provider import EmbeddingProvider
from app.retrieval.access import allowed_acl_set_ids, tenant_chunk_counts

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


class AdminDocumentOut(DocumentOut):
    chunk_count: int
    ingested_at: datetime | None


class AdminDocumentList(BaseModel):
    documents: list[AdminDocumentOut]
    next_cursor: str | None  # pass as ?cursor= for the next page; null on the last page


AdminUser = Annotated[Principal, Depends(require_role("admin"))]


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
    {limit}
"""


def _list(
    conn: Connection,
    principal: Principal,
    *,
    only_readable: bool,
    after: tuple[str, str] | None = None,
    limit: int | None = None,
) -> DocumentList:
    params: dict[str, object] = {"tenant_id": principal.tenant_id}
    extra = ""
    if only_readable:
        params["allowed"] = allowed_acl_set_ids(conn, principal)
        extra = "AND d.acl_set_id = ANY(CAST(:allowed AS bigint[]))"
    if after is not None:  # keyset: the page starts after the cursor's (title, id)
        params["after_title"], params["after_id"] = after
        extra += " AND (d.title, d.id) > (CAST(:after_title AS text), CAST(:after_id AS uuid))"
    if limit is not None:
        params["limit"] = limit
    sql = _DOCUMENTS.format(extra=extra, limit="LIMIT :limit" if limit is not None else "")
    rows = conn.execute(text(sql), params)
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


@router.get("/admin/documents", response_model=AdminDocumentList)
def all_tenant_documents(
    principal: AdminUser,
    request: Request,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> AdminDocumentList:
    """Every document in the admin's tenant, by title, a page at a time (keyset cursor)."""
    response.headers["Cache-Control"] = "no-store"
    after: tuple[str, str] | None = None
    if cursor is not None:
        title, raw_id = decode_cursor(cursor, str, str)
        try:
            after = (title, str(UUID(raw_id)))
        except ValueError as exc:
            raise InvalidCursorError from exc
    with get_engine(request).connect() as conn:
        listing = _list(conn, principal, only_readable=False, after=after, limit=limit + 1)
        counts = tenant_chunk_counts(conn, principal.tenant_id)
        ingested: dict[UUID, datetime | None] = {
            r.id: r.ingested_at
            for r in conn.execute(
                text("SELECT id, ingested_at FROM documents WHERE tenant_id = :t"),
                {"t": principal.tenant_id},
            )
        }
    page = listing.documents[:limit]
    more = len(listing.documents) > limit
    return AdminDocumentList(
        documents=[
            AdminDocumentOut(
                **d.model_dump(), chunk_count=counts.get(d.id, 0), ingested_at=ingested.get(d.id)
            )
            for d in page
        ],
        next_cursor=encode_cursor(page[-1].title, str(page[-1].id)) if more else None,
    )


class UploadParams(BaseModel):
    # extra="forbid": a tenant_id, role or any unknown parameter is rejected with 422.
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255, pattern=r"^[^\x00-\x1f\x7f/\\]+$")
    visibility: Literal["tenant", "groups"]
    group: list[str] = Field(default_factory=list, max_length=20)
    title: str | None = Field(default=None, max_length=200)


class UploadOut(BaseModel):
    document_id: UUID
    title: str
    chunk_count: int
    embedding_model: str


async def _read_body(request: Request, limit: int) -> bytes:
    """The request body, refusing (413) as soon as it exceeds `limit` bytes."""
    if request.headers.get("content-type", "").lower().startswith("multipart/"):
        raise UnsupportedFileError("Send the file itself as the request body, not a form.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise UploadTooLargeError(f"Files are limited to {limit // (1024 * 1024)} MB.")
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > limit:
            raise UploadTooLargeError(f"Files are limited to {limit // (1024 * 1024)} MB.")
    return bytes(body)


@router.post("/admin/documents", status_code=201, response_model=UploadOut)
async def upload_document(
    principal: AdminUser,
    request: Request,
    params: Annotated[UploadParams, Query()],
) -> UploadOut:
    data = await _read_body(request, MAX_BYTES)
    embedder: EmbeddingProvider = request.app.state.providers.embeddings
    request_id = getattr(request.state, "request_id", None)
    # Parsing, embedding and the database work are blocking: run them off the event loop.
    result = await run_in_threadpool(
        lambda: ingest_upload(
            get_engine(request),
            embedder,
            principal,
            filename=params.filename,
            data=data,
            visibility=params.visibility,
            group_slugs=params.group,
            title=params.title,
            request_id=request_id if isinstance(request_id, str) else None,
        )
    )
    return UploadOut(
        document_id=result.document_id,
        title=result.title,
        chunk_count=result.chunk_count,
        embedding_model=result.embedding_model,
    )
