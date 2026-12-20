import re

from app.eval.pdf_writer import write_pdf
from app.ingest.chunking import (
    MAX_WORDS,
    MIN_WORDS,
    OVERLAP_WORDS,
    chunk_pages,
    embedding_text,
)
from app.ingest.parsing import Page, parse_file


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def md(text: str) -> list[Page]:
    return [Page(number=None, text=text)]


def test_heading_splits_and_paths() -> None:
    text = (
        f"# Guide\n\n{words(50, 'a')}\n\n## Part one\n\n{words(60, 'b')}\n\n"
        f"### Detail\n\n{words(45, 'c')}\n\n## Part two\n\n{words(50, 'd')}\n"
    )
    chunks = chunk_pages(md(text), markdown=True)
    assert [c.heading_path for c in chunks] == [
        "Guide",
        "Guide > Part one",
        "Guide > Part one > Detail",
        "Guide > Part two",
    ]
    assert chunks[2].content.startswith("### Detail")
    assert [c.ordinal for c in chunks] == [0, 1, 2, 3]


def test_short_section_merges_into_the_next() -> None:
    text = f"# Title\n\nDocument control line.\n\n## 1. Intro\n\n{words(80)}\n"
    [chunk] = chunk_pages(md(text), markdown=True)
    assert chunk.heading_path == "Title > 1. Intro"
    assert chunk.content.startswith("# Title")


def test_headings_inside_code_fences_are_ignored() -> None:
    text = f"# Doc\n\n{words(50)}\n\n```\n# not a heading\n```\n\n{words(10, 'x')}\n"
    chunks = chunk_pages(md(text), markdown=True)
    assert {c.heading_path for c in chunks} == {"Doc"}


def test_underlined_headings_in_plain_text() -> None:
    text = f"FORMAT\n------\n{words(50, 'f')}\n\nCODES\n=====\n{words(50, 'c')}\n"
    chunks = chunk_pages(md(text), markdown=False)
    assert [c.heading_path for c in chunks] == ["FORMAT", "CODES"]


def test_long_sections_become_overlapping_windows() -> None:
    total = 2 * MAX_WORDS + 37
    chunks = chunk_pages(md(f"# Long\n\n{words(total)}\n"), markdown=True)
    assert all(c.word_count <= MAX_WORDS for c in chunks)
    first, second = chunks[0].content.split(), chunks[1].content.split()
    assert first[-OVERLAP_WORDS:] == second[:OVERLAP_WORDS]
    assert chunks[-1].content.endswith(f"w{total - 1}")


def test_content_is_exactly_the_source_span() -> None:
    text = f"# T\n\n{words(MIN_WORDS)}\n\n## S\n\n{words(700, 'z')}\n"
    for chunk in chunk_pages(md(text), markdown=True):
        assert text[chunk.char_start : chunk.char_end] == chunk.content
        assert not re.match(r"\s", chunk.content)
        assert not re.search(r"\s$", chunk.content)


def test_pdf_chunks_carry_page_numbers() -> None:
    body = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(40))
    parsed = parse_file("handbook.pdf", write_pdf(f"# Handbook\n\n{body}\n"))
    chunks = chunk_pages(parsed.pages, markdown=False)
    assert {c.page for c in chunks} == {p.number for p in parsed.pages}
    pages = {p.number: p.text for p in parsed.pages}
    for chunk in chunks:
        assert pages[chunk.page][chunk.char_start : chunk.char_end] == chunk.content


def test_whitespace_only_input_gives_no_chunks() -> None:
    assert chunk_pages(md("\n\n   \n"), markdown=True) == []


def test_embedding_text_adds_title_and_path() -> None:
    [chunk] = chunk_pages(md(f"# Policy\n\n{words(50)}\n"), markdown=True)
    assert embedding_text("Leave Policy", chunk).startswith("Leave Policy\nPolicy\n\n# Policy")
