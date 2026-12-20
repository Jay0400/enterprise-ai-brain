"""Where a question's words appear in a passage, as source-document character offsets.

A chunk's text is the exact slice `source[char_start:char_end]` of its document (T05), so a
match at local offset i in the chunk is at `char_start + i` in the source. The Passage Drawer
turns these absolute offsets back into local ones to mark the text.
"""

from __future__ import annotations

import re

MAX_SPANS = 60
_WORD = re.compile(r"\w+")
# Common English words that would light up every passage.
_STOPWORD_TEXT = (
    "the and for are was were with what which who whom when where why how does did has "
    "have had our your their this that these those from into about than then them they "
    "there can could should would will shall may might must not any all per its"
)
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def query_terms(question: str) -> list[str]:
    seen: dict[str, None] = {}
    for word in _WORD.findall(question.lower()):
        if len(word) >= 3 and word not in _STOPWORDS:
            seen.setdefault(word)
    return list(seen)


def highlight_spans(content: str, char_start: int, question: str) -> list[tuple[int, int]]:
    """Sorted, non-overlapping (start, end) source offsets of whole-word matches of the
    question's terms (case-insensitive), at most MAX_SPANS."""
    terms = query_terms(question)
    if not terms:
        return []
    pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)) + r")\b",
        re.IGNORECASE,
    )
    # finditer never returns overlapping matches, and longer terms are tried first.
    spans: list[tuple[int, int]] = []
    for match in pattern.finditer(content):
        start, end = match.span()
        spans.append((char_start + start, char_start + end))
        if len(spans) == MAX_SPANS:
            break
    return spans
