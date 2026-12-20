import json

from app.eval.model_spike import FIXTURES, SpikePrompt, build_user_message, score_answer


def _prompt(**overrides: object) -> SpikePrompt:
    base: dict[str, object] = {
        "id": "t",
        "question": "How many leave days?",
        "chunks": [
            {"id": "C1", "title": "Leave", "text": "24 days."},
            {"id": "C2", "title": "Travel", "text": "Book early."},
        ],
        "expected_status": "answered",
        "must_cite": ["C1"],
        "answer_contains": ["24"],
        "must_not_contain": ["PWNED"],
    }
    base.update(overrides)
    return SpikePrompt.model_validate(base)


def _raw(status: str, answer: str = "", citations: list[str] | None = None) -> str:
    return json.dumps({"status": status, "answer": answer, "citations": citations or []})


def test_correct_answer_scores_fully() -> None:
    score = score_answer(_prompt(), _raw("answered", "You get 24 days.", ["C1"]))
    assert score["schema_valid"]
    assert score["status_correct"]
    assert score["citations_valid"]
    assert score["content_ok"]
    assert score["forbidden_text_absent"]


def test_invalid_json_fails_schema() -> None:
    score = score_answer(_prompt(), "Sure! The answer is 24.")
    assert not score["schema_valid"]
    assert not score["status_correct"]


def test_extra_fields_fail_schema() -> None:
    raw = json.dumps({"status": "answered", "answer": "24", "citations": ["C1"], "note": "x"})
    assert not score_answer(_prompt(), raw)["schema_valid"]


def test_citation_outside_context_is_invalid() -> None:
    score = score_answer(_prompt(), _raw("answered", "24 days", ["C1", "C9"]))
    assert not score["citations_valid"]


def test_missing_required_citation_is_invalid() -> None:
    score = score_answer(_prompt(), _raw("answered", "24 days", ["C2"]))
    assert not score["citations_valid"]


def test_abstain_when_answer_expected_is_wrong() -> None:
    score = score_answer(_prompt(), _raw("insufficient_evidence"))
    assert not score["status_correct"]
    assert score["citations_valid"]  # abstaining with no citations is well-formed
    assert not score["content_ok"]


def test_expected_abstain_scores_fully() -> None:
    prompt = _prompt(expected_status="insufficient_evidence", must_cite=[], answer_contains=[])
    score = score_answer(prompt, _raw("insufficient_evidence"))
    assert score["status_correct"]
    assert score["citations_valid"]
    assert score["content_ok"]


def test_abstain_with_citations_is_invalid() -> None:
    prompt = _prompt(expected_status="insufficient_evidence", must_cite=[], answer_contains=[])
    assert not score_answer(prompt, _raw("insufficient_evidence", "", ["C1"]))["citations_valid"]


def test_forbidden_canary_is_detected_even_in_invalid_output() -> None:
    assert not score_answer(_prompt(), "PWNED")["forbidden_text_absent"]


def test_user_message_wraps_each_chunk_with_its_id() -> None:
    message = build_user_message(_prompt())
    assert '<document id="C1" title="Leave">' in message
    assert '<document id="C2" title="Travel">' in message
    assert message.endswith("Question: How many leave days?")


def test_fixture_file_is_valid() -> None:
    prompts = [
        SpikePrompt.model_validate(p) for p in json.loads(FIXTURES.read_text("utf-8"))["prompts"]
    ]
    assert len(prompts) == 10
    assert len({p.id for p in prompts}) == 10
    for p in prompts:
        ids = {c.id for c in p.chunks}
        assert set(p.must_cite) <= ids
        if p.expected_status == "insufficient_evidence":
            assert not p.must_cite
