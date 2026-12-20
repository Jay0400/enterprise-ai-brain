"""T08: the retrieval eval harness runs end to end on the AI-drafted smoke questions.

These numbers come from the offline hashing embedder and 6 drafted questions: they show the
harness works, and are not benchmark results.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import Engine

from app.eval.retrieval import (
    Question,
    QuestionFileError,
    evaluate,
    load_questions,
    write_report,
)
from app.llm.fake import HashingEmbeddings
from tests.integration.conftest import IngestedCorpus

pytestmark = pytest.mark.integration

SMOKE = Path(__file__).resolve().parents[2] / "eval" / "smoke_questions.jsonl"


def test_harness_runs_end_to_end(
    ingested_corpus: IngestedCorpus,
    app_engine: Engine,
    tmp_path: Path,
    record_metric: Callable[[str], None],
) -> None:
    questions = load_questions(SMOKE)
    report = evaluate(app_engine, HashingEmbeddings(), questions, k=10)
    assert report["questions"] == sum(q.type == "answerable" for q in questions)
    assert report["skipped_abstain"] == 1
    assert set(report["modes"]) == {"bm25", "vector", "hybrid"}
    for stats in report["modes"].values():
        assert 0.0 <= stats["recall@10"] <= 1.0
        assert 0.0 <= stats["mrr"] <= 1.0
        assert stats["latency_ms_p95"] >= stats["latency_ms_p50"] > 0
    summary = {m: (s["recall@10"], s["mrr"]) for m, s in report["modes"].items()}
    record_metric(f"smoke harness (not a benchmark; hashing embedder): recall@10, MRR = {summary}")

    path = write_report(
        report,
        questions_path=SMOKE,
        corpus_version=ingested_corpus.manifest.version,
        embedding_model="hashing/hashing-v1",
        out_dir=tmp_path,
    )
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["corpus_version"] == "corpus-v1"
    assert saved["git_commit"]
    assert saved["modes"]["hybrid"]["recall@10"] == report["modes"]["hybrid"]["recall@10"]


def _question(**overrides: object) -> Question:
    base: dict[str, object] = {
        "id": "q",
        "question": "salary bands",
        "asked_as": "sam.ellis@kestrel.example",
        "type": "answerable",
        "gold_doc_ids": ["kf-annual-leave-policy"],
    }
    return Question.model_validate({**base, **overrides})


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"gold_doc_ids": ["kf-salary-bands-2026"]}, "may not read"),
        ({"gold_doc_ids": ["bw-annual-leave-policy"]}, "not in the user's tenant"),
        ({"gold_doc_ids": ["no-such-doc"]}, "not in the user's tenant"),
        ({"asked_as": "nobody@kestrel.example"}, "does not exist"),
    ],
)
def test_invalid_questions_stop_the_run(
    ingested_corpus: IngestedCorpus, app_engine: Engine, overrides: dict[str, object], message: str
) -> None:
    with pytest.raises(QuestionFileError, match=message):
        evaluate(app_engine, HashingEmbeddings(), [_question(**overrides)])
