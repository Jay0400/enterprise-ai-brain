"""Turn an uploaded file into text, checking type, size and page limits first.

- Markdown and text: strict UTF-8 (a leading BOM is dropped), CRLF and CR become LF. Chunk
  offsets refer to this normalised text.
- PDF: recognised by its header (`%PDF-`), not only its extension. Text is extracted per page
  with pypdf; offsets refer to each page's extracted text. Encrypted PDFs, more than
  `MAX_PDF_PAGES` pages, or no extractable text (for example a scanned PDF) are rejected.
- Parsing stops with a 422 once `PARSE_DEADLINE_S` has passed. pypdf runs in this thread, so
  the deadline is checked between pages: it bounds the total, not a single pathological page.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass
from pathlib import PurePath
from typing import Literal

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.core.errors import AppError

Kind = Literal["md", "txt", "pdf"]

MAX_BYTES = 5 * 1024 * 1024  # matches the documents.size_bytes CHECK
MAX_PDF_PAGES = 200
PARSE_DEADLINE_S = 30.0
MIME_TYPES: dict[Kind, str] = {"md": "text/markdown", "txt": "text/plain", "pdf": "application/pdf"}
_EXTENSIONS: dict[str, Kind] = {".md": "md", ".markdown": "md", ".txt": "txt", ".pdf": "pdf"}
_PDF_MAGIC = b"%PDF-"


class UploadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"


class UnsupportedFileError(AppError):
    status_code = 415
    code = "unsupported_media_type"


class UnreadableFileError(AppError):
    status_code = 422
    code = "unprocessable_document"


@dataclass(frozen=True)
class Page:
    number: int | None  # 1-based for PDFs; None for Markdown and text
    text: str


@dataclass(frozen=True)
class ParsedFile:
    kind: Kind
    pages: tuple[Page, ...]


def detect_kind(filename: str, data: bytes) -> Kind:
    """The file kind from its extension, confirmed by its content (415 on any mismatch)."""
    kind = _EXTENSIONS.get(PurePath(filename).suffix.lower())
    if kind is None:
        raise UnsupportedFileError("Only .md, .txt and .pdf files are accepted.")
    is_pdf = data.startswith(_PDF_MAGIC)
    if kind == "pdf" and not is_pdf:
        raise UnsupportedFileError("The file is not a PDF (bad file header).")
    if kind != "pdf" and (is_pdf or b"\x00" in data):
        raise UnsupportedFileError("The file is not plain text.")
    return kind


def _decode_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UnsupportedFileError("Text files must be UTF-8.") from exc
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _pdf_pages(data: bytes, deadline: float) -> list[Page]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UnreadableFileError("Encrypted PDFs are not supported.")
        count = len(reader.pages)
        if count > MAX_PDF_PAGES:
            raise UnreadableFileError(f"PDFs are limited to {MAX_PDF_PAGES} pages.")
        pages: list[Page] = []
        for index in range(count):
            if time.monotonic() > deadline:
                raise UnreadableFileError("The PDF took too long to read.")
            text = reader.pages[index].extract_text() or ""
            pages.append(Page(number=index + 1, text=text.replace("\r\n", "\n")))
    except (PyPdfError, ValueError, KeyError, TypeError, OSError) as exc:
        # Malformed files raise many exception types inside pypdf; none reach the client.
        raise UnreadableFileError("The PDF could not be read.") from exc
    return pages


def parse_file(filename: str, data: bytes, *, deadline_s: float = PARSE_DEADLINE_S) -> ParsedFile:
    if len(data) > MAX_BYTES:
        raise UploadTooLargeError(f"Files are limited to {MAX_BYTES // (1024 * 1024)} MB.")
    if not data:
        raise UnreadableFileError("The file is empty.")
    kind = detect_kind(filename, data)
    if kind == "pdf":
        pages = _pdf_pages(data, time.monotonic() + deadline_s)
    else:
        pages = [Page(number=None, text=_decode_text(data))]
    if not any(p.text.strip() for p in pages):
        raise UnreadableFileError("No text could be extracted from the file.")
    return ParsedFile(kind=kind, pages=tuple(pages))
