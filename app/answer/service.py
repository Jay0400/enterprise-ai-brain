"""One question, end to end: access scope → hybrid retrieval → answer → audit row.

- Retrieval goes through `app.retrieval.retriever`, so the access filter is inside the ranking
  SQL and the model can only ever see chunks the user may read.
- Two short-circuits skip the model: the user can read nothing (`no_access`), or retrieval found
  nothing (`no_candidates`).
- The database connection is closed before the model call, so a slow provider never holds one.
- Every question writes exactly one `query` audit row, including failures (`status=error`),
  and the response carries that row's id.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy import Engine

from app.answer.generate import AbstainReason, GeneratedAnswer, Status, generate_answer
from app.answer.highlight import highlight_spans
from app.audit.writer import record_query_event
from app.auth.principal import Principal
from app.core.logging import get_logger
from app.llm.provider import ChatProvider, EmbeddingProvider, LLMUnavailableError
from app.retrieval.access import principal_scope
from app.retrieval.fusion import DEFAULT_RRF_K
from app.retrieval.retriever import Hit, RetrievalResult, retrieve

logger = get_logger("app.answer.service")


@dataclass(frozen=True)
class CitedPassage:
    n: int  # the [n] shown in the answer
    hit: Hit
    highlights: list[tuple[int, int]]  # source offsets of the question's words


@dataclass
class QueryOutcome:
    status: Status
    answer: str | None
    citations: list[CitedPassage]
    abstain_reason: AbstainReason | None
    audit_id: int
    model: str | None
    retrieved: int  # chunks after fusion (top k)
    passages: int  # chunks the model saw
    excluded_by_access: int  # tenant-wide count, independent of the question (D15)
    rrf_k: int = DEFAULT_RRF_K
    timings_ms: dict[str, float] = field(default_factory=dict)
    hits: list[Hit] = field(default_factory=list)  # every retrieved chunk (for evaluation)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


def _audit_error(
    engine: Engine,
    principal: Principal,
    request_id: str | None,
    question: str,
    stage: str,
    exc: LLMUnavailableError,
    retrieval: RetrievalResult | None,
    timings: dict[str, float],
) -> None:
    with engine.begin() as conn:
        audit_id = record_query_event(
            conn,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            request_id=request_id,
            question=question,
            status="error",
            answer=None,
            retrieved_chunk_ids=[h.chunk_id for h in retrieval.hits] if retrieval else [],
            cited_chunk_ids=[],
            timings_ms=timings,
            prompt_tokens=None,
            completion_tokens=None,
            model=None,
            details={"stage": stage, "provider": exc.provider, "provider_status": exc.status},
        )
    logger.warning(
        "query_failed",
        stage=stage,
        provider=exc.provider,
        provider_status=exc.status,
        audit_id=audit_id,
    )


def answer_query(
    engine: Engine,
    chat: ChatProvider,
    embedder: EmbeddingProvider,
    principal: Principal,
    question: str,
    request_id: str | None,
) -> QueryOutcome:
    """Raises LLMUnavailableError (503) after recording the failure in the audit log."""
    total = time.perf_counter()
    question = question.replace("\x00", " ")  # Postgres text cannot hold NUL
    timings: dict[str, float] = {}

    retrieval: RetrievalResult | None = None
    try:
        with engine.connect() as conn:
            scope = principal_scope(conn, principal)
            retrieval = retrieve(conn, scope, question, embedder, mode="hybrid")
    except LLMUnavailableError as exc:  # query embedding failed
        timings["total"] = _ms(total)
        _audit_error(engine, principal, request_id, question, "embed", exc, None, timings)
        raise
    timings.update(retrieval.timings_ms)
    timings["retrieve"] = timings.pop("total")

    generated: GeneratedAnswer | None = None
    reason: AbstainReason | None = None
    if scope.is_empty:
        reason = "no_access"
    elif not retrieval.hits:
        reason = "no_candidates"
    else:
        try:
            generated = generate_answer(chat, question, retrieval.hits)
        except LLMUnavailableError as exc:
            timings["total"] = _ms(total)
            _audit_error(
                engine, principal, request_id, question, "generate", exc, retrieval, timings
            )
            raise
        timings["llm"] = generated.llm_ms
        reason = generated.abstain_reason
    timings["total"] = _ms(total)

    citations: list[CitedPassage] = []
    if generated is not None and generated.status == "answered":
        for n, index in enumerate(generated.cited, start=1):
            hit = retrieval.hits[index]
            citations.append(
                CitedPassage(n, hit, highlight_spans(hit.content, hit.char_start, question))
            )
    status: Status = generated.status if generated is not None else "insufficient_evidence"
    answer = generated.answer if generated is not None else None
    cited_documents = list(dict.fromkeys(str(c.hit.document_id) for c in citations))

    with engine.begin() as conn:
        audit_id = record_query_event(
            conn,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            request_id=request_id,
            question=question,
            status=status,
            answer=answer,
            retrieved_chunk_ids=[h.chunk_id for h in retrieval.hits],
            cited_chunk_ids=[c.hit.chunk_id for c in citations],
            timings_ms=timings,
            prompt_tokens=generated.prompt_tokens if generated else None,
            completion_tokens=generated.completion_tokens if generated else None,
            model=generated.model if generated else None,
            details={
                "abstain_reason": reason,
                "cited_document_ids": cited_documents,
                "passages": generated.passages if generated else 0,
                "attempts": generated.attempts if generated else 0,
                "dropped_citations": generated.dropped_citations if generated else 0,
                "excluded_by_access": retrieval.excluded_by_access,
                "mode": retrieval.mode,
            },
        )
    logger.info(
        "query_answered",
        status=status,
        abstain_reason=reason,
        retrieved=len(retrieval.hits),
        cited=len(citations),
        audit_id=audit_id,
        total_ms=timings["total"],
    )
    return QueryOutcome(
        status=status,
        answer=answer,
        citations=citations,
        abstain_reason=reason,
        audit_id=audit_id,
        model=generated.model if generated else None,
        retrieved=len(retrieval.hits),
        passages=generated.passages if generated else 0,
        excluded_by_access=retrieval.excluded_by_access,
        timings_ms=timings,
        hits=list(retrieval.hits),
        prompt_tokens=generated.prompt_tokens if generated else None,
        completion_tokens=generated.completion_tokens if generated else None,
    )
