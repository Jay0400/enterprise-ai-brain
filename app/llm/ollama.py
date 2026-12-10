"""Minimal, typed client for the local Ollama HTTP API (embeddings + chat).

Design rules:
- Every call has an explicit timeout; failures become typed errors that map to HTTP 503.
- Prompt and response text are never logged; only model names, token counts and timings.
- `num_ctx` is always sent explicitly: Ollama's default depends on hardware, and its docs do
  not say what happens to prompts that exceed it, so we also flag responses that reach it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import httpx2

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger("app.llm.ollama")

# nomic-embed-text v1.5 requires task prefixes (model card: "the text prompt must include a
# task instruction prefix").
EMBED_PREFIXES: dict[str, str] = {
    "document": "search_document: ",
    "query": "search_query: ",
}

EmbedKind = Literal["document", "query"]


class OllamaError(AppError):
    """The model service failed. Clients see a generic 503; details go to the logs."""

    status_code = 503
    code = "service_unavailable"

    def __init__(self, reason: str) -> None:
        super().__init__("The language model service is unavailable.")
        self.reason = reason


class OllamaUnavailableError(OllamaError):
    """Ollama could not be reached or did not answer in time."""


class OllamaResponseError(OllamaError):
    """Ollama answered with an error status or an unexpected body."""


@dataclass(frozen=True)
class EmbedResult:
    vectors: list[list[float]]
    prompt_tokens: int
    total_ms: float


@dataclass(frozen=True)
class ChatResult:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_ms: float
    load_ms: float
    prompt_eval_ms: float
    eval_ms: float
    context_limit_reached: bool


def _ns_to_ms(value: Any) -> float:
    return round(float(value) / 1_000_000, 1) if isinstance(value, int | float) else 0.0


def _int(value: Any) -> int:
    return int(value) if isinstance(value, int | float) else 0


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        *,
        connect_timeout_s: float = 3.0,
        health_timeout_s: float = 2.0,
        embed_timeout_s: float = 15.0,
        chat_timeout_s: float = 120.0,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self._connect_timeout_s = connect_timeout_s
        self._health_timeout_s = health_timeout_s
        self._embed_timeout_s = embed_timeout_s
        self._chat_timeout_s = chat_timeout_s
        self._http = httpx2.Client(
            base_url=base_url,
            timeout=httpx2.Timeout(10.0, connect=connect_timeout_s),
            transport=transport,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "OllamaClient":
        return cls(
            settings.ollama_base_url,
            connect_timeout_s=settings.ollama_connect_timeout_s,
            health_timeout_s=settings.ollama_health_timeout_s,
            embed_timeout_s=settings.ollama_embed_timeout_s,
            chat_timeout_s=settings.ollama_chat_timeout_s,
        )

    def close(self) -> None:
        self._http.close()

    # ---- low level -------------------------------------------------------------------------

    def _request(
        self, method: str, path: str, *, timeout_s: float, json: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        timeout = httpx2.Timeout(timeout_s, connect=min(self._connect_timeout_s, timeout_s))
        try:
            response = self._http.request(method, path, json=json, timeout=timeout)
        except httpx2.TimeoutException as exc:
            logger.warning("ollama_timeout", path=path, timeout_s=timeout_s)
            raise OllamaUnavailableError(f"timeout calling {path}") from exc
        except httpx2.TransportError as exc:
            logger.warning("ollama_unreachable", path=path, error_type=type(exc).__name__)
            raise OllamaUnavailableError(f"cannot reach Ollama for {path}") from exc

        if response.status_code >= 400:
            # Ollama error bodies are short messages such as "model 'x' not found".
            detail = _error_detail(response)
            logger.warning("ollama_error_status", path=path, status=response.status_code)
            raise OllamaResponseError(f"{path} returned {response.status_code}: {detail}")
        try:
            body = response.json()
        except ValueError as exc:
            raise OllamaResponseError(f"{path} returned a non-JSON body") from exc
        if not isinstance(body, dict):
            raise OllamaResponseError(f"{path} returned a non-object JSON body")
        return body

    # ---- public API ------------------------------------------------------------------------

    def is_ready(self) -> bool:
        try:
            self._request("GET", "/api/version", timeout_s=self._health_timeout_s)
        except OllamaError:
            return False
        return True

    def version(self) -> str | None:
        value = self._request("GET", "/api/version", timeout_s=self._health_timeout_s).get(
            "version"
        )
        return value if isinstance(value, str) else None

    def show(self, model: str) -> dict[str, Any]:
        """Model metadata (capabilities, parameters, model_info). Used by the model spike."""
        return self._request(
            "POST", "/api/show", timeout_s=self._embed_timeout_s, json={"model": model}
        )

    def embed(self, model: str, texts: Sequence[str], kind: EmbedKind) -> EmbedResult:
        if not texts:
            return EmbedResult(vectors=[], prompt_tokens=0, total_ms=0.0)
        prefix = EMBED_PREFIXES[kind]
        body = self._request(
            "POST",
            "/api/embed",
            timeout_s=self._embed_timeout_s,
            # truncate=False: an oversize chunk must fail loudly, never be silently cut.
            json={"model": model, "input": [prefix + t for t in texts], "truncate": False},
        )
        vectors = body.get("embeddings")
        if (
            not isinstance(vectors, list)
            or len(vectors) != len(texts)
            or not all(isinstance(v, list) and v for v in vectors)
        ):
            raise OllamaResponseError("/api/embed returned an unexpected embeddings shape")
        dims = {len(v) for v in vectors}
        if len(dims) != 1:
            raise OllamaResponseError("/api/embed returned vectors of mixed dimensions")
        result = EmbedResult(
            vectors=[[float(x) for x in v] for v in vectors],
            prompt_tokens=_int(body.get("prompt_eval_count")),
            total_ms=_ns_to_ms(body.get("total_duration")),
        )
        logger.info(
            "ollama_embed",
            model=model,
            kind=kind,
            count=len(texts),
            dims=dims.pop(),
            prompt_tokens=result.prompt_tokens,
            total_ms=result.total_ms,
        )
        return result

    def chat(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        *,
        num_ctx: int,
        json_schema: Mapping[str, Any] | None = None,
        think: bool | None = None,
        seed: int | None = 42,
    ) -> ChatResult:
        options: dict[str, Any] = {"num_ctx": num_ctx, "temperature": 0}
        if seed is not None:
            options["seed"] = seed
        payload: dict[str, Any] = {
            "model": model,
            "messages": list(messages),
            "stream": False,
            "options": options,
        }
        if json_schema is not None:
            payload["format"] = dict(json_schema)
        if think is not None:
            payload["think"] = think
        body = self._request("POST", "/api/chat", timeout_s=self._chat_timeout_s, json=payload)

        message = body.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise OllamaResponseError("/api/chat returned no message content")
        prompt_tokens = _int(body.get("prompt_eval_count"))
        completion_tokens = _int(body.get("eval_count"))
        result = ChatResult(
            content=content,
            model=str(body.get("model", model)),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_ms=_ns_to_ms(body.get("total_duration")),
            load_ms=_ns_to_ms(body.get("load_duration")),
            prompt_eval_ms=_ns_to_ms(body.get("prompt_eval_duration")),
            eval_ms=_ns_to_ms(body.get("eval_duration")),
            context_limit_reached=prompt_tokens + completion_tokens >= num_ctx,
        )
        log = logger.warning if result.context_limit_reached else logger.info
        log(
            "ollama_chat",
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            num_ctx=num_ctx,
            context_limit_reached=result.context_limit_reached,
            total_ms=result.total_ms,
        )
        return result


def _error_detail(response: httpx2.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    error = body.get("error") if isinstance(body, dict) else None
    return error[:200] if isinstance(error, str) else "unknown error"
