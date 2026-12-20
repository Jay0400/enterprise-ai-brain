"""Gemini API: chat (generateContent) and embeddings (batchEmbedContents).

Facts checked on 2026-12-20 against ai.google.dev:
- The key goes in the `x-goog-api-key` header (never in the URL, which proxies may log).
- Structured output: `generationConfig.responseMimeType = "application/json"` with
  `responseJsonSchema` (standard JSON Schema, a supported subset).
- gemini-embedding-001 accepts `taskType` (RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY) and
  `outputDimensionality` (768 recommended); below 3072 dimensions the vectors are not
  normalised, so we normalise them (provider.check_vectors).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import httpx2

from app.core.config import ConfigError, Settings
from app.core.logging import get_logger
from app.llm.http import JsonClient
from app.llm.provider import (
    EMBEDDING_DIMENSIONS,
    ChatCompletion,
    EmbedKind,
    LLMUnavailableError,
    Message,
    check_vectors,
)

logger = get_logger("app.llm.gemini")

_TASK_TYPES: dict[EmbedKind, str] = {"document": "RETRIEVAL_DOCUMENT", "query": "RETRIEVAL_QUERY"}
# The batch endpoint takes at most 100 requests per call.
EMBED_BATCH_SIZE = 100


def _int(value: Any) -> int:
    return int(value) if isinstance(value, int | float) else 0


def _client(settings: Settings, transport: httpx2.BaseTransport | None = None) -> JsonClient:
    if settings.gemini_api_key is None:  # Settings validation normally prevents this
        raise ConfigError("GEMINI_API_KEY is not set")
    return JsonClient(
        "gemini",
        settings.gemini_base_url,
        {"x-goog-api-key": settings.gemini_api_key.get_secret_value()},
        connect_timeout_s=settings.cloud_connect_timeout_s,
        transport=transport,
    )


def _to_contents(messages: Sequence[Message]) -> tuple[str | None, list[dict[str, Any]]]:
    """Split OpenAI-style messages into Gemini's systemInstruction and contents."""
    system = [m["content"] for m in messages if m["role"] == "system"]
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in messages
        if m["role"] != "system"
    ]
    return ("\n\n".join(system) if system else None), contents


class GeminiChat:
    name = "gemini"

    def __init__(self, client: JsonClient, model: str, *, chat_timeout_s: float = 60.0) -> None:
        self.model = model
        self._client = client
        self._chat_timeout_s = chat_timeout_s

    @classmethod
    def from_settings(
        cls, settings: Settings, transport: httpx2.BaseTransport | None = None
    ) -> GeminiChat:
        return cls(
            _client(settings, transport),
            settings.gemini_chat_model,
            chat_timeout_s=settings.cloud_chat_timeout_s,
        )

    def close(self) -> None:
        self._client.close()

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        system, contents = _to_contents(messages)
        config: dict[str, Any] = {"temperature": 0}
        if json_schema is not None:
            config["responseMimeType"] = "application/json"
            config["responseJsonSchema"] = dict(json_schema)
        payload: dict[str, Any] = {"contents": contents, "generationConfig": config}
        if system is not None:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        body, elapsed_ms = self._client.post(
            f"/models/{self.model}:generateContent", payload, timeout_s=self._chat_timeout_s
        )
        candidates = body.get("candidates")
        content = (
            candidates[0].get("content") if isinstance(candidates, list) and candidates else None
        )
        parts = content.get("parts") if isinstance(content, dict) else None
        texts = [
            p["text"] for p in parts or [] if isinstance(p, dict) and isinstance(p.get("text"), str)
        ]
        if not texts:
            # Blocked by safety filters, or an empty candidate.
            raise LLMUnavailableError(self.name, "no text in response")
        raw_usage = body.get("usageMetadata")
        usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
        result = ChatCompletion(
            content="".join(texts),
            provider=self.name,
            model=str(body.get("modelVersion", self.model)),
            prompt_tokens=_int(usage.get("promptTokenCount")),
            completion_tokens=_int(usage.get("candidatesTokenCount")),
            total_ms=elapsed_ms,
        )
        logger.info(
            "llm_chat",
            provider=self.name,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_ms=result.total_ms,
        )
        return result


class GeminiEmbeddings:
    name = "gemini"

    def __init__(self, client: JsonClient, model: str, *, embed_timeout_s: float = 20.0) -> None:
        self.model = model
        self._client = client
        self._embed_timeout_s = embed_timeout_s

    @classmethod
    def from_settings(
        cls, settings: Settings, transport: httpx2.BaseTransport | None = None
    ) -> GeminiEmbeddings:
        return cls(
            _client(settings, transport),
            settings.gemini_embed_model,
            embed_timeout_s=settings.cloud_embed_timeout_s,
        )

    def close(self) -> None:
        self._client.close()

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start : start + EMBED_BATCH_SIZE]
            requests = [
                {
                    "model": f"models/{self.model}",
                    "content": {"parts": [{"text": t}]},
                    "taskType": _TASK_TYPES[kind],
                    "outputDimensionality": EMBEDDING_DIMENSIONS,
                }
                for t in batch
            ]
            body, elapsed_ms = self._client.post(
                f"/models/{self.model}:batchEmbedContents",
                {"requests": requests},
                timeout_s=self._embed_timeout_s,
            )
            embeddings = body.get("embeddings")
            values = (
                [e.get("values") if isinstance(e, dict) else None for e in embeddings]
                if isinstance(embeddings, list)
                else None
            )
            vectors.extend(check_vectors(self.name, values, len(batch)))
            logger.info(
                "llm_embed",
                provider=self.name,
                model=self.model,
                kind=kind,
                count=len(batch),
                total_ms=elapsed_ms,
            )
        return vectors
