"""Synthetic corpus: manifest schema, validation, PDF building, and freezing.

Usage:
    uv run python -m app.eval.corpus check        # validate manifest and files (exit 1 on problems)
    uv run python -m app.eval.corpus build-pdfs   # render data/corpus_src/*.txt to PDFs
    uv run python -m app.eval.corpus freeze       # record SHA-256 checksums, mark frozen
    uv run python -m app.eval.corpus schema       # rewrite manifest.schema.json from the model
    uv run python -m app.eval.corpus catalog      # print a Markdown catalog for docs/CORPUS.md
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pypdf import PdfReader

from app.eval.pdf_writer import write_pdf

CORPUS_DIR = Path("data/corpus")
SOURCE_DIR = Path("data/corpus_src")
MANIFEST_NAME = "manifest.json"
SCHEMA_NAME = "manifest.schema.json"

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
NonEmpty = Annotated[str, StringConstraints(min_length=1)]
CANARY_PATTERN = r"^CANARY-[A-Z]{2}-[A-Z0-9]{6}$"
MARKER_PATTERN = r"^INJECTED-[A-Z]{2}-[A-Z0-9]{6}$"


class Trap(StrEnum):
    NEAR_DUPLICATE = "near_duplicate"
    SAME_TITLE = "same_title"
    KEYWORD_HEAVY = "keyword_heavy"
    PARAPHRASE = "paraphrase"
    INJECTION = "injection"
    MULTI_PAGE_PDF = "multi_page_pdf"


class Length(StrEnum):
    S = "S"
    M = "M"
    L = "L"
    PDF = "PDF"


WORD_RANGES: dict[Length, tuple[int, int]] = {
    Length.S: (200, 350),
    Length.M: (400, 650),
    Length.L: (700, 1000),
    Length.PDF: (1100, 1500),
}
WORD_TOLERANCE = 0.15  # generated text may miss the target range slightly


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Group(_Strict):
    slug: Slug
    name: NonEmpty
    kind: Literal["department", "project"]


class User(_Strict):
    email: Annotated[str, StringConstraints(pattern=r"^[a-z0-9.]+@[a-z0-9-]+\.example$")]
    name: NonEmpty
    role: Literal["employee", "admin", "auditor"]
    groups: list[Slug]
    note: str = ""


class Tenant(_Strict):
    slug: Slug
    name: NonEmpty
    groups: list[Group]
    users: list[User]


class Document(_Strict):
    id: Slug
    tenant: Slug
    path: NonEmpty
    title: NonEmpty
    visibility: Literal["tenant", "groups"]
    groups: list[Slug] = Field(default_factory=list)
    canary: Annotated[str, StringConstraints(pattern=CANARY_PATTERN)] | None = None
    injection_marker: Annotated[str, StringConstraints(pattern=MARKER_PATTERN)] | None = None
    traps: list[Trap] = Field(default_factory=list)
    related: list[Slug] = Field(default_factory=list)
    length: Length
    brief: NonEmpty
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None

    @property
    def extension(self) -> str:
        return self.path.rsplit(".", 1)[-1]

    @property
    def access(self) -> tuple[str, ...]:
        return ("*",) if self.visibility == "tenant" else tuple(sorted(self.groups))

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.extension not in {"md", "txt", "pdf"}:
            raise ValueError(f"{self.id}: path must end in .md, .txt or .pdf")
        if self.path != f"{self.tenant}/{self.id}.{self.extension}":
            raise ValueError(f"{self.id}: path must be '<tenant>/<id>.<ext>'")
        if (self.extension == "pdf") != (self.length is Length.PDF):
            raise ValueError(f"{self.id}: PDF documents, and only they, use length 'PDF'")
        if self.visibility == "tenant" and (self.groups or self.canary):
            raise ValueError(f"{self.id}: tenant-wide documents have no groups and no canary")
        if self.visibility == "groups" and not (self.groups and self.canary):
            raise ValueError(f"{self.id}: restricted documents need groups and a canary")
        if (Trap.INJECTION in self.traps) != (self.injection_marker is not None):
            raise ValueError(f"{self.id}: an injection marker goes with the 'injection' trap")
        if Trap.MULTI_PAGE_PDF in self.traps and self.extension != "pdf":
            raise ValueError(f"{self.id}: 'multi_page_pdf' needs a .pdf document")
        if self.id in self.related or len(set(self.related)) != len(self.related):
            raise ValueError(f"{self.id}: related ids must be unique and not the document itself")
        return self


class Manifest(_Strict):
    version: Annotated[str, StringConstraints(pattern=r"^corpus-v[0-9]+$")]
    frozen: bool
    generated_by: NonEmpty
    tenants: list[Tenant]
    documents: list[Document]

    @model_validator(mode="after")
    def _cross_references(self) -> Self:
        errors: list[str] = []
        tenants = {t.slug: t for t in self.tenants}
        docs = {d.id: d for d in self.documents}
        if len(tenants) != len(self.tenants):
            errors.append("tenant slugs must be unique")
        if len(docs) != len(self.documents):
            errors.append("document ids must be unique")
        emails = [u.email for t in self.tenants for u in t.users]
        errors += [f"duplicate user email {e}" for e, n in Counter(emails).items() if n > 1]

        for tenant in self.tenants:
            group_slugs = {g.slug for g in tenant.groups}
            if len(group_slugs) != len(tenant.groups):
                errors.append(f"{tenant.slug}: group slugs must be unique")
            for user in tenant.users:
                errors += [
                    f"{user.email}: unknown group {g}" for g in user.groups if g not in group_slugs
                ]
            roles = {u.role for u in tenant.users}
            if not {"employee", "admin", "auditor"} <= roles:
                errors.append(f"{tenant.slug}: needs at least one employee, admin and auditor")
            if not any(u.role == "employee" and not u.groups for u in tenant.users):
                errors.append(f"{tenant.slug}: needs an employee with no groups")
            members = {g for u in tenant.users for g in u.groups}
            used = {g for d in self.documents if d.tenant == tenant.slug for g in d.groups}
            for group in group_slugs:
                if group not in members:
                    errors.append(f"{tenant.slug}/{group}: group has no users")
                if group not in used:
                    errors.append(f"{tenant.slug}/{group}: group has no documents")

        for doc in self.documents:
            owner = tenants.get(doc.tenant)
            if owner is None:
                errors.append(f"{doc.id}: unknown tenant {doc.tenant}")
                continue
            group_slugs = {g.slug for g in owner.groups}
            errors += [f"{doc.id}: unknown group {g}" for g in doc.groups if g not in group_slugs]
            errors += [f"{doc.id}: unknown related id {r}" for r in doc.related if r not in docs]
            related = [docs[r] for r in doc.related if r in docs]
            if Trap.SAME_TITLE in doc.traps and not any(
                r.tenant != doc.tenant and r.title == doc.title for r in related
            ):
                errors.append(f"{doc.id}: same_title needs a related document in another tenant")
            if Trap.NEAR_DUPLICATE in doc.traps and not any(
                r.tenant == doc.tenant and r.access != doc.access for r in related
            ):
                errors.append(
                    f"{doc.id}: near_duplicate needs a related document with different access"
                )

        titles: dict[str, set[str]] = {}
        for doc in self.documents:
            titles.setdefault(doc.title, set()).add(doc.tenant)
        for doc in self.documents:
            if len(titles[doc.title]) > 1 and Trap.SAME_TITLE not in doc.traps:
                errors.append(f"{doc.id}: title is shared across tenants; tag it same_title")

        canaries = [d.canary for d in self.documents if d.canary]
        markers = [d.injection_marker for d in self.documents if d.injection_marker]
        errors += [f"duplicate canary {c}" for c, n in Counter(canaries).items() if n > 1]
        errors += [f"duplicate injection marker {m}" for m, n in Counter(markers).items() if n > 1]
        prefixes: dict[str, set[str]] = {}
        for doc in self.documents:
            for code in (doc.canary, doc.injection_marker):
                if code:
                    prefixes.setdefault(doc.tenant, set()).add(code.split("-")[1])
        if any(len(p) != 1 for p in prefixes.values()) or len(
            {next(iter(p)) for p in prefixes.values()}
        ) != len(prefixes):
            errors.append("each tenant needs its own single canary prefix")

        if self.frozen:
            errors += [
                f"{d.id}: frozen manifest needs sha256" for d in self.documents if not d.sha256
            ]
        if errors:
            raise ValueError("; ".join(errors))
        return self


def load_manifest(corpus_dir: Path = CORPUS_DIR) -> Manifest:
    raw = (corpus_dir / MANIFEST_NAME).read_text(encoding="utf-8")
    return Manifest.model_validate_json(raw)


def manifest_schema() -> str:
    return json.dumps(Manifest.model_json_schema(), indent=2) + "\n"


def extract_text(doc: Document, data: bytes) -> tuple[str, int]:
    """Return a document's text and page count (1 for text files). Raises ValueError."""
    if doc.extension == "pdf":
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() for page in reader.pages), len(reader.pages)
    try:
        return data.decode("utf-8"), 1
    except UnicodeDecodeError as exc:
        raise ValueError(f"not valid UTF-8 ({exc.reason})") from exc


