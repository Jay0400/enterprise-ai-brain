from collections.abc import Sequence

import pytest

from app.ingest.chunking import Chunk
from app.ingest.pipeline import RATE_LIMIT_WAITS_S, embed_chunks, ingest_key
from app.llm.fake import HashingEmbeddings
from app.llm.provider import EmbedKind, LLMUnavailableError

CHUNK = Chunk(ordinal=0, content="text", heading_path="", page=None, char_start=0, char_end=4)


class Flaky:
    name = "flaky"
    model = "m"

    def __init__(self, failures: int, status: int = 429) -> None:
        self.failures = failures
        self.status = status
        self.calls = 0

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        self.calls += 1
        if self.calls <= self.failures:
            raise LLMUnavailableError(self.name, "rate limited", status=self.status)
        return HashingEmbeddings().embed(texts, kind)

    def close(self) -> None:
        pass


def test_bulk_ingest_waits_and_retries_on_429() -> None:
    waits: list[float] = []
    vectors = embed_chunks(Flaky(2), "T", [CHUNK], sleep=waits.append)
    assert len(vectors) == 1
    assert waits == list(RATE_LIMIT_WAITS_S[:2])


def test_gives_up_after_the_last_wait() -> None:
    waits: list[float] = []
    with pytest.raises(LLMUnavailableError):
        embed_chunks(Flaky(100), "T", [CHUNK], sleep=waits.append)
    assert waits == list(RATE_LIMIT_WAITS_S)


def test_other_errors_and_uploads_fail_immediately() -> None:
    with pytest.raises(LLMUnavailableError):
        embed_chunks(Flaky(1, status=500), "T", [CHUNK], sleep=lambda _s: None)
    flaky = Flaky(1)
    with pytest.raises(LLMUnavailableError):
        embed_chunks(flaky, "T", [CHUNK])  # no sleep: an upload never waits
    assert flaky.calls == 1


def test_ingest_key_names_file_chunker_and_model() -> None:
    assert (
        ingest_key("ab" * 32, HashingEmbeddings()) == f"{'ab' * 32}:chunker-v1:hashing/hashing-v1"
    )
