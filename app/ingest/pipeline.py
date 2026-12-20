"""Parse → chunk → embed → store, for admin uploads and the corpus bulk ingest.

Embedding is a network call, so it runs before the write transaction opens; the document row,
its chunks and the audit row are then written in one transaction. Any failure (embedding
included) leaves nothing behind.

The bulk ingest fills chunks for the documents the catalog step created. A document is skipped
when its `ingest_key` (file hash + chunker version + embedding model) already matches, so
re-running changes nothing, and an interrupted run resumes where it stopped.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from app.audit.writer import record_document_event
from app.auth.principal import Principal
from app.core.errors import AppError
from app.core.logging import get_logger
from app.db.catalog import acl_set_id
from app.eval.corpus import Manifest
from app.ingest.chunking import CHUNKER_VERSION, Chunk, chunk_pages, embedding_text
from app.ingest.parsing import MIME_TYPES, Kind, UnreadableFileError, parse_file
from app.llm.provider import EmbeddingProvider, LLMUnavailableError, embedding_model_id
from app.retrieval.access import vector_literal

logger = get_logger("app.ingest")

Visibility = Literal["tenant", "groups"]
MAX_TITLE_CHARS = 200
RATE_LIMIT_WAITS_S = (10.0, 20.0, 40.0, 60.0, 60.0, 60.0)


class DuplicateDocumentError(AppError):
    status_code = 409
    code = "duplicate_document"


class InvalidAccessError(AppError):
    status_code = 422
    code = "validation_error"


class IngestError(RuntimeError):
    """Bulk ingest cannot continue (for example, the catalog step has not run)."""


@dataclass(frozen=True)
class PreparedDocument:
    kind: Kind
    sha256: str
    size_bytes: int
    chunks: list[Chunk]
    first_heading: str | None


def prepare(filename: str, data: bytes) -> PreparedDocument:
    """Validate, parse and chunk a file. Raises 413/415/422 errors; touches no database."""
    parsed = parse_file(filename, data)
    chunks = chunk_pages(parsed.pages, markdown=parsed.kind == "md")
    if not chunks:
        raise UnreadableFileError("No text could be extracted from the file.")
    first = chunks[0].heading_path.split(" > ")[0] if chunks[0].heading_path else None
    return PreparedDocument(
        kind=parsed.kind,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        chunks=chunks,
        first_heading=first,
    )


def ingest_key(sha256: str, embedder: EmbeddingProvider) -> str:
    return f"{sha256}:{CHUNKER_VERSION}:{embedding_model_id(embedder)}"


def embed_chunks(
    embedder: EmbeddingProvider,
    title: str,
    chunks: Sequence[Chunk],
    *,
    sleep: Callable[[float], None] | None = None,
) -> list[list[float]]:
    """Embed every chunk. With `sleep`, HTTP 429 (rate limit) is retried after a growing wait
    (bulk ingest on a free tier); without it, the first failure is raised (uploads)."""
    texts = [embedding_text(title, c) for c in chunks]
    waits = RATE_LIMIT_WAITS_S if sleep is not None else ()
    for attempt in range(len(waits) + 1):
        try:
            return embedder.embed(texts, "document")
        except LLMUnavailableError as exc:
            if exc.status != 429 or attempt == len(waits) or sleep is None:
                raise
            logger.warning("embed_rate_limited", wait_s=waits[attempt], attempt=attempt + 1)
            sleep(waits[attempt])
    raise AssertionError("unreachable")  # pragma: no cover


_INSERT_CHUNK = text(
    """
    INSERT INTO chunks (document_id, tenant_id, acl_set_id, ordinal, content, heading_path, page,
                        char_start, char_end, embedding, embedding_model)
    VALUES (:document_id, :tenant_id, :acl_set_id, :ordinal, :content, :heading_path, :page,
            :char_start, :char_end, CAST(:embedding AS vector), :embedding_model)
    """
)


def _store_chunks(
    conn: Connection,
    *,
    document_id: UUID,
    tenant_id: int,
    acl: int,
    chunks: Sequence[Chunk],
    vectors: Sequence[Sequence[float]],
    model: str,
) -> None:
    if len(vectors) != len(chunks):
        raise IngestError("embedding count does not match chunk count")
    conn.execute(
        _INSERT_CHUNK,
        [
            {
                "document_id": document_id,
                "tenant_id": tenant_id,
                "acl_set_id": acl,
                "ordinal": c.ordinal,
                "content": c.content,
                "heading_path": c.heading_path,
                "page": c.page,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "embedding": vector_literal(v),
                "embedding_model": model,
            }
            for c, v in zip(chunks, vectors, strict=True)
        ],
    )


# ---- admin upload ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UploadResult:
    document_id: UUID
    title: str
    chunk_count: int
    embedding_model: str


_GROUPS_BY_SLUG = text(
    "SELECT id, slug FROM groups "
    "WHERE tenant_id = :tenant_id AND slug = ANY(CAST(:slugs AS text[]))"
)
_DUPLICATE = text("SELECT 1 FROM documents WHERE tenant_id = :tenant_id AND sha256 = :sha256")
_INSERT_DOCUMENT = text(
    """
    INSERT INTO documents (tenant_id, acl_set_id, title, filename, mime_type, sha256, size_bytes,
                           uploaded_by, ingest_key, ingested_at)
    VALUES (:tenant_id, :acl_set_id, :title, :filename, :mime_type, :sha256, :size_bytes,
            :uploaded_by, :ingest_key, now())
    RETURNING id
    """
)


def resolve_groups(
    conn: Connection, tenant_id: int, visibility: Visibility, slugs: Sequence[str]
) -> list[int]:
    """Group IDs for the slugs, in the caller's tenant only (422 for unknown slugs)."""
    unique = sorted(set(slugs))
    if visibility == "tenant":
        if unique:
            raise InvalidAccessError("A tenant-wide document cannot also name groups.")
        return []
    if not unique:
        raise InvalidAccessError("Choose at least one group, or make the document tenant-wide.")
    rows = conn.execute(_GROUPS_BY_SLUG, {"tenant_id": tenant_id, "slugs": unique}).all()
    if len(rows) != len(unique):
        raise InvalidAccessError("One or more groups do not exist in your organisation.")
    return sorted(int(r.id) for r in rows)


