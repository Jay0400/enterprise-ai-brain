import json
from typing import Any

import httpx2
import pytest

from app.core.logging import configure_logging
from app.llm.ollama import (
    OllamaClient,
    OllamaResponseError,
    OllamaUnavailableError,
)
from tests.conftest import down_ollama, fake_ollama

SECRET_TEXT = "confidential-salary-figure-91234"


class Recorder:
    """MockTransport handler that records requests and returns a fixed response."""

    def __init__(self, status: int = 200, body: Any = None, raw: bytes | None = None) -> None:
        self.status = status
        self.body = body
        self.raw = raw
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.raw is not None:
            return httpx2.Response(self.status, content=self.raw)
        return httpx2.Response(self.status, json=self.body)

    def last_json(self) -> dict[str, Any]:
        payload: dict[str, Any] = json.loads(self.requests[-1].content)
        return payload


CHAT_OK = {
    "model": "m",
    "message": {"role": "assistant", "content": '{"status": "answered"}'},
    "prompt_eval_count": 1000,
    "eval_count": 50,
    "total_duration": 2_500_000_000,
    "load_duration": 100_000_000,
    "prompt_eval_duration": 1_500_000_000,
    "eval_duration": 900_000_000,
}


def test_embed_sends_task_prefix_and_disables_truncation() -> None:
    rec = Recorder(
        body={
            "embeddings": [[0.1, 0.2], [0.3, 0.4]],
            "prompt_eval_count": 12,
            "total_duration": 5_000_000,
        }
    )
    result = fake_ollama(rec).embed("nomic-embed-text", ["doc one", "doc two"], "document")
    sent = rec.last_json()
    assert rec.requests[-1].url.path == "/api/embed"
    assert sent["input"] == ["search_document: doc one", "search_document: doc two"]
    assert sent["truncate"] is False
    assert result.vectors == [[0.1, 0.2], [0.3, 0.4]]
    assert result.prompt_tokens == 12
    assert result.total_ms == 5.0


def test_embed_query_uses_query_prefix() -> None:
    rec = Recorder(body={"embeddings": [[1.0]]})
    fake_ollama(rec).embed("m", ["where is the policy?"], "query")
    assert rec.last_json()["input"] == ["search_query: where is the policy?"]


def test_embed_empty_input_makes_no_request() -> None:
    rec = Recorder(body={})
    result = fake_ollama(rec).embed("m", [], "document")
    assert result.vectors == []
    assert rec.requests == []


@pytest.mark.parametrize(
    "body",
    [
        {"embeddings": [[0.1, 0.2]]},  # one vector for two inputs
        {"embeddings": [[0.1, 0.2], [0.3]]},  # mixed dimensions
        {"embeddings": [[0.1], []]},  # empty vector
        {"nothing": True},  # missing field
    ],
)
def test_embed_rejects_unexpected_shapes(body: dict[str, Any]) -> None:
    with pytest.raises(OllamaResponseError):
        fake_ollama(Recorder(body=body)).embed("m", ["a", "b"], "document")


def test_chat_payload_sets_context_schema_and_determinism() -> None:
    rec = Recorder(body=CHAT_OK)
    schema = {"type": "object", "properties": {"status": {"type": "string"}}}
    result = fake_ollama(rec).chat(
        "m", [{"role": "user", "content": "q"}], num_ctx=4096, json_schema=schema, think=False
    )
    sent = rec.last_json()
    assert sent["stream"] is False
    assert sent["format"] == schema
    assert sent["think"] is False
    assert sent["options"] == {"num_ctx": 4096, "temperature": 0, "seed": 42}
    assert result.prompt_tokens == 1000
    assert result.completion_tokens == 50
    assert result.total_ms == 2500.0
    assert result.prompt_eval_ms == 1500.0
    assert result.context_limit_reached is False


def test_chat_omits_optional_fields_when_not_given() -> None:
    rec = Recorder(body=CHAT_OK)
    fake_ollama(rec).chat("m", [{"role": "user", "content": "q"}], num_ctx=2048, seed=None)
    sent = rec.last_json()
    assert "think" not in sent
    assert "format" not in sent
    assert sent["options"] == {"num_ctx": 2048, "temperature": 0}


def test_chat_flags_responses_that_reach_the_context_window() -> None:
    body = {**CHAT_OK, "prompt_eval_count": 4090, "eval_count": 6}
    result = fake_ollama(Recorder(body=body)).chat("m", [], num_ctx=4096)
    assert result.context_limit_reached is True


def test_chat_without_content_is_an_error() -> None:
    with pytest.raises(OllamaResponseError):
        fake_ollama(Recorder(body={"message": {}})).chat("m", [], num_ctx=4096)


def test_error_status_becomes_generic_503_error_with_detail_for_logs() -> None:
    rec = Recorder(status=404, body={"error": "model 'x' not found"})
    with pytest.raises(OllamaResponseError) as exc_info:
        fake_ollama(rec).chat("x", [], num_ctx=4096)
    err = exc_info.value
    assert err.status_code == 503
    assert err.code == "service_unavailable"
    assert err.message == "The language model service is unavailable."
    assert "model 'x' not found" in err.reason


def test_non_json_body_is_an_error() -> None:
    with pytest.raises(OllamaResponseError):
        fake_ollama(Recorder(raw=b"<html>proxy error</html>")).version()


def test_connection_failure_is_unavailable() -> None:
    with pytest.raises(OllamaUnavailableError):
        down_ollama().embed("m", ["a"], "query")


def test_timeout_is_unavailable() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    with pytest.raises(OllamaUnavailableError):
        fake_ollama(handler).chat("m", [], num_ctx=4096)


def test_is_ready_reflects_reachability() -> None:
    assert fake_ollama(Recorder(body={"version": "0.40.20"})).is_ready() is True
    assert down_ollama().is_ready() is False


def test_prompt_and_answer_text_are_never_logged(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("DEBUG")
    body = {**CHAT_OK, "message": {"content": f"The figure is {SECRET_TEXT}"}}
    client: OllamaClient = fake_ollama(Recorder(body=body))
    capsys.readouterr()
    client.chat("m", [{"role": "user", "content": f"What is {SECRET_TEXT}?"}], num_ctx=4096)
    out = capsys.readouterr().out
    assert "ollama_chat" in out
    assert SECRET_TEXT not in out