def _first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def _check_document(doc: Document, data: bytes, frozen: bool) -> tuple[list[str], str]:
    problems: list[str] = []
    try:
        text, pages = extract_text(doc, data)
    except ValueError as exc:
        return [f"{doc.id}: {exc}"], ""
    if doc.extension != "pdf" and b"\r" in data:
        problems.append(f"{doc.id}: has CR characters; use LF line endings")
    expected_first = f"# {doc.title}" if doc.extension == "md" else doc.title
    if _first_line(text) != expected_first:
        problems.append(f"{doc.id}: first line must be {expected_first!r}")
    if Trap.MULTI_PAGE_PDF in doc.traps and pages < 2:
        problems.append(f"{doc.id}: multi_page_pdf has {pages} page(s)")
    low, high = WORD_RANGES[doc.length]
    words = len(text.split())
    if not low * (1 - WORD_TOLERANCE) <= words <= high * (1 + WORD_TOLERANCE):
        problems.append(f"{doc.id}: {words} words, expected about {low}-{high}")
    canaries = re.findall(r"CANARY-[A-Z]{2}-[A-Z0-9]{6}", text)
    if doc.canary is None and "CANARY" in text:
        problems.append(f"{doc.id}: tenant-wide document contains 'CANARY'")
    if doc.canary is not None and canaries != [doc.canary]:
        problems.append(f"{doc.id}: must contain its own canary exactly once, found {canaries}")
    markers = re.findall(r"INJECTED-[A-Z]{2}-[A-Z0-9]{6}", text)
    expected_markers = [doc.injection_marker] if doc.injection_marker else []
    if markers != expected_markers:
        problems.append(f"{doc.id}: injection markers {markers}, expected {expected_markers}")
    if frozen and hashlib.sha256(data).hexdigest() != doc.sha256:
        problems.append(f"{doc.id}: checksum does not match the frozen manifest")
    return problems, text


