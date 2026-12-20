"""Provider-neutral interfaces for chat (answer generation) and embeddings.

The rest of the app depends only on these protocols. Implementations live next to this file:
`groq.py`, `gemini.py`, and `local.py` (adapters over the original `ollama.py` client).
`registry.py` builds the configured pair from settings.

Rules every implementation follows:
- explicit timeouts on every call; failures raise `LLMUnavailableError` (HTTP 503);
- prompts, responses and API keys are never logged, only provider, model, counts and timings;
- embeddings are returned L2-normalised, `EMBEDDING_DIMENSIONS` long, in input order.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from app.core.errors import AppError

# Matches the `vector(768)` column in app.chunks (nomic-embed-text's native size; Gemini
# embeddings are requested at this size).
EMBEDDING_DIMENSIONS = 768

EmbedKind = Literal["document", "query"]
Message = Mapping[str, str]  # {"role": "system" | "user" | "assistant", "content": ...}


class LLMUnavailableError(AppError):
    """A model provider failed. Clients see a generic 503; the reason goes to the logs only."""

    status_code = 503
    code = "service_unavailable"

    def __init__(self, provider: str, reason: str, *, status: int | None = None) -> None:
        super().__init__("The language model service is unavailable.")
        self.provider = provider
        self.reason = reason
        # The provider's HTTP status, when it answered with one (429 = rate limited).
        self.status = status


@dataclass(frozen=True)
class ChatCompletion:
    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_ms: float


class ChatProvider(Protocol):
    name: str
    model: str

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        """One non-streaming completion at temperature 0. With `json_schema`, the content is
        JSON constrained to that schema where the provider supports it."""
        ...

    def close(self) -> None: ...


class EmbeddingProvider(Protocol):
    name: str
    model: str

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        """One vector per text, in order. `kind` selects the document or query task mode."""
        ...

    def close(self) -> None: ...


def normalise(vector: Sequence[float]) -> list[float]:
    """Scale to unit length, so cosine similarity is comparable across providers' outputs."""
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0.0:
        raise ValueError("zero vector")
    return [x / norm for x in vector]


def check_vectors(provider: str, vectors: Any, expected: int) -> list[list[float]]:
    """Validate a provider's embeddings payload and return normalised float vectors."""
    if not isinstance(vectors, list) or len(vectors) != expected:
        raise LLMUnavailableError(provider, "unexpected embeddings shape")
    result: list[list[float]] = []
    for vector in vectors:
        if (
            not isinstance(vector, list)
            or len(vector) != EMBEDDING_DIMENSIONS
            or not all(isinstance(x, int | float) for x in vector)
        ):
            raise LLMUnavailableError(provider, f"expected {EMBEDDING_DIMENSIONS}-dim vectors")
        try:
            result.append(normalise([float(x) for x in vector]))
        except ValueError as exc:
            raise LLMUnavailableError(provider, "zero vector returned") from exc
    return result


def embedding_model_id(provider: EmbeddingProvider) -> str:
    """The value stored in chunks.embedding_model, e.g. "gemini/gemini-embedding-001".
    Vector search only compares vectors with the same id."""
    return f"{provider.name}/{provider.model}"
