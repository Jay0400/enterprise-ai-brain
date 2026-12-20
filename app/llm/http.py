"""A small JSON-over-HTTPS client shared by the cloud providers.

Keeps timeouts, error mapping and logging in one place. The API key is sent in a header that
is never logged, and error bodies are not copied into exceptions (they can echo the request).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

import httpx2

from app.core.logging import get_logger
from app.llm.provider import LLMUnavailableError

logger = get_logger("app.llm")


class JsonClient:
    def __init__(
        self,
        provider: str,
        base_url: str,
        headers: Mapping[str, str],
        *,
        connect_timeout_s: float,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.provider = provider
        self._connect_timeout_s = connect_timeout_s
        self._http = httpx2.Client(
            base_url=base_url,
            headers=dict(headers),
            timeout=httpx2.Timeout(30.0, connect=connect_timeout_s),
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def post(
        self, path: str, payload: Mapping[str, Any], *, timeout_s: float
    ) -> tuple[dict[str, Any], float]:
        """POST JSON and return (body, elapsed_ms). Raises LLMUnavailableError on any failure."""
        timeout = httpx2.Timeout(timeout_s, connect=min(self._connect_timeout_s, timeout_s))
        started = time.perf_counter()
        try:
            response = self._http.post(path, json=dict(payload), timeout=timeout)
        except httpx2.TimeoutException as exc:
            logger.warning("llm_timeout", provider=self.provider, path=path, timeout_s=timeout_s)
            raise LLMUnavailableError(self.provider, f"timeout calling {path}") from exc
        except httpx2.TransportError as exc:
            logger.warning(
                "llm_unreachable", provider=self.provider, path=path, error_type=type(exc).__name__
            )
            raise LLMUnavailableError(self.provider, f"cannot reach {path}") from exc
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

        if response.status_code >= 400:
            # 401/403: bad key; 429: rate limit or quota; 5xx: provider trouble.
            logger.warning(
                "llm_error_status", provider=self.provider, path=path, status=response.status_code
            )
            raise LLMUnavailableError(
                self.provider,
                f"{path} returned {response.status_code}",
                status=response.status_code,
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise LLMUnavailableError(self.provider, f"{path} returned a non-JSON body") from exc
        if not isinstance(body, dict):
            raise LLMUnavailableError(self.provider, f"{path} returned a non-object JSON body")
        return body, elapsed_ms