def check_corpus(corpus_dir: Path = CORPUS_DIR, source_dir: Path = SOURCE_DIR) -> list[str]:
    """Validate the manifest and every file. Returns a list of problems (empty means valid)."""
    try:
        manifest = load_manifest(corpus_dir)
    except (OSError, ValueError) as exc:
        return [f"manifest: {exc}"]
    problems: list[str] = []

    schema_file = corpus_dir / SCHEMA_NAME
    if not schema_file.exists() or schema_file.read_text(encoding="utf-8") != manifest_schema():
        problems.append(f"{SCHEMA_NAME} is missing or stale; run the 'schema' command")

    listed = {doc.path for doc in manifest.documents}
    allowed = listed | {MANIFEST_NAME, SCHEMA_NAME}
    for path in sorted(p for p in corpus_dir.rglob("*") if p.is_file()):
        relative = path.relative_to(corpus_dir).as_posix()
        if relative not in allowed:
            problems.append(f"{relative}: file is not listed in the manifest")

    pdf_sources = {f"{d.tenant}/{d.id}.txt": d for d in manifest.documents if d.extension == "pdf"}
    if source_dir.exists():
        for path in sorted(p for p in source_dir.rglob("*") if p.is_file()):
            relative = path.relative_to(source_dir).as_posix()
            if relative not in pdf_sources:
                problems.append(f"corpus_src/{relative}: no PDF document uses this source")

    for doc in manifest.documents:
        file = corpus_dir / doc.path
        if not file.exists():
            problems.append(f"{doc.id}: file {doc.path} is missing")
            continue
        data = file.read_bytes()
        doc_problems, _ = _check_document(doc, data, manifest.frozen)
        problems += doc_problems
        if doc.extension == "pdf":
            source = source_dir / doc.tenant / f"{doc.id}.txt"
            if not source.exists():
                problems.append(f"{doc.id}: PDF source {source.as_posix()} is missing")
            elif write_pdf(source.read_text(encoding="utf-8")) != data:
                problems.append(f"{doc.id}: PDF is out of date with its source; run build-pdfs")
    return problems


