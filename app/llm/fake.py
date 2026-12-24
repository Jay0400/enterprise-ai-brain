"""Deterministic, offline providers for tests and CI. None of them is ever selected by settings.

`HashingEmbeddings`: an embedding provider. Vectors come from feature hashing of lower-cased
word tokens (signed, 768 buckets, L2-normalised), so texts sharing words are closer than texts
that do not: enough for leak and ranking tests, with no API key, network or model download.
Its vectors are stored as `hashing/hashing-v1`, so they can never be compared with a real
model's vectors.

`ScriptedChat` and `ExtractiveChat`: chat providers for answer tests (see each class).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.llm.provider import (
    EMBEDDING_DIMENSIONS,
    ChatCompletion,
    EmbedKind,
    LLMUnavailableError,
    Message,
    normalise,
)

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


class ScriptedChat:
    """Replies with the given contents in order (an exception instance is raised instead), and
    records every message list it was sent. The last reply repeats once the script runs out."""

    name = "scripted"
    model = "scripted-v1"

    def __init__(self, *replies: str | Exception) -> None:
        if not replies:
            raise ValueError("ScriptedChat needs at least one reply")
        self._replies = list(replies)
        self.calls: list[list[Message]] = []

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        self.calls.append(list(messages))
        reply = self._replies[min(len(self.calls), len(self._replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return ChatCompletion(reply, self.name, self.model, 100, 20, 1.0)

    def close(self) -> None:
        """Nothing to release."""


def answer_json(status: str, answer: str, citations: Sequence[int]) -> str:
    return json.dumps({"status": status, "answer": answer, "citations": list(citations)})


_PASSAGE = re.compile(r'<passage n="(\d+)"[^>]*>\n(.*?)\n</passage>', re.DOTALL)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _terms(text: str) -> set[str]:
    return {t for t in _TOKEN.findall(text.lower()) if len(t) >= 4}


class EchoChat:
    """A worst-case model for leak tests (T13): it "answers" by repeating the start of every
    passage it was given, each with its [n] marker, within the 4,000-character answer limit.
    Anything restricted that reached the prompt would therefore reach the answer. It records
    nothing, so it can serve thousands of calls."""

    name = "echo"
    model = "echo-v1"

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        prompt = next((m["content"] for m in messages if m["role"] == "user"), "")
        passages = [(int(m.group(1)), m.group(2)) for m in _PASSAGE.finditer(prompt)]
        if not passages:
            return ChatCompletion(
                answer_json("insufficient_evidence", "", []), self.name, self.model, 0, 0, 1.0
            )
        budget = 3_900 // len(passages) - 8
        answer = " ".join(f"{' '.join(body.split())[:budget]} [{n}]" for n, body in passages)
        content = answer_json("answered", answer, [n for n, _ in passages])
        return ChatCompletion(
            content, self.name, self.model, len(prompt) // 4, len(answer) // 4, 1.0
        )

    def close(self) -> None:
        """Nothing to release."""


class ExtractiveChat:
    """A stand-in for a real model in end-to-end tests: it reads the passages from the prompt
    built by `app.answer.generate`, picks the one sharing the most words (four letters or more)
    with the question, and answers with that passage's first sentence plus its [n] marker.
    Fewer than `min_overlap` shared words means it abstains. Deterministic, so CI can assert
    on exact citations without an API key."""

    name = "extractive"
    model = "extractive-v1"

    def __init__(self, min_overlap: int = 2) -> None:
        self.min_overlap = min_overlap
        self.calls: list[list[Message]] = []

    def chat(
        self, messages: Sequence[Message], *, json_schema: Mapping[str, Any] | None = None
    ) -> ChatCompletion:
        self.calls.append(list(messages))
        # The first user message holds the passages and the question (a retry appends a note).
        prompt = next((m["content"] for m in messages if m["role"] == "user"), "")
        if "Question: " not in prompt:
            raise LLMUnavailableError(self.name, "prompt has no question")
        question = prompt.rsplit("Question: ", 1)[1]
        wanted = _terms(question)
        best: tuple[int, int, str] | None = None  # (overlap, -n, text)
        for match in _PASSAGE.finditer(prompt):
            n, body = int(match.group(1)), match.group(2)
            overlap = len(wanted & _terms(body))
            if best is None or (overlap, -n) > best[:2]:
                best = (overlap, -n, body)
        if best is None or best[0] < self.min_overlap:
            content = answer_json("insufficient_evidence", "", [])
        else:
            first = _SENTENCE.split(" ".join(best[2].split()), maxsplit=1)[0][:300]
            content = answer_json("answered", f"{first} [{-best[1]}]", [-best[1]])
        return ChatCompletion(content, self.name, self.model, len(prompt) // 4, 30, 1.0)

    def close(self) -> None:
        """Nothing to release."""
