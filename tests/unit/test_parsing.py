import pytest

from app.eval.pdf_writer import write_pdf
from app.ingest.parsing import (
    MAX_BYTES,
    MAX_PDF_PAGES,
    UnreadableFileError,
    UnsupportedFileError,
    UploadTooLargeError,
    detect_kind,
    parse_file,
)
from tests.pdfs import blank_pdf


def test_markdown_is_normalised_utf8() -> None:
    parsed = parse_file("notes.MD", "\ufeff# Title\r\n\r\nCafé line\r".encode())
    assert parsed.kind == "md"
    assert parsed.pages[0].number is None
    assert parsed.pages[0].text == "# Title\n\nCafé line\n"


def test_pdf_text_is_extracted_per_page() -> None:
    body = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(40))
    parsed = parse_file("handbook.pdf", write_pdf(f"# Handbook\n\n{body}\n"))
    assert parsed.kind == "pdf"
    assert len(parsed.pages) > 1
    assert [p.number for p in parsed.pages] == list(range(1, len(parsed.pages) + 1))
    assert "Paragraph 0" in parsed.pages[0].text


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("malware.exe", b"MZ..."),
        ("notes", b"no extension"),
        ("fake.pdf", b"just text pretending to be a pdf"),
        ("sneaky.txt", b"%PDF-1.4 a pdf with a text extension"),
        ("binary.md", b"abc\x00def"),
        ("latin1.txt", "café".encode("latin-1")),
    ],
)
def test_wrong_type_or_bad_header_is_415(filename: str, data: bytes) -> None:
    with pytest.raises(UnsupportedFileError) as info:
        parse_file(filename, data)
    assert info.value.status_code == 415


def test_too_large_is_413() -> None:
    with pytest.raises(UploadTooLargeError) as info:
        parse_file("big.txt", b"a" * (MAX_BYTES + 1))
    assert info.value.status_code == 413


@pytest.mark.parametrize(
    "data", [b"", b"   \n\n  ", blank_pdf(2), b"%PDF-1.4 truncated garbage"], ids=str
)
def test_empty_or_unreadable_is_422(data: bytes) -> None:
    filename = "doc.pdf" if data.startswith(b"%PDF") else "doc.txt"
    with pytest.raises(UnreadableFileError) as info:
        parse_file(filename, data)
    assert info.value.status_code == 422


def test_page_cap() -> None:
    with pytest.raises(UnreadableFileError, match="pages"):
        parse_file("long.pdf", blank_pdf(MAX_PDF_PAGES + 1))


def test_parse_deadline() -> None:
    with pytest.raises(UnreadableFileError, match="too long"):
        parse_file("doc.pdf", blank_pdf(3), deadline_s=-1)


def test_detect_kind_is_case_insensitive() -> None:
    assert detect_kind("A.TXT", b"x") == "txt"
    assert detect_kind("a.markdown", b"x") == "md"
