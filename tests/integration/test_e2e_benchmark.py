"""T14: the end-to-end benchmark runs over the real question set with offline fakes.

The numbers here come from the hashing embedder and the extractive stand-in model: they show
the harness works, and are not benchmark results.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import Engine

from app.eval.e2e import STEPS, run
from app.eval.retrieval import load_questions
from app.llm.fake import ExtractiveChat, HashingEmbeddings, ScriptedChat
from app.llm.provider import LLMUnavailableError
from tests.integration.conftest import IngestedCorpus

pytestmark = pytest.mark.integration

QUESTIONS = Path(__file__).resolve().parents[2] / "eval" / "questions.jsonl"


def _never_sleep(_seconds: float) -> None:
    raise AssertionError("the fake providers never fail")


def test_benchmark_runs_over_every_question(
    ingested_corpus: IngestedCorpus, app_engine: Engine, record_metric: Callable[[str], None]
) -> None:
    questions = load_questions(QUESTIONS)
    report = run(app_engine, ExtractiveChat(), HashingEmbeddings(), questions, 1, _never_sleep)
    assert report["asked"] == len(questions)
    assert report["errors"] == 0
    assert report["retries"] == 0
    assert {r["id"] for r in report["rows"]} == {q.id for q in questions}
    for step in ("access", "bm25", "embed", "vector", "fuse", "retrieve", "total"):
        assert step in STEPS
        stats = report["latency_ms"][step]
        assert stats["n"] == len(questions)
        assert stats["p95"] >= stats["p50"] >= 0
    assert report["tokens"]["questions_with_model_call"] > 0
    assert report["answerable_answered"]["n"] == sum(q.type == "answerable" for q in questions)
    assert report["abstain_abstained"]["n"] == sum(q.type == "abstain" for q in questions)
    record_metric(
        "e2e harness (not a benchmark; hashing embedder, extractive model): "
        f"answered {report['answerable_answered']}, abstained {report['abstain_abstained']}, "
        f"cites gold {report['answered_cites_gold']}"
    )


def test_benchmark_retries_rate_limits_and_counts_errors(
    ingested_corpus: IngestedCorpus, app_engine: Engine
) -> None:
    questions = [q for q in load_questions(QUESTIONS) if q.type == "answerable"][:2]
    waits: list[float] = []
    chat = ScriptedChat(
        LLMUnavailableError("scripted", "rate limited", status=429),
        '{"status": "insufficient_evidence", "answer": "", "citations": []}',
        LLMUnavailableError("scripted", "bad request", status=400),
    )
    report = run(app_engine, chat, HashingEmbeddings(), questions, 1, waits.append)
    assert waits == [10.0]
    assert report["retries"] == 1
    assert report["errors"] == 1
    assert [r["error"] for r in report["rows"]] == [False, True]
    assert report["rows"][1]["provider_status"] == 400
