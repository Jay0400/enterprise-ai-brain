"""`POST /api/query`: ask a question, get a cited answer or "not enough evidence".

Any signed-in role may ask; CSRF is checked by `get_current_user` (POST). The body holds the
question only (`extra="forbid"`), so a client cannot pass a tenant, group, user or mode: the
access scope always comes from the session's principal.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.answer.generate import AbstainReason
from app.answer.service import QueryOutcome, answer_query
from app.auth.deps import CurrentUser, get_engine
from app.llm.registry import Providers

router = APIRouter(prefix="/api", tags=["query"])

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class QueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question


class CitationOut(BaseModel):
    n: int
    chunk_id: int
    document_id: UUID
    title: str
    heading_path: str
    page: int | None
    char_start: int
    char_end: int
    text: str  # the exact passage: source[char_start:char_end]
    highlights: list[tuple[int, int]]  # source offsets of the question's words
    bm25_rank: int | None
    vector_rank: int | None
    rrf_score: float | None


class QueryOut(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    answer: str | None
    citations: list[CitationOut]
    abstain_reason: AbstainReason | None
    request_id: str | None
    audit_id: int
    model: str | None
    retrieved: int
    passages: int
    excluded_by_access: int
    rrf_k: int
    timings_ms: dict[str, float]


def _out(outcome: QueryOutcome, request_id: str | None) -> QueryOut:
    return QueryOut(
        status=outcome.status,
        answer=outcome.answer,
        citations=[
            CitationOut(
                n=c.n,
                chunk_id=c.hit.chunk_id,
                document_id=c.hit.document_id,
                title=c.hit.title,
                heading_path=c.hit.heading_path,
                page=c.hit.page,
                char_start=c.hit.char_start,
                char_end=c.hit.char_end,
                text=c.hit.content,
                highlights=c.highlights,
                bm25_rank=c.hit.bm25_rank,
                vector_rank=c.hit.vector_rank,
                rrf_score=c.hit.rrf_score,
            )
            for c in outcome.citations
        ],
        abstain_reason=outcome.abstain_reason,
        request_id=request_id,
        audit_id=outcome.audit_id,
        model=outcome.model,
        retrieved=outcome.retrieved,
        passages=outcome.passages,
        excluded_by_access=outcome.excluded_by_access,
        rrf_k=outcome.rrf_k,
        timings_ms=outcome.timings_ms,
    )


@router.post("/query", response_model=QueryOut)
def query(body: QueryIn, principal: CurrentUser, request: Request, response: Response) -> QueryOut:
    # A sync endpoint: FastAPI runs it in a worker thread, so the model call does not block
    # the event loop.
    response.headers["Cache-Control"] = "no-store"
    providers: Providers = request.app.state.providers
    request_id = getattr(request.state, "request_id", None)
    outcome = answer_query(
        get_engine(request),
        providers.chat,
        providers.embeddings,
        principal,
        body.question,
        request_id,
    )
    return _out(outcome, request_id)
