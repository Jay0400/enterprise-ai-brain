"""T14: the pure parts of the end-to-end benchmark (no database)."""

from __future__ import annotations

from typing import Any

from app.eval.e2e import number_match, numbers, summarise


def test_numbers_normalise_thousands_separators() -> None:
    assert numbers("1,250 units in 4.5 days, ticket 42") == {"1250", "4.5", "42"}
    assert numbers("no digits") == set()


def test_number_match() -> None:
    assert number_match("Retain logs for 90 days", "Logs are kept 90 days [1].") is True
    assert number_match("Between 2 and 6 hours", "Up to 6 hours [2].") is False
    assert number_match("The dispatcher decides", "anything") is None


def _row(type_: str, status: str, **extra: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run": 1,
        "id": "q",
        "type": type_,
        "retries": 0,
        "error": False,
        "status": status,
        "timings_ms": {"total": 100.0, "llm": 80.0, "bm25": 5.0},
        "prompt_tokens": 1000,
        "completion_tokens": 50,
        "cites_gold": status == "answered",
        "number_match": None,
    }
    return row | extra


def test_summarise_rates_and_errors() -> None:
    rows = [
        _row("answerable", "answered", number_match=True),
        _row("answerable", "answered", cites_gold=False, number_match=False),
        _row("answerable", "insufficient_evidence", prompt_tokens=None, completion_tokens=None),
        _row("abstain", "insufficient_evidence"),
        _row("abstain", "answered"),
        {"run": 1, "id": "x", "type": "answerable", "retries": 6, "error": True},
    ]
    report = summarise(rows, runs=1)
    assert report["asked"] == 6
    assert report["errors"] == 1
    assert report["retries"] == 6
    assert report["answerable_answered"] == {"n": 3, "rate": 0.667}
    assert report["abstain_abstained"] == {"n": 2, "rate": 0.5}
    assert report["answered_cites_gold"] == {"n": 2, "rate": 0.5}
    assert report["number_match_heuristic"] == {"n": 2, "rate": 0.5}
    assert report["tokens"]["questions_with_model_call"] == 4
    assert report["latency_ms"]["total"]["n"] == 5
    assert report["latency_ms"]["embed"] == {"n": 0}
