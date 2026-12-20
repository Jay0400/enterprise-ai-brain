"""Cloud and local providers against fake HTTP transports (no network, no API keys)."""

import json
import math
from collections.abc import Callable
from typing import Any, cast

import httpx2
import pytest

from app.core.config import Settings
from app.core.logging import configure_logging
from app.llm.gemini import GeminiChat, GeminiEmbeddings
from app.llm.groq import GroqChat
from app.llm.local import OllamaChat, OllamaEmbeddings
from app.llm.provider import EMBEDDING_DIMENSIONS, LLMUnavailableError
from app.llm.registry import build_providers
from tests.conftest import build_settings, down_ollama, fake_ollama

KEY = "test-api-key-must-not-leak"
SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
MESSAGES = [
    {"role": "system", "content": "Answer from the passages."},
    {"role": "user", "content": "How many leave days?"},
]

Handler = Callable[[httpx2.Request], httpx2.Response]


class Recorder:
    """A MockTransport handler that records requests and replies with canned responses."""

    def __init__(self, *responses: httpx2.Response | Exception) -> None:
        self.requests: list[httpx2.Request] = []
        self._responses = list(responses)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def body(self, index: int = 0) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(self.requests[index].content))


def cloud_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "llm_provider": "gemini",
        "embedding_provider": "gemini",
        "gemini_api_key": KEY,
    }
    return build_settings("postgresql+psycopg://u:p@localhost/db", **{**values, **overrides})


def groq(handler: Handler) -> GroqChat:
    return GroqChat(KEY, "openai/gpt-oss-20b", transport=httpx2.MockTransport(handler))


def vector(seed: float, dims: int = EMBEDDING_DIMENSIONS) -> list[float]:
    return [seed + i % 3 for i in range(dims)]


# ---- Groq ----------------------------------------------------------------------------------


def test_groq_chat_sends_strict_json_schema_and_parses_usage() -> None:
    recorder = Recorder(
        httpx2.Response(
            200,
            json={
                "model": "openai/gpt-oss-20b",
                "choices": [{"message": {"role": "assistant", "content": '{"answer": "25"}'}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 9},
            },
        )
    )
    result = groq(recorder).chat(MESSAGES, json_schema=SCHEMA)

    request = recorder.requests[0]
    assert request.url.path.endswith("/chat/completions")
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = recorder.body()
    assert body["temperature"] == 0
    assert body["messages"] == MESSAGES
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "answer", "strict": True, "schema": SCHEMA},
    }
    assert (result.content, result.provider, result.prompt_tokens, result.completion_tokens) == (
        '{"answer": "25"}',
        "groq",
        120,
        9,
    )


@pytest.mark.parametrize("status", [401, 429, 500])
def test_groq_error_statuses_become_503_errors_without_the_body(status: int) -> None:
    recorder = Recorder(httpx2.Response(status, json={"error": {"message": f"echo {KEY}"}}))
    with pytest.raises(LLMUnavailableError) as info:
        groq(recorder).chat(MESSAGES)
    assert info.value.status_code == 503
    assert KEY not in info.value.reason
    assert str(status) in info.value.reason


def test_groq_timeout_becomes_503_error() -> None:
    recorder = Recorder(httpx2.ReadTimeout("slow"))
    with pytest.raises(LLMUnavailableError, match="unavailable"):
        groq(recorder).chat(MESSAGES)


def test_groq_response_without_content_is_an_error() -> None:
    with pytest.raises(LLMUnavailableError):
        groq(Recorder(httpx2.Response(200, json={"choices": []}))).chat(MESSAGES)


def test_logs_never_contain_the_key_or_prompt(capfd: pytest.CaptureFixture[str]) -> None:
    configure_logging("DEBUG")
    recorder = Recorder(
        httpx2.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}})
    )
    groq(recorder).chat(MESSAGES)
    with pytest.raises(LLMUnavailableError):
        groq(Recorder(httpx2.Response(401, json={}))).chat(MESSAGES)
    output = capfd.readouterr().out
    assert "llm_chat" in output
    assert KEY not in output
    assert "How many leave days" not in output


# ---- Gemini --------------------------------------------------------------------------------


