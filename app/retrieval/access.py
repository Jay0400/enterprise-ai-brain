"""The single place that decides what a principal may read, and the only reader of `chunks`.

A document (and each of its chunks) is readable when it is in the principal's tenant and its
ACL set is either tenant-wide or shares at least one group with the principal. There is no
role-based bypass: admins and auditors read exactly what their own groups allow.

Every query here that touches chunk content carries the access condition inside the SQL that
ranks it (filter before rank):

    WHERE c.tenant_id = :tenant_id AND c.acl_set_id = ANY(:allowed_acl_set_ids)

so a restricted chunk is never a candidate, never scored and never returned. An empty scope
returns nothing without querying. `tests/unit/test_architecture.py` fails the build if any other
module selects from `chunks`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection, text

from app.auth.principal import Principal

# Longest query text passed to the search engine (the API caps questions at 1000 characters).
MAX_QUERY_CHARS = 1000
_HAS_WORD = re.compile(r"\w")


@dataclass(frozen=True)
class AccessScope:
    """What one user may read: their tenant and the ACL sets their groups open."""

    tenant_id: int
    acl_set_ids: tuple[int, ...]

    @property
    def is_empty(self) -> bool:
        return not self.acl_set_ids


@dataclass(frozen=True)
class ChunkRow:
    id: int
    document_id: UUID
    external_id: str | None
    title: str
    heading_path: str
    page: int | None
    char_start: int
    char_end: int
    content: str


_ALLOWED_ACL_SETS = text(
    """
    SELECT id FROM acl_sets
    WHERE tenant_id = :tenant_id
      AND (visibility = 'tenant' OR group_ids && CAST(:group_ids AS bigint[]))
    ORDER BY id
    """
)


def scope_for(conn: Connection, tenant_id: int, group_ids: Sequence[int]) -> AccessScope:
    """The scope for a tenant and group list, loaded per request (never cached). Group IDs
    from another tenant open nothing: ACL sets only hold their own tenant's groups."""
    rows = conn.execute(_ALLOWED_ACL_SETS, {"tenant_id": tenant_id, "group_ids": list(group_ids)})
    return AccessScope(tenant_id=tenant_id, acl_set_ids=tuple(int(r.id) for r in rows))


def principal_scope(conn: Connection, principal: Principal) -> AccessScope:
    return scope_for(conn, principal.tenant_id, principal.group_ids)


def allowed_acl_set_ids(conn: Connection, principal: Principal) -> list[int]:
    """ACL sets this principal may read (used by the document listings)."""
    return list(principal_scope(conn, principal).acl_set_ids)


def _params(scope: AccessScope, **extra: object) -> dict[str, object]:
    return {"tenant_id": scope.tenant_id, "allowed": list(scope.acl_set_ids), **extra}


# `|||` (match disjunction) tokenizes the text with the field's own tokenizer: user input is
# never parsed as query syntax. Both fields' scores are summed by pg_search.
_BM25 = text(
    """
    SELECT c.id, pdb.score(c.id) AS score
    FROM chunks c
    WHERE (c.content ||| CAST(:query AS text) OR c.heading_path ||| CAST(:query AS text))
      AND c.tenant_id = :tenant_id AND c.acl_set_id = ANY(CAST(:allowed AS bigint[]))
    ORDER BY score DESC, c.id
    LIMIT :limit
    """
)

# Exact scan (no ANN index), so the access condition always applies before ordering.
_VECTOR = text(
    """
    SELECT c.id, c.embedding <=> CAST(:embedding AS vector) AS distance
    FROM chunks c
    WHERE c.tenant_id = :tenant_id AND c.acl_set_id = ANY(CAST(:allowed AS bigint[]))
      AND c.embedding_model = :model
    ORDER BY distance, c.id
    LIMIT :limit
    """
)

_FETCH = text(
    """
    SELECT c.id, c.document_id, d.external_id, d.title, c.heading_path, c.page,
           c.char_start, c.char_end, c.content
    FROM chunks c
    JOIN documents d ON d.id = c.document_id AND d.tenant_id = c.tenant_id
    WHERE c.tenant_id = :tenant_id AND c.acl_set_id = ANY(CAST(:allowed AS bigint[]))
      AND c.id = ANY(CAST(:ids AS bigint[]))
    """
)

# Query-independent on purpose: counting restricted chunks that *match the question* would let
# a user probe for the existence of restricted content one keyword at a time.
_EXCLUDED = text(
    """
    SELECT count(*) FROM chunks c
    WHERE c.tenant_id = :tenant_id AND NOT (c.acl_set_id = ANY(CAST(:allowed AS bigint[])))
    """
)

_TENANT_COUNTS = text(
    """
    SELECT c.document_id, count(*) AS n FROM chunks c
    WHERE c.tenant_id = :tenant_id
    GROUP BY c.document_id
    """
)


def clean_query(query: str) -> str | None:
    """Query text safe to hand to the search engine, or None when nothing is searchable.
    NUL bytes cannot be sent to Postgres; text with no word characters matches nothing."""
    cleaned = query.replace("\x00", " ")[:MAX_QUERY_CHARS]
    return cleaned if _HAS_WORD.search(cleaned) else None


def bm25_candidates(
    conn: Connection, scope: AccessScope, query: str, limit: int
) -> list[tuple[int, float]]:
    """(chunk_id, BM25 score), best first, from the scope's chunks only."""
    cleaned = clean_query(query)
    if scope.is_empty or cleaned is None or limit <= 0:
        return []
    rows = conn.execute(_BM25, _params(scope, query=cleaned, limit=limit))
    return [(int(r.id), float(r.score)) for r in rows]


def vector_literal(vector: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


def vector_candidates(
    conn: Connection, scope: AccessScope, embedding: Sequence[float], model: str, limit: int
) -> list[tuple[int, float]]:
    """(chunk_id, cosine distance), nearest first, from the scope's chunks embedded by `model`."""
    if scope.is_empty or limit <= 0:
        return []
    params = _params(scope, embedding=vector_literal(embedding), model=model, limit=limit)
    return [(int(r.id), float(r.distance)) for r in conn.execute(_VECTOR, params)]


def fetch_chunks(conn: Connection, scope: AccessScope, ids: Sequence[int]) -> dict[int, ChunkRow]:
    """Chunk text and source details for the given IDs, re-checked against the scope."""
    if scope.is_empty or not ids:
        return {}
    rows = conn.execute(_FETCH, _params(scope, ids=list(ids)))
    return {
        int(r.id): ChunkRow(
            id=int(r.id),
            document_id=r.document_id,
            external_id=r.external_id,
            title=r.title,
            heading_path=r.heading_path,
            page=r.page,
            char_start=r.char_start,
            char_end=r.char_end,
            content=r.content,
        )
        for r in rows
    }


def excluded_chunk_count(conn: Connection, scope: AccessScope) -> int:
    """How many of the tenant's chunks the access filter removes before any ranking."""
    params = _params(scope)
    return int(conn.execute(_EXCLUDED, params).scalar_one())


def tenant_chunk_counts(conn: Connection, tenant_id: int) -> dict[UUID, int]:
    """Chunk counts per document for the admin listing (counts only, no content)."""
    rows = conn.execute(_TENANT_COUNTS, {"tenant_id": tenant_id})
    return {r.document_id: int(r.n) for r in rows}
