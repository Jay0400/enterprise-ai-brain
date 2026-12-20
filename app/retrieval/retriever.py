"""BM25, vector and hybrid retrieval for one user, with per-step timings.

Every database read goes through `access.py`, which puts the access filter inside the ranking
SQL. The query is embedded only when the user can read something and the mode needs it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection

from app.llm.provider import EmbeddingProvider, embedding_model_id
from app.retrieval import access
from app.retrieval.access import AccessScope
from app.retrieval.fusion import DEFAULT_RRF_K, rrf

Mode = Literal["bm25", "vector", "hybrid"]
MODES: tuple[Mode, ...] = ("bm25", "vector", "hybrid")
DEFAULT_CANDIDATES = 50
DEFAULT_TOP_K = 10


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    document_id: UUID
    external_id: str | None
    title: str
    heading_path: str
    page: int | None
    char_start: int
    char_end: int
    content: str
    bm25_rank: int | None
    vector_rank: int | None
    rrf_score: float | None  # set in hybrid mode


@dataclass
class RetrievalResult:
    mode: Mode
    hits: list[Hit]
    allowed_acl_sets: int
    excluded_by_access: int  # tenant chunks removed by the access filter before ranking
    bm25_candidates: int = 0
    vector_candidates: int = 0
    timings_ms: dict[str, float] = field(default_factory=dict)


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


def retrieve(
    conn: Connection,
    scope: AccessScope,
    query: str,
    embedder: EmbeddingProvider,
    *,
    mode: Mode = "hybrid",
    candidates: int = DEFAULT_CANDIDATES,
    top_k: int = DEFAULT_TOP_K,
    rrf_k: int = DEFAULT_RRF_K,
) -> RetrievalResult:
    total = time.perf_counter()
    timings: dict[str, float] = {}

    started = time.perf_counter()
    excluded = access.excluded_chunk_count(conn, scope)
    timings["access"] = _ms(started)
    result = RetrievalResult(
        mode=mode,
        hits=[],
        allowed_acl_sets=len(scope.acl_set_ids),
        excluded_by_access=excluded,
        timings_ms=timings,
    )
    if scope.is_empty:
        timings["total"] = _ms(total)
        return result

    bm25_ids: list[int] = []
    vector_ids: list[int] = []
    if mode in ("bm25", "hybrid"):
        started = time.perf_counter()
        bm25_ids = [i for i, _ in access.bm25_candidates(conn, scope, query, candidates)]
        timings["bm25"] = _ms(started)
    if mode in ("vector", "hybrid") and access.clean_query(query) is not None:
        started = time.perf_counter()
        [embedding] = embedder.embed([query], "query")
        timings["embed"] = _ms(started)
        started = time.perf_counter()
        vector_ids = [
            i
            for i, _ in access.vector_candidates(
                conn, scope, embedding, embedding_model_id(embedder), candidates
            )
        ]
        timings["vector"] = _ms(started)
    result.bm25_candidates, result.vector_candidates = len(bm25_ids), len(vector_ids)

    started = time.perf_counter()
    # A single list through RRF keeps its own order, so one code path serves all three modes.
    lists: dict[str, list[int]] = {}
    if mode != "vector":
        lists["bm25"] = bm25_ids
    if mode != "bm25":
        lists["vector"] = vector_ids
    fused = rrf(lists, rrf_k)
    top = fused[:top_k]
    timings["fuse"] = _ms(started)

    started = time.perf_counter()
    rows = access.fetch_chunks(conn, scope, [f.id for f in top])
    timings["fetch"] = _ms(started)
    result.hits = [
        Hit(
            chunk_id=f.id,
            document_id=rows[f.id].document_id,
            external_id=rows[f.id].external_id,
            title=rows[f.id].title,
            heading_path=rows[f.id].heading_path,
            page=rows[f.id].page,
            char_start=rows[f.id].char_start,
            char_end=rows[f.id].char_end,
            content=rows[f.id].content,
            bm25_rank=f.ranks.get("bm25"),
            vector_rank=f.ranks.get("vector"),
            rrf_score=round(f.score, 6) if mode == "hybrid" else None,
        )
        for f in top
        if f.id in rows  # always true: the IDs came from the same scope
    ]
    timings["total"] = _ms(total)
    return result
