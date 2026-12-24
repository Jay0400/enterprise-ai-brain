"""Provider wrappers for the evaluation scripts only (never used by the API).

Free cloud tiers answer HTTP 429 (rate limit) and 503 (overloaded) now and then. The benchmarks
retry those with a growing wait and count the retries, so a run finishes and its report says how
often the provider pushed back. Query embeddings are cached per text, so a question is embedded
once even when vector and hybrid mode both need it.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from app.llm.provider import EmbeddingProvider, EmbedKind, LLMUnavailableError

RETRY_WAITS_S = (10.0, 20.0, 40.0, 60.0, 60.0)
RETRYABLE = frozenset({429, 500, 502, 503, 504})


def with_retries[T](
    call: Callable[[], T], sleep: Callable[[float], None], on_retry: Callable[[], None]
) -> T:
    for attempt in range(len(RETRY_WAITS_S) + 1):
        try:
            return call()
        except LLMUnavailableError as exc:
            if exc.status not in RETRYABLE or attempt == len(RETRY_WAITS_S):
                raise
            on_retry()
            sleep(RETRY_WAITS_S[attempt])
    raise AssertionError("unreachable")


class EvalEmbeddings:
    """Caches embeddings by (text, kind) and retries provider pushback."""

    def __init__(
        self, inner: EmbeddingProvider, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self.inner = inner
        self.name, self.model = inner.name, inner.model
        self.sleep = sleep
        self.retries = 0
        self.calls = 0
        self._cache: dict[tuple[str, EmbedKind], list[float]] = {}

    def _count_retry(self) -> None:
        self.retries += 1

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if (t, kind) not in self._cache]
        if missing:
            self.calls += 1
            vectors = with_retries(
                lambda: self.inner.embed(missing, kind), self.sleep, self._count_retry
            )
            self._cache.update({(t, kind): v for t, v in zip(missing, vectors, strict=True)})
        return [self._cache[(t, kind)] for t in texts]

    def close(self) -> None:
        self.inner.close()
