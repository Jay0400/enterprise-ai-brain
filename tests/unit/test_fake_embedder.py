import math

from app.llm.fake import HashingEmbeddings, hashing_vector
from app.llm.provider import EMBEDDING_DIMENSIONS, embedding_model_id


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_deterministic_unit_vectors() -> None:
    embedder = HashingEmbeddings()
    first = embedder.embed(["annual leave policy", "!!!"], "document")
    assert first == embedder.embed(["annual leave policy", "!!!"], "query")
    for vector in first:
        assert len(vector) == EMBEDDING_DIMENSIONS
        assert math.isclose(sum(x * x for x in vector), 1.0)
    assert embedder.calls == 2
    assert embedding_model_id(embedder) == "hashing/hashing-v1"


def test_shared_words_are_closer() -> None:
    query = hashing_vector("annual leave carry over")
    related = hashing_vector("You may carry over 5 days of annual leave.")
    unrelated = hashing_vector("Quarterly freight volumes by depot.")
    assert cosine(query, related) > cosine(query, unrelated)
