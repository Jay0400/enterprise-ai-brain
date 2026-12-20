"""The real configured embedding provider (Gemini). Deselected in CI (`-m "not live"`): it needs
GEMINI_API_KEY in .env and spends a little free-tier quota. Run with `uv run pytest -m live`."""

from __future__ import annotations

import math

import pytest

from app.core.config import ConfigError, load_settings
from app.llm.provider import EMBEDDING_DIMENSIONS, embedding_model_id
from app.llm.registry import build_embeddings

pytestmark = pytest.mark.live


def test_configured_provider_embeds_and_ranks() -> None:
    try:
        settings = load_settings()
    except ConfigError:
        pytest.skip("settings incomplete (.env)")
    if settings.embedding_provider != "gemini":
        pytest.skip("needs GEMINI_API_KEY (EMBEDDING_PROVIDER=gemini)")
    embedder, ollama = build_embeddings(settings)
    try:
        documents = embedder.embed(
            [
                "Annual leave: 24 days plus bank holidays; up to 5 days carry over.",
                "Quarterly freight volumes by depot and region.",
            ],
            "document",
        )
        [query] = embedder.embed(["How many holiday days can I carry over?"], "query")
    finally:
        embedder.close()
        if ollama is not None:
            ollama.close()
    assert embedding_model_id(embedder).startswith("gemini/")
    for vector in [*documents, query]:
        assert len(vector) == EMBEDDING_DIMENSIONS
        assert math.isclose(sum(x * x for x in vector), 1.0, rel_tol=1e-6)
    related, unrelated = (sum(a * b for a, b in zip(query, d, strict=True)) for d in documents)
    assert related > unrelated