def _title(requested: str | None, prepared: PreparedDocument, filename: str) -> str:
    title = (requested or "").strip() or prepared.first_heading or PurePath(filename).stem
    return title[:MAX_TITLE_CHARS]


def ingest_upload(
    engine: Engine,
    embedder: EmbeddingProvider,
    principal: Principal,
    *,
    filename: str,
    data: bytes,
    visibility: Visibility,
    group_slugs: Sequence[str],
    title: str | None,
    request_id: str | None,
) -> UploadResult:
    prepared = prepare(filename, data)
    tenant_id = principal.tenant_id
    with engine.connect() as conn:
        group_ids = resolve_groups(conn, tenant_id, visibility, group_slugs)
        # Checked before embedding so a duplicate costs no provider quota; the UNIQUE
        # constraint below still catches a concurrent duplicate.
        if conn.execute(_DUPLICATE, {"tenant_id": tenant_id, "sha256": prepared.sha256}).first():
            raise DuplicateDocumentError("This file has already been uploaded.")
    doc_title = _title(title, prepared, filename)
    started = time.perf_counter()
    vectors = embed_chunks(embedder, doc_title, prepared.chunks)
    embed_ms = round((time.perf_counter() - started) * 1000, 1)
    model = embedding_model_id(embedder)

    try:
        with engine.begin() as conn:
            acl = acl_set_id(conn, tenant_id, visibility, group_ids)
            document_id: UUID = conn.execute(
                _INSERT_DOCUMENT,
                {
                    "tenant_id": tenant_id,
                    "acl_set_id": acl,
                    "title": doc_title,
                    "filename": PurePath(filename).name[:255],
                    "mime_type": MIME_TYPES[prepared.kind],
                    "sha256": prepared.sha256,
                    "size_bytes": prepared.size_bytes,
                    "uploaded_by": principal.user_id,
                    "ingest_key": ingest_key(prepared.sha256, embedder),
                },
            ).scalar_one()
            _store_chunks(
                conn,
                document_id=document_id,
                tenant_id=tenant_id,
                acl=acl,
                chunks=prepared.chunks,
                vectors=vectors,
                model=model,
            )
            record_document_event(
                conn,
                event_type="admin.document_upload",
                tenant_id=tenant_id,
                user_id=principal.user_id,
                request_id=request_id,
                details={
                    "document_id": str(document_id),
                    "title": doc_title,
                    "filename": PurePath(filename).name[:255],
                    "visibility": visibility,
                    "groups": sorted(set(group_slugs)),
                    "chunk_count": len(prepared.chunks),
                    "embedding_model": model,
                },
            )
    except IntegrityError as exc:
        if "documents_tenant_id_sha256_key" in str(exc.orig):
            raise DuplicateDocumentError("This file has already been uploaded.") from None
        raise
    logger.info(
        "document_uploaded",
        document_id=str(document_id),
        chunk_count=len(prepared.chunks),
        embed_ms=embed_ms,
    )
    return UploadResult(document_id, doc_title, len(prepared.chunks), model)


