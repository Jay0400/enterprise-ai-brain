"""T05: corpus bulk ingest and admin uploads, on real Postgres with the offline embedder."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.auth.sessions import CSRF_HEADER
from app.eval.pdf_writer import write_pdf
from app.eval.retrieval import user_scope
from app.factory import create_app
from app.ingest.parsing import MAX_BYTES
from app.ingest.pipeline import IngestError, ingest_corpus, prepare
from app.llm.fake import HashingEmbeddings
from app.llm.provider import EmbedKind, LLMUnavailableError
from app.retrieval.access import bm25_candidates
from tests.conftest import build_settings, ready_ollama
from tests.integration.conftest import CORPUS, SEED_PASSWORD, IngestedCorpus, TestDatabase
from tests.pdfs import blank_pdf

pytestmark = pytest.mark.integration

ADMIN = "priya.shah@kestrel.example"  # Kestrel admin, operations only
HR_EMPLOYEE = "aisha.rahman@kestrel.example"
NO_GROUPS = "sam.ellis@kestrel.example"
AUDITOR = "tom.becker@kestrel.example"


# ---- bulk ingest ----------------------------------------------------------------------------


def test_corpus_ingest_writes_every_document(
    ingested_corpus: IngestedCorpus, owner_engine: Engine, record_metric: Callable[[str], None]
) -> None:
    manifest, first = ingested_corpus.manifest, ingested_corpus.first_run
    expected = sum(
        len(prepare(Path(d.path).name, (CORPUS / d.path).read_bytes()).chunks)
        for d in manifest.documents
    )
    assert (first.ingested, first.skipped) == (len(manifest.documents), 0)
    assert first.chunks_written == expected
    record_metric(
        f"corpus ingest: {first.ingested} documents, {first.chunks_written} chunks, "
        f"{first.seconds} s (hashing embedder, CI runner)"
    )

    with owner_engine.connect() as conn:
        stats = conn.execute(
            text(
                """
                SELECT count(*) AS chunks,
                       count(*) FILTER (WHERE c.tenant_id <> d.tenant_id
                                          OR c.acl_set_id <> d.acl_set_id) AS mismatched,
                       count(*) FILTER (WHERE c.embedding_model <> 'hashing/hashing-v1')
                           AS other_model,
                       count(DISTINCT d.id) FILTER (WHERE d.ingest_key IS NULL) AS not_marked
                FROM chunks c JOIN documents d ON d.id = c.document_id
                WHERE d.external_id IS NOT NULL
                """
            )
        ).one()
        events = conn.execute(
            text(
                "SELECT count(*), sum((details->>'chunk_count')::int) FROM audit_log "
                "WHERE event_type = 'ingest.document' AND user_id IS NULL"
            )
        ).one()
    assert (stats.chunks, stats.mismatched, stats.other_model, stats.not_marked) == (
        expected,
        0,
        0,
        0,
    )
    assert tuple(events) == (len(manifest.documents), expected)


def _chunk_ids(engine: Engine) -> list[int]:
    with engine.connect() as conn:
        return list(conn.execute(text("SELECT id FROM chunks ORDER BY id")).scalars())


def test_second_ingest_changes_nothing(
    ingested_corpus: IngestedCorpus, app_engine: Engine, owner_engine: Engine
) -> None:
    before = _chunk_ids(owner_engine)
    again = ingest_corpus(app_engine, HashingEmbeddings(), ingested_corpus.manifest, CORPUS)
    assert (again.ingested, again.skipped, again.chunks_written) == (
        0,
        len(ingested_corpus.manifest.documents),
        0,
    )
    assert _chunk_ids(owner_engine) == before


class _OtherModel(HashingEmbeddings):
    model = "hashing-v2"


def test_new_embedding_model_rebuilds_a_document(
    ingested_corpus: IngestedCorpus, app_engine: Engine, owner_engine: Engine
) -> None:
    doc = ingested_corpus.manifest.documents[0]
    one = ingested_corpus.manifest.model_copy(update={"documents": [doc]})
    rebuilt = ingest_corpus(app_engine, _OtherModel(), one, CORPUS)
    assert rebuilt.ingested == 1
    with owner_engine.connect() as conn:
        models = set(
            conn.execute(
                text(
                    "SELECT DISTINCT c.embedding_model FROM chunks c "
                    "JOIN documents d ON d.id = c.document_id WHERE d.external_id = :e"
                ),
                {"e": doc.id},
            ).scalars()
        )
        replaced = conn.execute(
            text(
                "SELECT (details->>'replaced_chunks')::int FROM audit_log "
                "WHERE event_type = 'ingest.document' AND details->>'external_id' = :e "
                "ORDER BY chain_seq DESC LIMIT 1"
            ),
            {"e": doc.id},
        ).scalar_one()
    assert models == {"hashing/hashing-v2"}
    assert replaced == rebuilt.chunks_written
    # Put the shared corpus back on the model the other tests use.
    assert ingest_corpus(app_engine, HashingEmbeddings(), one, CORPUS).ingested == 1


def test_ingest_requires_the_catalog(ingested_corpus: IngestedCorpus, app_engine: Engine) -> None:
    doc = ingested_corpus.manifest.documents[0].model_copy(update={"id": "kf-not-catalogued"})
    missing = ingested_corpus.manifest.model_copy(update={"documents": [doc]})
    with pytest.raises(IngestError, match="catalog"):
        ingest_corpus(app_engine, HashingEmbeddings(), missing, CORPUS)


# ---- uploads --------------------------------------------------------------------------------


class _Failing:
    name = "failing"
    model = "down"

    def embed(self, texts: Sequence[str], kind: EmbedKind) -> list[list[float]]:
        raise LLMUnavailableError(self.name, "provider down", status=503)

    def close(self) -> None:
        pass


def _make_app(db: TestDatabase, embeddings: Any) -> FastAPI:
    return create_app(
        build_settings(db.app_url, session_cookie_secure=False),
        ollama=ready_ollama(),
        embeddings=embeddings,
    )


@pytest.fixture(scope="module")
def app(
    migrated_database: TestDatabase, ingested_corpus: IngestedCorpus, owner_engine: Engine
) -> Iterator[FastAPI]:
    app = _make_app(migrated_database, HashingEmbeddings())
    yield app
    app.state.engine.dispose()
    # Uploaded documents are not in the manifest: remove them so later leak tests see only
    # the corpus (their chunks go with them; their audit rows stay, as they must).
    with owner_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM documents WHERE external_id IS NULL AND uploaded_by IS NOT NULL")
        )


def _login(app: FastAPI, email: str) -> tuple[TestClient, str]:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": email, "password": SEED_PASSWORD})
    assert response.status_code == 204
    return client, client.get("/api/me").json()["csrf_token"]


def _markdown(word: str) -> bytes:
    body = " ".join(f"{word} sentence {i} about depot planning." for i in range(120))
    return f"# Upload {word}\n\n## Section\n\n{body}\n".encode()


def _upload(
    client: TestClient,
    csrf: str | None,
    data: bytes,
    *,
    filename: str = "notes.md",
    visibility: str = "tenant",
    groups: Sequence[str] = (),
    content_type: str = "application/octet-stream",
    **extra: str,
) -> Any:
    headers = {"content-type": content_type}
    if csrf is not None:
        headers[CSRF_HEADER] = csrf
    params: dict[str, Any] = {"filename": filename, "visibility": visibility, **extra}
    if groups:
        params["group"] = list(groups)
    return client.post("/api/admin/documents", params=params, content=data, headers=headers)


def test_admin_upload_is_searchable_by_readers_only(app: FastAPI, owner_engine: Engine) -> None:
    word = f"zq{uuid.uuid4().hex[:10]}"
    admin, csrf = _login(app, ADMIN)
    response = _upload(admin, csrf, _markdown(word), groups=["hr"], visibility="groups")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["title"] == f"Upload {word}"
    assert body["embedding_model"] == "hashing/hashing-v1"
    assert body["chunk_count"] >= 2

    with owner_engine.connect() as conn:
        doc = conn.execute(
            text(
                "SELECT d.tenant_id, d.acl_set_id, d.uploaded_by, d.ingest_key, a.visibility, "
                "u.email AS uploader FROM documents d JOIN acl_sets a ON a.id = d.acl_set_id "
                "JOIN users u ON u.id = d.uploaded_by WHERE d.id = :id"
            ),
            {"id": body["document_id"]},
        ).one()
        chunk_access = {
            (r.tenant_id, r.acl_set_id)
            for r in conn.execute(
                text("SELECT DISTINCT tenant_id, acl_set_id FROM chunks WHERE document_id = :id"),
                {"id": body["document_id"]},
            )
        }
        audit = conn.execute(
            text(
                "SELECT user_id, details FROM audit_log WHERE event_type = 'admin.document_upload' "
                "AND details->>'document_id' = :id"
            ),
            {"id": body["document_id"]},
        ).one()
    assert doc.uploader == ADMIN
    assert doc.visibility == "groups"
    assert doc.ingest_key
    assert chunk_access == {(doc.tenant_id, doc.acl_set_id)}
    assert audit.user_id == doc.uploaded_by
    assert audit.details["chunk_count"] == body["chunk_count"]
    assert audit.details["groups"] == ["hr"]

    listing = admin.get("/api/admin/documents").json()["documents"]
    [row] = [d for d in listing if d["id"] == body["document_id"]]
    assert row["chunk_count"] == body["chunk_count"]
    assert row["ingested_at"]
    assert row["access"]["groups"][0]["slug"] == "hr"

    with app.state.engine.connect() as conn:
        for email, can_read in [(HR_EMPLOYEE, True), (NO_GROUPS, False), (ADMIN, False)]:
            hits = bm25_candidates(conn, user_scope(conn, email), word, 10)
            assert bool(hits) is can_read, email


def test_pdf_upload_keeps_page_numbers(app: FastAPI, owner_engine: Engine) -> None:
    admin, csrf = _login(app, ADMIN)
    body = "\n\n".join(f"Paragraph {i} {uuid.uuid4().hex} " + "word " * 60 for i in range(30))
    response = _upload(admin, csrf, write_pdf(f"# Handbook\n\n{body}\n"), filename="h.pdf")
    assert response.status_code == 201, response.text
    with owner_engine.connect() as conn:
        pages = set(
            conn.execute(
                text("SELECT DISTINCT page FROM chunks WHERE document_id = :id"),
                {"id": response.json()["document_id"]},
            ).scalars()
        )
    assert len(pages) > 1
    assert None not in pages


@pytest.mark.parametrize(
    ("filename", "data", "kwargs", "status"),
    [
        ("big.txt", b"a" * (MAX_BYTES + 1), {}, 413),
        ("tool.exe", b"MZ binary", {}, 415),
        ("fake.pdf", b"not really a pdf", {}, 415),
        ("form.md", b"# x", {"content_type": "multipart/form-data; boundary=x"}, 415),
        ("scan.pdf", blank_pdf(2), {}, 422),
        ("x.md", b"# Doc\n\nsome text", {"visibility": "groups", "groups": ["no-such-group"]}, 422),
        ("x.md", b"# Doc\n\nsome text", {"visibility": "tenant", "groups": ["hr"]}, 422),
        ("x.md", b"# Doc\n\nsome text", {"visibility": "groups"}, 422),
        ("x.md", b"# Doc\n\nsome text", {"tenant_id": "2"}, 422),
        ("../../etc/passwd.md", b"# Doc\n\nsome text", {}, 422),
    ],
)
def test_rejected_uploads(
    app: FastAPI, filename: str, data: bytes, kwargs: dict[str, Any], status: int
) -> None:
    admin, csrf = _login(app, ADMIN)
    response = _upload(admin, csrf, data, filename=filename, **kwargs)
    assert response.status_code == status, response.text
    assert set(response.json()["error"]) >= {"code", "message", "request_id"}


def test_duplicate_upload_is_409(app: FastAPI) -> None:
    admin, csrf = _login(app, ADMIN)
    data = _markdown(f"dup{uuid.uuid4().hex[:8]}")
    assert _upload(admin, csrf, data).status_code == 201
    assert _upload(admin, csrf, data, filename="renamed.md").status_code == 409


def test_corpus_file_upload_is_a_duplicate(app: FastAPI, ingested_corpus: IngestedCorpus) -> None:
    doc = next(d for d in ingested_corpus.manifest.documents if d.tenant == "kestrel")
    admin, csrf = _login(app, ADMIN)
    response = _upload(admin, csrf, (CORPUS / doc.path).read_bytes(), filename="copy.md")
    assert response.status_code == 409


@pytest.mark.parametrize("email", [NO_GROUPS, AUDITOR])
def test_non_admins_cannot_upload(app: FastAPI, email: str) -> None:
    client, csrf = _login(app, email)
    assert _upload(client, csrf, _markdown("nope")).status_code == 403
    assert client.get("/api/admin/groups").status_code == 403


def test_upload_needs_csrf(app: FastAPI) -> None:
    admin, _csrf = _login(app, ADMIN)
    assert _upload(admin, None, _markdown("nocsrf")).status_code == 403


def test_embedding_failure_rolls_back_everything(
    migrated_database: TestDatabase, ingested_corpus: IngestedCorpus, owner_engine: Engine
) -> None:
    failing = _make_app(migrated_database, _Failing())
    try:
        admin, csrf = _login(failing, ADMIN)
        word = f"fail{uuid.uuid4().hex[:8]}"
        response = _upload(admin, csrf, _markdown(word))
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "service_unavailable"
    finally:
        failing.state.engine.dispose()
    with owner_engine.connect() as conn:
        documents = conn.execute(
            text("SELECT count(*) FROM documents WHERE title = :t"), {"t": f"Upload {word}"}
        ).scalar_one()
        events = conn.execute(
            text(
                "SELECT count(*) FROM audit_log WHERE event_type = 'admin.document_upload' "
                "AND details->>'title' = :t"
            ),
            {"t": f"Upload {word}"},
        ).scalar_one()
    assert (documents, events) == (0, 0)


def test_admin_groups_are_the_tenants_own(app: FastAPI, ingested_corpus: IngestedCorpus) -> None:
    admin, _csrf = _login(app, ADMIN)
    response = admin.get("/api/admin/groups")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    kestrel = next(t for t in ingested_corpus.manifest.tenants if t.slug == "kestrel")
    assert {g["slug"] for g in response.json()["groups"]} == {g.slug for g in kestrel.groups}
