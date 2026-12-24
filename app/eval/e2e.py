"""T14: end-to-end latency, tokens and abstention benchmark.

    uv run python -m app.eval.e2e [--questions eval/questions.jsonl] [--runs 3]

Each question is asked as its `asked_as` user through the real answer service (the code path
of `POST /api/query`) with the configured providers, `--runs` times. Measured per question:
server-side step timings (`timings_ms`), prompt and completion tokens as reported by the
provider, the status, and the citations. Reported:

- latency p50/p95 of the total and of every step (access, bm25, embed, vector, fuse, fetch,
  retrieve, llm);
- tokens per question that reached the model (mean and p95);
- abstention: answerable questions that were answered, and abstain questions that abstained;
- grounding: answered answerable questions that cite at least one gold document;
- a number-match heuristic: for expected answers containing numbers, the share of answers that
  contain every one of those numbers. A heuristic, not a correctness score.

Provider errors (429/503) are retried with waits; questions that still fail are counted as
errors and excluded from the latency figures. Query embeddings are not cached here, so every
run pays the real embedding call. Writes `eval/results/e2e-<UTC>.json`.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import time
import uuid
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from sqlalchemy import Engine

from app.answer.service import QueryOutcome, answer_query
from app.core.config import load_settings
from app.core.db import create_db_engine
from app.core.logging import configure_logging, get_logger
from app.eval.corpus import CORPUS_DIR, load_manifest
from app.eval.leaks import principal_for
from app.eval.providers import RETRY_WAITS_S, RETRYABLE
from app.eval.retrieval import Question, load_questions, percentile
from app.llm.provider import ChatProvider, EmbeddingProvider, LLMUnavailableError
from app.llm.registry import build_providers

logger = get_logger("app.eval.e2e")
RESULTS_DIR = Path("eval/results")
STEPS = ("access", "bm25", "embed", "vector", "fuse", "fetch", "retrieve", "llm", "total")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_CITATION = re.compile(r"\[\d+\]")


def numbers(text: str) -> set[str]:
    """Numbers in a text, normalised ("1,250" and "1250" match; "4.5" stays "4.5")."""
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def number_match(expected: str, answer: str) -> bool | None:
    """None when the expected answer has no numbers (the heuristic does not apply)."""
    wanted = numbers(expected)
    if not wanted:
        return None
    return wanted <= numbers(_CITATION.sub(" ", answer))  # [n] markers are not numbers


def ask(
    engine: Engine,
    chat: ChatProvider,
    embedder: EmbeddingProvider,
    q: Question,
    principals: dict[str, Any],
    sleep: Callable[[float], None],
) -> tuple[QueryOutcome | None, int, int | None]:
    """(outcome or None, retries, last provider status)."""
    retries = 0
    status: int | None = None
    for attempt in range(len(RETRY_WAITS_S) + 1):
        try:
            outcome = answer_query(
                engine,
                chat,
                embedder,
                principals[q.asked_as],
                q.question,
                f"eval-e2e-{uuid.uuid4().hex[:12]}",
            )
            return outcome, retries, None
        except LLMUnavailableError as exc:
            status = exc.status
            if exc.status not in RETRYABLE or attempt == len(RETRY_WAITS_S):
                return None, retries, status
            retries += 1
            sleep(RETRY_WAITS_S[attempt])
    return None, retries, status


def run(
    engine: Engine,
    chat: ChatProvider,
    embedder: EmbeddingProvider,
    questions: Sequence[Question],
    runs: int,
    sleep: Callable[[float], None] = time.sleep,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    principals = {email: principal_for(engine, email) for email in {q.asked_as for q in questions}}
    rows: list[dict[str, Any]] = []
    for r in range(1, runs + 1):
        for q in questions:
            outcome, retries, status = ask(engine, chat, embedder, q, principals, sleep)
            row: dict[str, Any] = {"run": r, "id": q.id, "type": q.type, "retries": retries}
            if outcome is None:
                row |= {"error": True, "provider_status": status}
            else:
                cited_docs = {h.external_id for h in (c.hit for c in outcome.citations)}
                row |= {
                    "error": False,
                    "status": outcome.status,
                    "abstain_reason": outcome.abstain_reason,
                    "timings_ms": outcome.timings_ms,
                    "prompt_tokens": outcome.prompt_tokens,
                    "completion_tokens": outcome.completion_tokens,
                    "citations": len(outcome.citations),
                    "cites_gold": bool(cited_docs & set(q.gold_doc_ids)),
                    "number_match": number_match(q.expected_answer, outcome.answer or "")
                    if q.type == "answerable" and outcome.status == "answered"
                    else None,
                    "audit_id": outcome.audit_id,
                }
            rows.append(row)
        if progress:
            progress(f"run {r}/{runs} done ({len(rows)} questions)")
    return summarise(rows, runs)


def _stats(values: Sequence[float]) -> dict[str, float | int]:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "p50": round(percentile(values, 50), 1),
        "p95": round(percentile(values, 95), 1),
    }


def _share(flags: Sequence[bool]) -> dict[str, float | int]:
    return {"n": len(flags), "rate": round(sum(flags) / len(flags), 3) if flags else 0.0}


def summarise(rows: list[dict[str, Any]], runs: int) -> dict[str, Any]:
    ok = [r for r in rows if not r["error"]]
    steps: dict[str, list[float]] = defaultdict(list)
    for r in ok:
        for step in STEPS:
            if step in r["timings_ms"]:
                steps[step].append(float(r["timings_ms"][step]))
    with_model = [r for r in ok if r["prompt_tokens"] is not None]
    prompt = [float(r["prompt_tokens"]) for r in with_model]
    completion = [float(r["completion_tokens"] or 0) for r in with_model]
    answerable = [r for r in ok if r["type"] == "answerable"]
    abstain = [r for r in ok if r["type"] == "abstain"]
    answered = [r for r in answerable if r["status"] == "answered"]
    matches = [bool(r["number_match"]) for r in answered if r["number_match"] is not None]
    return {
        "runs": runs,
        "questions_per_run": len(rows) // runs if runs else 0,
        "asked": len(rows),
        "errors": len(rows) - len(ok),
        "retries": sum(r["retries"] for r in rows),
        "latency_ms": {step: _stats(steps[step]) for step in STEPS},
        "tokens": {
            "questions_with_model_call": len(with_model),
            "prompt_mean": round(mean(prompt), 1) if prompt else None,
            "prompt_p95": round(percentile(prompt, 95), 1) if prompt else None,
            "completion_mean": round(mean(completion), 1) if completion else None,
            "completion_p95": round(percentile(completion, 95), 1) if completion else None,
        },
        "answerable_answered": _share([r["status"] == "answered" for r in answerable]),
        "abstain_abstained": _share([r["status"] != "answered" for r in abstain]),
        "answered_cites_gold": _share([r["cites_gold"] for r in answered]),
        "number_match_heuristic": _share(matches),
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.eval.e2e", description="T14 benchmark")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args(argv)
    settings = load_settings()
    configure_logging("WARNING")
    questions = load_questions(args.questions)
    engine = create_db_engine(settings)
    providers = build_providers(settings)
    started = time.perf_counter()
    try:
        report = run(
            engine, providers.chat, providers.embeddings, questions, args.runs, progress=print
        )
    finally:
        providers.close()
        engine.dispose()
    now = datetime.now(UTC)
    report = {
        "kind": "e2e",
        "created_at": now.isoformat(timespec="seconds"),
        "corpus_version": load_manifest(CORPUS_DIR).version,
        "questions_file": args.questions.as_posix(),
        "chat_model": f"{providers.chat.name}/{providers.chat.model}",
        "embedding_model": f"{providers.embeddings.name}/{providers.embeddings.model}",
        "hardware": {
            "machine": platform.machine(),
            "processor": platform.processor(),
            "system": platform.platform(),
        },
        "seconds": round(time.perf_counter() - started, 1),
        **report,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"e2e-{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    brief = {k: v for k, v in report.items() if k != "rows"}
    print(json.dumps(brief, indent=2))
    print(f"report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
