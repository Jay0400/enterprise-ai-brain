import io

import pytest
from pypdf import PdfReader

from app.eval.pdf_writer import write_pdf


def _read(data: bytes) -> PdfReader:
    return PdfReader(io.BytesIO(data))


def test_output_is_deterministic_and_text_is_extractable() -> None:
    source = "# Fleet (Draft) Notes\n\n## Checks\nUse path C:\\fleet and log it in DriverHub.\n"
    first = write_pdf(source)

    assert first == write_pdf(source)
    reader = _read(first)
    text = reader.pages[0].extract_text()
    assert text.splitlines()[0] == "Fleet (Draft) Notes"
    assert "Use path C:\\fleet and log it in DriverHub." in text
    assert "Page 1 of 1" in text
    assert reader.metadata is not None
    assert reader.metadata.title == "Fleet (Draft) Notes"


def test_long_source_spans_pages_and_keeps_every_line() -> None:
    body = "\n".join(f"- Rule {i}: take a 45-minute break after 4.5 hours." for i in range(120))
    reader = _read(write_pdf(f"# Handbook\n\n{body}\n"))

    assert len(reader.pages) > 1
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert all(f"Rule {i}:" in text for i in range(120))
    assert f"Page {len(reader.pages)} of {len(reader.pages)}" in text


def test_long_lines_are_wrapped_inside_the_page() -> None:
    reader = _read(write_pdf("# T\n\n" + "word " * 200 + "\n"))
    lines = reader.pages[0].extract_text().splitlines()
    assert len(lines) > 5
    assert max(len(line) for line in lines) < 100


def test_non_ascii_source_is_rejected_with_line_number() -> None:
    with pytest.raises(ValueError, match="line 2"):
        write_pdf("# Title\nCost is \u00a325\n")


def test_source_without_title_is_rejected() -> None:
    with pytest.raises(ValueError, match="title"):
        write_pdf("no title here\n")