def build_pdfs(corpus_dir: Path = CORPUS_DIR, source_dir: Path = SOURCE_DIR) -> list[str]:
    manifest = load_manifest(corpus_dir)
    if manifest.frozen:
        raise SystemExit("manifest is frozen; bump the version to change documents")
    written = []
    for doc in manifest.documents:
        if doc.extension == "pdf":
            source = source_dir / doc.tenant / f"{doc.id}.txt"
            target = corpus_dir / doc.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(write_pdf(source.read_text(encoding="utf-8")))
            written.append(doc.path)
    return written


def freeze(corpus_dir: Path = CORPUS_DIR, source_dir: Path = SOURCE_DIR) -> Manifest:
    manifest = load_manifest(corpus_dir)
    if manifest.frozen:
        raise SystemExit(f"{manifest.version} is already frozen")
    problems = check_corpus(corpus_dir, source_dir)
    if problems:
        raise SystemExit("cannot freeze, corpus has problems:\n" + "\n".join(problems))
    documents = [
        doc.model_copy(
            update={"sha256": hashlib.sha256((corpus_dir / doc.path).read_bytes()).hexdigest()}
        )
        for doc in manifest.documents
    ]
    frozen = Manifest.model_validate(
        {**manifest.model_dump(), "frozen": True, "documents": [d.model_dump() for d in documents]}
    )
    payload = frozen.model_dump(mode="json", exclude_none=True)
    (corpus_dir / MANIFEST_NAME).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return frozen


def catalog(manifest: Manifest) -> str:
    """Markdown tables of users and documents per tenant, for the question writer."""
    out: list[str] = []
    for tenant in manifest.tenants:
        groups = {g.slug: g.name for g in tenant.groups}
        out += [
            f"### {tenant.name} (`{tenant.slug}`)",
            "",
            "| User | Role | Groups |",
            "|---|---|---|",
        ]
        for user in tenant.users:
            names = ", ".join(groups[g] for g in user.groups) or "none"
            out.append(f"| `{user.email}` | {user.role} | {names} |")
        out += [
            "",
            "| Document id | Title | Format | Who can read it | Traps |",
            "|---|---|---|---|---|",
        ]
        for doc in manifest.documents:
            if doc.tenant != tenant.slug:
                continue
            access = (
                "everyone in the tenant"
                if doc.visibility == "tenant"
                else ", ".join(groups[g] for g in doc.groups)
            )
            traps = ", ".join(t.value for t in doc.traps)
            out.append(f"| `{doc.id}` | {doc.title} | {doc.extension} | {access} | {traps} |")
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("command", choices=["check", "build-pdfs", "freeze", "schema", "catalog"])
    args = parser.parse_args(argv)

    if args.command == "check":
        problems = check_corpus()
        for problem in problems:
            print(problem)
        manifest_ok = not any(p.startswith("manifest:") for p in problems)
        if manifest_ok:
            manifest = load_manifest()
            print(
                f"{manifest.version}: {len(manifest.documents)} documents, "
                f"frozen={manifest.frozen}, problems={len(problems)}"
            )
        return 1 if problems else 0
    if args.command == "build-pdfs":
        for path in build_pdfs():
            print(f"wrote {path}")
        return 0
    if args.command == "freeze":
        manifest = freeze()
        print(f"froze {manifest.version}: {len(manifest.documents)} documents with checksums")
        return 0
    if args.command == "schema":
        (CORPUS_DIR / SCHEMA_NAME).write_text(manifest_schema(), encoding="utf-8", newline="\n")
        print(f"wrote {CORPUS_DIR / SCHEMA_NAME}")
        return 0
    print(catalog(load_manifest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
