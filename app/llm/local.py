"""Adapters that expose the original Ollama client (`ollama.py`, unchanged) as providers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.llm.ollama import OllamaClient, OllamaError
from app.llm.provider import ChatCompletion, EmbedKind, LLMUnavailableError, Message, check_vectors


class OllamaChat:
    name = "ollama"

    def __init__(self, client: OllamaClient, model: str, *, num_ctx: int) -> None:
        self.model = model
        self._client = client
        self._num_ctx = num_ctx

    def close(self) -> None:
        """The shared OllamaClient is closed by the registry, not by each adapter."""

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        try:
            # think=False: reasoning traces add CPU time, and answers come from given passages.
            result = self._client.chat(
                self.model, messages, num_ctx=self._num_ctx, json_schema=json_schema, think=False
            )
        except OllamaError as exc:
            raise LLMUnavailableError(self.name, exc.reason) from exc
        if result.context_limit_reached:
            # The prompt may have been cut: treat as a failure rather than trust the answer.
            raise LLMUnavailableError(self.name, "context limit reached")
        return ChatCompletion(
            content=result.content,
            provider=self.name,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_ms=result.total_ms,
        )


# Document batches stay small: on a CPU each chunk takes about a second (T01), and one call
# must finish within OLLAMA_EMBED_TIMEOUT_S.
OLLAMA_EMBED_BATCH = 8


class OllamaEmbeddings:
    name = "ollama"

    def __init__(self, client: OllamaClient, model: str) -> None:
        self.model = model
        self._client = client

    def close(self) -> None:
        """The shared OllamaClient is closed by the registry, not by each adapter."""

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), OLLAMA_EMBED_BATCH):
            batch = texts[start : start + OLLAMA_EMBED_BATCH]
            try:
                result = self._client.embed(self.model, batch, kind)
            except OllamaError as exc:
                raise LLMUnavailableError(self.name, exc.reason) from exc
            vectors.extend(check_vectors(self.name, result.vectors, len(batch)))
        return vectors
