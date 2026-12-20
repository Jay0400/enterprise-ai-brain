"""Groq chat completions (OpenAI-compatible API). Groq offers no embeddings endpoint.

Structured output uses `response_format: {type: json_schema, strict: true}`, which Groq
supports with constrained decoding on its GPT-OSS models (docs: console.groq.com/docs/
structured-outputs, checked 2026-12-20). Other models may need `strict: false`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import httpx2

from app.core.config import ConfigError, Settings
from app.core.logging import get_logger
from app.llm.http import JsonClient
from app.llm.provider import ChatCompletion, LLMUnavailableError, Message

logger = get_logger("app.llm.groq")


def _int(value: Any) -> int:
    return int(value) if isinstance(value, int | float) else 0


class GroqChat:
    name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        base_url: str = "https://api.groq.com/openai/v1",
        connect_timeout_s: float = 5.0,
        chat_timeout_s: float = 60.0,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._chat_timeout_s = chat_timeout_s
        self._client = JsonClient(
            self.name,
            base_url,
            {"Authorization": f"Bearer {api_key}"},
            connect_timeout_s=connect_timeout_s,
            transport=transport,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> GroqChat:
        if settings.groq_api_key is None:  # Settings validation normally prevents this
            raise ConfigError("GROQ_API_KEY is not set")
        return cls(
            settings.groq_api_key.get_secret_value(),
            settings.groq_chat_model,
            base_url=settings.groq_base_url,
            connect_timeout_s=settings.cloud_connect_timeout_s,
            chat_timeout_s=settings.cloud_chat_timeout_s,
        )

    def close(self) -> None:
        self._client.close()

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [dict(m) for m in messages],
            "temperature": 0,
            "stream": False,
        }
        if json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": dict(json_schema)},
            }
        body, elapsed_ms = self._client.post(
            "/chat/completions", payload, timeout_s=self._chat_timeout_s
        )
        choices = body.get("choices")
        message = choices[0].get("message") if isinstance(choices, list) and choices else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise LLMUnavailableError(self.name, "no message content in response")
        raw_usage = body.get("usage")
        usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
        result = ChatCompletion(
            content=content,
            provider=self.name,
            model=str(body.get("model", self.model)),
            prompt_tokens=_int(usage.get("prompt_tokens")),
            completion_tokens=_int(usage.get("completion_tokens")),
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
