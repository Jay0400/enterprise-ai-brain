"""A deterministic, offline embedding provider for tests and CI.

It is never selected by settings. Vectors come from feature hashing of lower-cased word tokens
(signed, 768 buckets, L2-normalised), so texts sharing words are closer than texts that do not:
enough for leak and ranking tests, with no API key, network or model download. Its vectors are
stored as `hashing/hashing-v1`, so they can never be compared with a real model's vectors.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence

from app.llm.provider import EMBEDDING_DIMENSIONS, EmbedKind, normalise

_TOKEN = re.compile(r"\w+")


def _bucket(token: str) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % EMBEDDING_DIMENSIONS, (1.0 if value >> 63 else -1.0)


def hashing_vector(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[0] = 0.01  # keeps token-free text (e.g. "!!!") from being a zero vector
    for token in _TOKEN.findall(text.lower()):
        index, sign = _bucket(token)
        vector[index] += sign
    return normalise(vector)


class HashingEmbeddings:
    name = "hashing"
    model = "hashing-v1"

    def __init__(self) -> None:
        self.calls = 0  # number of embed() calls, for tests that check no call was made

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        self.calls += 1
        return [hashing_vector(t) for t in texts]

    def close(self) -> None:
        """Nothing to release."""
