"""Split parsed text into chunks that keep their place in the source.

1. Sections: Markdown ATX headings (`#` to `######`, outside code fences) and underlined
   headings (a line followed by `===` or `---`, used by the plain-text files) start a new
   section; each section knows its heading path ("Title > 1. What happened"). PDF pages are
   split separately, so every chunk has one page number.
2. A section shorter than `MIN_WORDS` is merged into the next section on the same page (a
   title line on its own makes a poor chunk). The merged text is still one contiguous span.
3. Sections longer than `MAX_WORDS` become windows of `MAX_WORDS` words that overlap by
   `OVERLAP_WORDS`.

A chunk's `content` is exactly `page_text[char_start:char_end]`, from its first word to its last,
so the UI can highlight the passage in the original. Changing these rules changes
`CHUNKER_VERSION`, which makes the bulk ingest rebuild every document.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ingest.parsing import Page

CHUNKER_VERSION = "chunker-v1"
MAX_WORDS = 300
OVERLAP_WORDS = 50
MIN_WORDS = 40

_WORD = re.compile(r"\S+")
_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t#]*$")
_UNDERLINE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    content: str
    heading_path: str
    page: int | None
    char_start: int
    char_end: int

    @property
    def word_count(self) -> int:
        return len(_WORD.findall(self.content))


@dataclass
class _Section:
    start: int
    end: int
    path: tuple[str, ...]


def _clean_heading(text: str) -> str:
    return re.sub(r"[*_`]+", "", text).strip()


def _sections(text: str, *, markdown: bool) -> list[_Section]:
    """Heading-delimited spans of `text`, each with the heading path in force."""
    lines = text.splitlines(keepends=True)
    offsets: list[int] = []
    position = 0
    for line in lines:
        offsets.append(position)
        position += len(line)

    starts: list[tuple[int, int, str]] = []  # (offset, level, heading)
    in_fence = False
    for i, line in enumerate(lines):
        stripped = line.rstrip("\n")
        if markdown and _FENCE.match(stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        atx = _ATX.match(stripped) if markdown else None
        if atx:
            starts.append((offsets[i], len(atx.group(1)), _clean_heading(atx.group(2))))
            continue
        nxt = lines[i + 1].rstrip("\n") if i + 1 < len(lines) else ""
        underline = _UNDERLINE.match(nxt)
        if stripped.strip() and underline and len(underline.group(1)) >= 3:
            level = 1 if underline.group(1)[0] == "=" else 2
            starts.append((offsets[i], level, _clean_heading(stripped)))

    sections: list[_Section] = []
    stack: list[tuple[int, str]] = []
    first = starts[0][0] if starts else len(text)
    if first > 0:
        sections.append(_Section(0, first, ()))
    for n, (offset, level, heading) in enumerate(starts):
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, heading))
        end = starts[n + 1][0] if n + 1 < len(starts) else len(text)
        sections.append(_Section(offset, end, tuple(h for _, h in stack)))
    return sections


def _merge_short(text: str, sections: list[_Section]) -> list[_Section]:
    merged: list[_Section] = []
    carry: int | None = None  # start offset of short sections waiting to be merged forward
    for i, section in enumerate(sections):
        words = len(_WORD.findall(text, section.start, section.end))
        if words == 0 and carry is None:
            continue
        start = carry if carry is not None else section.start
        if words < MIN_WORDS and i + 1 < len(sections):
            carry = start
            continue
        carry = None
        merged.append(_Section(start, section.end, section.path))
    return merged


def _windows(
    text: str, section: _Section, page: int | None
) -> list[tuple[int, int, str, int | None]]:
    words = list(_WORD.finditer(text, section.start, section.end))
    if not words:
        return []
    path = " > ".join(section.path)
    step = MAX_WORDS - OVERLAP_WORDS
    spans: list[tuple[int, int, str, int | None]] = []
    begin = 0
    while True:
        window = words[begin : begin + MAX_WORDS]
        spans.append((window[0].start(), window[-1].end(), path, page))
        if begin + MAX_WORDS >= len(words):
            return spans
        begin += step


def chunk_pages(pages: tuple[Page, ...] | list[Page], *, markdown: bool) -> list[Chunk]:
    """Chunks for every page, numbered from 0 in reading order."""
    chunks: list[Chunk] = []
    for page in pages:
        sections = _merge_short(page.text, _sections(page.text, markdown=markdown))
        for section in sections:
            for start, end, path, number in _windows(page.text, section, page.number):
                chunks.append(
                    Chunk(
                        ordinal=len(chunks),
                        content=page.text[start:end],
                        heading_path=path,
                        page=number,
                        char_start=start,
                        char_end=end,
                    )
                )
    return chunks


def embedding_text(title: str, chunk: Chunk) -> str:
    """What is sent to the embedding model: the document title and heading path give a chunk
    from the middle of a document its context."""
    header = title if not chunk.heading_path else f"{title}\n{chunk.heading_path}"
    return f"{header}\n\n{chunk.content}"