# ---- corpus bulk ingest ---------------------------------------------------------------------


@dataclass
class CorpusIngestResult:
    ingested: int = 0
    skipped: int = 0
    chunks_written: int = 0
    seconds: float = 0.0


_CATALOG_ROW = text(
    """
    SELECT d.id, d.tenant_id, d.acl_set_id, d.title, d.sha256, d.ingest_key
    FROM documents d JOIN tenants t ON t.id = d.tenant_id
    WHERE t.slug = :tenant AND d.external_id = :external_id
    """
)
_DELETE_CHUNKS = text("DELETE FROM chunks WHERE document_id = :id AND tenant_id = :tenant_id")
_MARK_INGESTED = text(
    "UPDATE documents SET ingest_key = :key, ingested_at = now() "
    "WHERE id = :id AND tenant_id = :tenant_id"
)


def ingest_corpus(
    engine: Engine,
    embedder: EmbeddingProvider,
    manifest: Manifest,
    corpus_dir: Path,
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> CorpusIngestResult:
    """Chunk and embed every catalogued corpus document; one transaction per document."""
    result = CorpusIngestResult()
    started = time.perf_counter()
    model = embedding_model_id(embedder)
    for doc in manifest.documents:
        with engine.connect() as conn:
            row = conn.execute(_CATALOG_ROW, {"tenant": doc.tenant, "external_id": doc.id}).first()
        if row is None:
            raise IngestError(f"{doc.id}: not in the catalog; run `app.db.manage catalog` first")
        data = (corpus_dir / doc.path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != row.sha256 or (doc.sha256 is not None and digest != doc.sha256):
            raise IngestError(f"{doc.id}: file does not match the catalog; re-run catalog")
        key = ingest_key(digest, embedder)
        if row.ingest_key == key:
            result.skipped += 1
            continue

        prepared = prepare(Path(doc.path).name, data)
        vectors = embed_chunks(embedder, row.title, prepared.chunks, sleep=sleep)
        with engine.begin() as conn:
            replaced = conn.execute(
                _DELETE_CHUNKS, {"id": row.id, "tenant_id": row.tenant_id}
            ).rowcount
            _store_chunks(
                conn,
                document_id=row.id,
                tenant_id=row.tenant_id,
                acl=row.acl_set_id,
                chunks=prepared.chunks,
                vectors=vectors,
                model=model,
            )
            conn.execute(_MARK_INGESTED, {"key": key, "id": row.id, "tenant_id": row.tenant_id})
            record_document_event(
                conn,
                event_type="ingest.document",
                tenant_id=row.tenant_id,
                user_id=None,
                request_id=None,
                details={
                    "document_id": str(row.id),
                    "external_id": doc.id,
                    "title": row.title,
                    "chunk_count": len(prepared.chunks),
                    "replaced_chunks": replaced,
                    "embedding_model": model,
                    "chunker": CHUNKER_VERSION,
                    "corpus_version": manifest.version,
                },
            )
        result.ingested += 1
        result.chunks_written += len(prepared.chunks)
        logger.info("document_ingested", external_id=doc.id, chunk_count=len(prepared.chunks))
    result.seconds = round(time.perf_counter() - started, 2)
    return result
