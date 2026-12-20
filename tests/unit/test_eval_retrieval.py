from pathlib import Path

import pytest

from app.eval.retrieval import (
    QuestionFileError,
    load_questions,
    percentile,
    recall_at_k,
    reciprocal_rank,
)

SMOKE = Path(__file__).resolve().parents[2] / "eval" / "smoke_questions.jsonl"


def test_recall_at_k_toy_example() -> None:
    ranked = ["d3", "d1", "d9", "d2"]
    assert recall_at_k(["d1", "d2"], ranked, 10) == 1.0
    assert recall_at_k(["d1", "d2"], ranked, 2) == 0.5
    assert recall_at_k(["d7"], ranked, 10) == 0.0
    assert recall_at_k(["d1", "d1"], ranked, 2) == 1.0  # duplicates in gold count once
    with pytest.raises(ValueError, match="gold"):
        recall_at_k([], ranked, 10)


def test_reciprocal_rank_and_percentile() -> None:
    assert reciprocal_rank(["d9"], ["d3", "d1", "d9"], 10) == pytest.approx(1 / 3)
    assert reciprocal_rank(["d9"], ["d3", "d1", "d9"], 2) == 0.0
    assert percentile([5.0, 1.0, 3.0, 2.0, 4.0], 50) == 3.0
    assert percentile(list(map(float, range(1, 21))), 95) == 19.0
    assert percentile([], 95) == 0.0


def test_smoke_questions_file_is_valid() -> None:
    questions = load_questions(SMOKE)
    assert len(questions) >= 5
    assert all("not part of the benchmark" in q.written_by for q in questions)


def test_question_file_errors(tmp_path: Path) -> None:
    bad = tmp_path / "q.jsonl"
    bad.write_text('{"id": "q1", "question": "x", "asked_as": "a@b.example", "type": "answerable"}')
    with pytest.raises(QuestionFileError, match="gold_doc_ids"):
        load_questions(bad)
    bad.write_text('{"id": "q1", "tenant_id": 1}')
    with pytest.raises(QuestionFileError, match="invalid question"):
        load_questions(bad)
