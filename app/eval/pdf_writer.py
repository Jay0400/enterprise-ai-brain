"""Minimal, dependency-free writer for the text-only PDFs in the synthetic corpus.

Input is plain ASCII: ``# `` marks the title, ``## `` marks section headings, every other
line is body text and is word-wrapped. Output is deterministic (no timestamps or IDs), so
the same source always produces the same bytes and checksum.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass

PAGE_WIDTH = 595  # A4 in points
PAGE_HEIGHT = 842
MARGIN = 56
FOOTER_Y = 30
# Helvetica averages roughly half an em per character; 0.52 keeps lines inside the margin.
AVG_CHAR_EM = 0.52


@dataclass(frozen=True)
class _Style:
    font: str  # resource name: F1 regular, F2 bold
    size: float
    leading: float
    space_before: float


BODY = _Style("F1", 10.5, 14.0, 0.0)
HEADING = _Style("F2", 12.0, 16.0, 8.0)
TITLE = _Style("F2", 15.0, 20.0, 0.0)


@dataclass(frozen=True)
class _Line:
    text: str
    style: _Style


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text: str, style: _Style) -> list[str]:
    width = int((PAGE_WIDTH - 2 * MARGIN) / (style.size * AVG_CHAR_EM))
    indent = "  " if text.startswith(("- ", "* ")) else ""
    return textwrap.wrap(text, width=width, subsequent_indent=indent) or [""]


def _lines(source: str) -> tuple[str, list[_Line]]:
    title = ""
    lines: list[_Line] = []
    for number, raw in enumerate(source.splitlines(), start=1):
        if not raw.isascii():
            raise ValueError(f"line {number} contains non-ASCII characters")
        text = raw.rstrip()
        if text.startswith("# "):
            title = text[2:].strip()
            lines.extend(_Line(part, TITLE) for part in _wrap(title, TITLE))
        elif text.startswith("## "):
            lines.extend(_Line(part, HEADING) for part in _wrap(text[3:].strip(), HEADING))
        elif not text:
            lines.append(_Line("", BODY))
        else:
            lines.extend(_Line(part, BODY) for part in _wrap(text, BODY))
    if not title:
        raise ValueError("source has no '# ' title line")
    return title, lines


def _paginate(lines: list[_Line]) -> list[list[tuple[float, _Line]]]:
    pages: list[list[tuple[float, _Line]]] = [[]]
    top: float = PAGE_HEIGHT - MARGIN
    y = top
    for line in lines:
        if not line.text and y == top:
            continue  # no blank lines at the top of a page
        needed = line.style.space_before + line.style.leading
        if y - needed < MARGIN:
            pages.append([])
            y = top
            if not line.text:
                continue
        y -= needed
        pages[-1].append((y, line))
    return pages


def _content_stream(placed: list[tuple[float, _Line]], page_no: int, page_count: int) -> bytes:
    ops = []
    for y, line in placed:
        if line.text:
            ops.append(
                f"BT /{line.style.font} {line.style.size} Tf 1 0 0 1 {MARGIN} {y:.1f} Tm "
                f"({_escape(line.text)}) Tj ET"
            )
    footer = f"Page {page_no} of {page_count}"
    ops.append(f"BT /F1 8 Tf 1 0 0 1 {MARGIN} {FOOTER_Y} Tm ({footer}) Tj ET")
    return "\n".join(ops).encode("ascii")


def write_pdf(source: str) -> bytes:
    """Render ASCII source text to PDF bytes. Raises ValueError on invalid input."""
    title, lines = _lines(source)
    pages = _paginate(lines)

    # Object numbers: 1 catalog, 2 pages, 3 regular font, 4 bold font, 5 info,
    # then a (page, content) pair per page.
    first_page_obj = 6
    page_refs = [first_page_obj + 2 * i for i in range(len(pages))]
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: (
            f"<< /Type /Pages /Kids [{' '.join(f'{ref} 0 R' for ref in page_refs)}] "
            f"/Count {len(pages)} >>"
        ).encode("ascii"),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
        b"/Encoding /WinAnsiEncoding >>",
        5: f"<< /Title ({_escape(title)}) /Producer (enterprise-ai-brain corpus) >>".encode(
            "ascii"
        ),
    }
    for index, placed in enumerate(pages):
        page_obj = page_refs[index]
        stream = _content_stream(placed, index + 1, len(pages))
        objects[page_obj] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {page_obj + 1} 0 R >>"
        ).encode("ascii")
        objects[page_obj + 1] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode("ascii") + objects[number] + b"\nendobj\n"
    xref_at = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode("ascii")
    for number in range(1, size):
        out += f"{offsets[number]:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer\n<< /Size {size} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    ).encode("ascii")
    return bytes(out)