def test_gemini_chat_maps_system_prompt_and_schema() -> None:
    recorder = Recorder(
        httpx2.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": '{"answer":'}, {"text": ' "25"}'}]}}
                ],
                "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 7},
                "modelVersion": "gemini-3.5-flash-lite",
            },
        )
    )
    chat = GeminiChat.from_settings(cloud_settings(), transport=httpx2.MockTransport(recorder))
    result = chat.chat(MESSAGES, json_schema=SCHEMA)

    request = recorder.requests[0]
    assert request.url.path.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)  # never in the URL
    body = recorder.body()
    assert body["systemInstruction"] == {"parts": [{"text": "Answer from the passages."}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "How many leave days?"}]}]
    assert body["generationConfig"] == {
        "temperature": 0,
        "responseMimeType": "application/json",
        "responseJsonSchema": SCHEMA,
    }
    assert (result.content, result.prompt_tokens, result.completion_tokens) == (
        '{"answer": "25"}',
        80,
        7,
    )


def test_gemini_blocked_response_is_an_error() -> None:
    recorder = Recorder(httpx2.Response(200, json={"candidates": [{"finishReason": "SAFETY"}]}))
    chat = GeminiChat.from_settings(cloud_settings(), transport=httpx2.MockTransport(recorder))
    with pytest.raises(LLMUnavailableError, match="unavailable"):
        chat.chat(MESSAGES)


def test_gemini_embeddings_batch_task_type_dimensions_and_normalisation() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        count = len(json.loads(request.content)["requests"])
        return httpx2.Response(
            200, json={"embeddings": [{"values": vector(i + 1)} for i in range(count)]}
        )

    embeddings = GeminiEmbeddings.from_settings(
        cloud_settings(), transport=httpx2.MockTransport(handler)
    )
    vectors = embeddings.embed([f"chunk {i}" for i in range(150)], "document")

    assert len(seen) == 2  # 100 + 50
    first = json.loads(seen[0].content)["requests"]
    assert len(first) == 100
    assert first[0]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert first[0]["outputDimensionality"] == EMBEDDING_DIMENSIONS
    assert first[0]["model"] == "models/gemini-embedding-001"
    assert len(vectors) == 150
    assert all(math.isclose(math.sqrt(sum(x * x for x in v)), 1.0) for v in vectors)

    query = embeddings.embed(["question"], "query")
    assert json.loads(seen[2].content)["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
    assert len(query) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"embeddings": [{"values": vector(1, dims=3072)}]},  # wrong size
        {"embeddings": []},  # wrong count
        {"embeddings": [{"values": [0.0] * EMBEDDING_DIMENSIONS}]},  # zero vector
        {},
    ],
)
def test_gemini_bad_embeddings_are_rejected(payload: dict[str, Any]) -> None:
    transport = httpx2.MockTransport(lambda _r: httpx2.Response(200, json=payload))
    embeddings = GeminiEmbeddings.from_settings(cloud_settings(), transport=transport)
    with pytest.raises(LLMUnavailableError):
        embeddings.embed(["text"], "document")


# ---- Ollama adapters and registry ----------------------------------------------------------


def test_ollama_adapters_translate_errors() -> None:
    client = down_ollama()
    with pytest.raises(LLMUnavailableError) as info:
        OllamaChat(client, "qwen3.5:2b", num_ctx=4096).chat(MESSAGES)
    assert info.value.provider == "ollama"
    with pytest.raises(LLMUnavailableError):
        OllamaEmbeddings(client, "nomic-embed-text").embed(["text"], "query")


def test_ollama_embeddings_are_normalised() -> None:
    client = fake_ollama(
        lambda _r: httpx2.Response(200, json={"embeddings": [vector(2)], "prompt_eval_count": 3})
    )
    [result] = OllamaEmbeddings(client, "nomic-embed-text").embed(["text"], "query")
    assert math.isclose(math.sqrt(sum(x * x for x in result)), 1.0)


def test_ollama_chat_rejects_a_truncated_context() -> None:
    client = fake_ollama(
        lambda _r: httpx2.Response(
            200, json={"message": {"content": "x"}, "prompt_eval_count": 4000, "eval_count": 96}
        )
    )
    with pytest.raises(LLMUnavailableError, match="unavailable"):
        OllamaChat(client, "qwen3.5:2b", num_ctx=4096).chat(MESSAGES)


def test_registry_builds_cloud_providers_without_ollama() -> None:
    providers = build_providers(
        cloud_settings(llm_provider="groq", groq_api_key=KEY), ollama=down_ollama()
    )
    try:
        assert (providers.chat.name, providers.embeddings.name) == ("groq", "gemini")
        assert providers.ollama is None
    finally:
        providers.close()


def test_registry_uses_ollama_for_both_by_default() -> None:
    client = down_ollama()
    providers = build_providers(
        build_settings("postgresql+psycopg://u:p@localhost/db"), ollama=client
    )
    assert (providers.chat.name, providers.embeddings.name) == ("ollama", "ollama")
    assert providers.ollama is client
    providers.close()
