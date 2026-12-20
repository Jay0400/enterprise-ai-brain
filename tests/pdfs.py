"""Small PDF builders for tests (no new dependency)."""

from __future__ import annotations


def blank_pdf(pages: int) -> bytes:
    """A valid PDF with `pages` empty pages: no extractable text."""
    objects: dict[int, bytes] = {1: b"<< /Type /Catalog /Pages 2 0 R >>"}
    refs = [3 + 2 * i for i in range(pages)]
    objects[2] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{r} 0 R' for r in refs)}] /Count {pages} >>"
    ).encode()
    for ref in refs:
        objects[ref] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {ref + 1} 0 R >>"
        ).encode()
        objects[ref + 1] = b"<< /Length 0 >>\nstream\n\nendstream"
    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    xref = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for number in range(1, size):
        out += f"{offsets[number]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
