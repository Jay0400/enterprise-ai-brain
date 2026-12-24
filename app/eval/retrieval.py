"""Retrieval evaluation: recall@k and MRR for BM25-only, vector-only and hybrid retrieval.

Usage:
    uv run python -m app.eval.retrieval --questions eval/questions.jsonl [--k 10] [--rrf-k 60]

Each question is run as its `asked_as` user, through the same access-filtered retrievers the API
uses (in-process; no debug endpoint). Scores are document-level: a gold document counts as
found when any of its chunks is in the top k chunks. Abstain questions have no gold documents
and are skipped here (they are scored end to end in T14).

Before running, every question is checked: the user exists, each gold document exists in the
user's tenant, and the user may read it. A question that fails a check stops the run, because
its score would be meaningless.

Results are written to `eval/results/retrieval-<UTC time>.json` with the git commit, corpus
version, embedding model and every miss.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import Connection, Engine, text

from app.core.config import ConfigError, load_settings
from app.core.db import create_db_engine
from app.core.logging import configure_logging, get_logger
from app.eval.corpus import CORPUS_DIR, load_manifest
from app.eval.providers import EvalEmbeddings
from app.llm.provider import EmbeddingProvider, embedding_model_id
from app.llm.registry import build_embeddings
from app.retrieval.access import AccessScope, scope_for
from app.retrieval.fusion import DEFAULT_RRF_K
from app.retrieval.retriever import DEFAULT_CANDIDATES, MODES, Mode, retrieve

logger = get_logger("app.eval.retrieval")
RESULTS_DIR = Path("eval/results")


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    question: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    asked_as: Annotated[str, StringConstraints(min_length=3, max_length=254)]
    type: Literal["answerable", "abstain"]
    gold_doc_ids: list[str] = Field(default_factory=list)
    expected_answer: str = ""
    written_by: str = ""


class QuestionFileError(ValueError):
    pass


def load_questions(path: Path) -> list[Question]:
    questions: list[Question] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            questions.append(Question.model_validate_json(line))
        except ValidationError as exc:
            raise QuestionFileError(
                f"{path}:{number}: invalid question ({exc.error_count()} errors)"
            ) from None
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        raise QuestionFileError(f"{path}: duplicate question ids")
    for q in questions:
        if q.type == "answerable" and not q.gold_doc_ids:
            raise QuestionFileError(f"{q.id}: answerable questions need gold_doc_ids")
    return questions


def recall_at_k(gold: Sequence[str], ranked_docs: Sequence[str], k: int) -> float:
    """Share of gold documents found in the first k ranked documents."""
    if not gold:
        raise ValueError("recall needs at least one gold document")
    top = set(ranked_docs[:k])
    return sum(1 for g in set(gold) if g in top) / len(set(gold))


def reciprocal_rank(gold: Sequence[str], ranked_docs: Sequence[str], k: int) -> float:
    for position, doc in enumerate(ranked_docs[:k], start=1):
        if doc in gold:
            return 1.0 / position
    return 0.0


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile (no interpolation), e.g. p=95."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


@dataclass(frozen=True)
class _User:
    tenant_id: int
    group_ids: tuple[int, ...]


_USER = text("SELECT id, tenant_id FROM users WHERE email = :email AND is_active")
_USER_GROUPS = text("SELECT group_id FROM user_groups WHERE user_id = :id AND tenant_id = :t")
_READABLE_GOLD = text(
    """
    SELECT d.external_id, d.acl_set_id = ANY(CAST(:allowed AS bigint[])) AS readable
    FROM documents d
    WHERE d.tenant_id = :tenant_id AND d.external_id = ANY(CAST(:gold AS text[]))
    """
)


def user_scope(conn: Connection, email: str) -> AccessScope:
    row = conn.execute(_USER, {"email": email.lower()}).first()
    if row is None:
        raise QuestionFileError(f"asked_as user {email!r} does not exist or is inactive")
    groups = [
        int(r.group_id) for r in conn.execute(_USER_GROUPS, {"id": row.id, "t": row.tenant_id})
    ]
    return scope_for(conn, int(row.tenant_id), groups)


def _check_gold(conn: Connection, q: Question, scope: AccessScope) -> None:
    rows = {
        r.external_id: r.readable
        for r in conn.execute(
            _READABLE_GOLD,
            {
                "tenant_id": scope.tenant_id,
                "allowed": list(scope.acl_set_ids),
                "gold": q.gold_doc_ids,
            },
        )
    }
    missing = sorted(set(q.gold_doc_ids) - set(rows))
    if missing:
        raise QuestionFileError(f"{q.id}: gold documents not in the user's tenant: {missing}")
    hidden = sorted(d for d, readable in rows.items() if not readable)
    if hidden:
        raise QuestionFileError(f"{q.id}: {q.asked_as} may not read gold documents {hidden}")


def _ranked_docs(external_ids: Sequence[str | None]) -> list[str]:
    seen: list[str] = []
    for doc in external_ids:
        if doc is not None and doc not in seen:
            seen.append(doc)
    return seen


def evaluate(
    engine: Engine,
    embedder: EmbeddingProvider,
    questions: Sequence[Question],
    *,
    k: int = 10,
    rrf_k: int = DEFAULT_RRF_K,
) -> dict[str, Any]:
    answerable = [q for q in questions if q.type == "answerable"]
    per_mode: dict[Mode, dict[str, Any]] = {
        m: {"recall": [], "rr": [], "latency_ms": [], "misses": []} for m in MODES
    }
    with engine.connect() as conn:
        scopes = {q.id: user_scope(conn, q.asked_as) for q in answerable}
        for q in answerable:
            _check_gold(conn, q, scopes[q.id])
        for q in answerable:
            for mode in MODES:
                result = retrieve(
                    conn,
                    scopes[q.id],
                    q.question,
                    embedder,
                    mode=mode,
                    candidates=max(DEFAULT_CANDIDATES, k),
                    top_k=k,
                    rrf_k=rrf_k,
                )
                docs = _ranked_docs([h.external_id for h in result.hits])
                recall = recall_at_k(q.gold_doc_ids, docs, k)
                stats = per_mode[mode]
                stats["recall"].append(recall)
                stats["rr"].append(reciprocal_rank(q.gold_doc_ids, docs, k))
                stats["latency_ms"].append(result.timings_ms.get("total", 0.0))
                if recall < 1.0:
                    stats["misses"].append(
                        {
                            "id": q.id,
                            "recall": round(recall, 4),
                            "missing": sorted(set(q.gold_doc_ids) - set(docs[:k])),
                            "retrieved": docs[:k],
                        }
                    )
    n = len(answerable)
    return {
        "k": k,
        "rrf_k": rrf_k,
        "questions": n,
        "skipped_abstain": len(questions) - n,
        "modes": {
            mode: {
                f"recall@{k}": round(sum(s["recall"]) / n, 4) if n else None,
                "mrr": round(sum(s["rr"]) / n, 4) if n else None,
                "latency_ms_p50": percentile(s["latency_ms"], 50),
                "latency_ms_p95": percentile(s["latency_ms"], 95),
                "misses": s["misses"],
            }
            for mode, s in per_mode.items()
        },
    }


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607 - git from PATH
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out.stdout.strip() or "unknown"


def write_report(
    report: dict[str, Any],
    *,
    questions_path: Path,
    corpus_version: str,
    embedding_model: str,
    out_dir: Path = RESULTS_DIR,
) -> Path:
    now = datetime.now(UTC)
    full = {
        "kind": "retrieval",
        "created_at": now.isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "corpus_version": corpus_version,
        "embedding_model": embedding_model,
        "questions_file": questions_path.as_posix(),
        **report,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"retrieval-{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(full, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retrieval evaluation (recall@k, MRR)")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--rrf-k", type=int, default=DEFAULT_RRF_K)
    args = parser.parse_args(argv)

    configure_logging("INFO")
    try:
        settings = load_settings()
        questions = load_questions(args.questions)
    except (ConfigError, QuestionFileError, OSError) as exc:
        logger.error("eval_setup_failed", detail=str(exc))
        return 1
    engine = create_db_engine(settings)
    raw_embedder, ollama = build_embeddings(settings)
    # Cached per question (vector and hybrid share one embedding) and retried on 429/503, so
    # latency figures for the later mode exclude the embedding call; T14 measures end to end.
    embedder = EvalEmbeddings(raw_embedder)
    started = time.perf_counter()
    try:
        report = evaluate(engine, embedder, questions, k=args.k, rrf_k=args.rrf_k)
        report["provider_retries"] = embedder.retries
        report["embedding_calls"] = embedder.calls
        path = write_report(
            report,
            questions_path=args.questions,
            corpus_version=load_manifest(CORPUS_DIR).version,
            embedding_model=embedding_model_id(embedder),
        )
    except QuestionFileError as exc:
        logger.error("eval_questions_invalid", detail=str(exc))
        return 1
    finally:
        embedder.close()
        if ollama is not None:
            ollama.close()
        engine.dispose()
    summary = {
        m: {key: v for key, v in s.items() if key != "misses"} for m, s in report["modes"].items()
    }
    logger.info(
        "eval_done",
        results=path.as_posix(),
        questions=report["questions"],
        seconds=round(time.perf_counter() - started, 1),
        summary=summary,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
