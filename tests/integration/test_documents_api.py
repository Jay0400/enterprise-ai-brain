"""Document catalog, access-filtered document lists, the admin list and the audit list.

Uses the real corpus: every seeded user logs in and must see exactly the documents the
manifest says they may read. This is the first leak matrix (metadata level); T06/T07 extend it
to search results.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.catalog import CatalogError, load_catalog
from app.db.seed import seed
from app.eval.corpus import Manifest, User, load_manifest
from app.factory import create_app
from tests.conftest import build_settings, ready_ollama
from tests.integration.conftest import SEED_PASSWORD, TestDatabase

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


@pytest.fixture(scope="module")
def manifest(owner_engine: Engine) -> Manifest:
    manifest = load_manifest(CORPUS)
    seed(owner_engine, manifest, SEED_PASSWORD)
    load_catalog(owner_engine, manifest, CORPUS)
    return manifest


@pytest.fixture(scope="module")
def app(migrated_database: TestDatabase, manifest: Manifest) -> Iterator[FastAPI]:
    app = create_app(
        build_settings(migrated_database.app_url, session_cookie_secure=False),
        ollama=ready_ollama(),
    )
    yield app
    app.state.engine.dispose()


def _users(manifest: Manifest) -> list[tuple[str, User]]:
    return [(t.slug, u) for t in manifest.tenants for u in t.users]


def _expected_filenames(manifest: Manifest, tenant: str, user: User) -> set[str]:
    return {
        Path(d.path).name
        for d in manifest.documents
        if d.tenant == tenant and (d.visibility == "tenant" or set(d.groups) & set(user.groups))
    }


def _client(app: FastAPI, email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": email, "password": SEED_PASSWORD})
    assert response.status_code == 204
    return client


def _filenames(response: Any) -> set[str]:
    assert response.status_code == 200, response.text
    return {d["filename"] for d in response.json()["documents"]}


# ---- catalog ------------------------------------------------------------------------------


def test_catalog_is_idempotent(owner_engine: Engine, manifest: Manifest) -> None:
    result = load_catalog(owner_engine, manifest, CORPUS)
    assert (result.created, result.updated, result.unchanged) == (0, 0, len(manifest.documents))


def test_catalog_refuses_files_that_do_not_match_their_checksum(
    owner_engine: Engine, manifest: Manifest, tmp_path: Path
) -> None:
    copy = tmp_path / "corpus"
    shutil.copytree(CORPUS, copy)
    victim = copy / manifest.documents[0].path
    victim.write_bytes(victim.read_bytes() + b"\ntampered\n")

    with pytest.raises(CatalogError, match="frozen checksum"):
        load_catalog(owner_engine, manifest, copy)


# ---- GET /api/documents: the leak matrix --------------------------------------------------


@pytest.mark.parametrize("index", range(14))
def test_every_user_sees_exactly_their_readable_documents(
    app: FastAPI, manifest: Manifest, index: int
) -> None:
    tenant, user = _users(manifest)[index]
    with _client(app, user.email) as client:
        seen = _filenames(client.get("/api/documents"))

    assert seen == _expected_filenames(manifest, tenant, user)


def test_documents_list_describes_access(app: FastAPI, manifest: Manifest) -> None:
    tenant = manifest.tenants[0]
    hr_user = next(u for u in tenant.users if u.groups == ["hr"])
    with _client(app, hr_user.email) as client:
        documents = client.get("/api/documents").json()["documents"]

    visibilities = {d["access"]["visibility"] for d in documents}
    assert visibilities == {"tenant", "groups"}
    for doc in documents:
        if doc["access"]["visibility"] == "tenant":
            assert doc["access"]["groups"] == []
        else:
            assert "hr" in {g["slug"] for g in doc["access"]["groups"]}


def test_documents_list_requires_a_session(app: FastAPI) -> None:
    with TestClient(app) as client:
        assert client.get("/api/documents").status_code == 401


# ---- GET /api/admin/documents -------------------------------------------------------------


def test_admin_sees_every_document_in_their_own_tenant_only(
    app: FastAPI, manifest: Manifest
) -> None:
    for tenant in manifest.tenants:
        admin = next(u for u in tenant.users if u.role == "admin")
        with _client(app, admin.email) as client:
            seen = _filenames(client.get("/api/admin/documents"))
            readable = _filenames(client.get("/api/documents"))
        expected = {Path(d.path).name for d in manifest.documents if d.tenant == tenant.slug}
        assert seen == expected
        assert readable < seen  # listing everything is not a read bypass


@pytest.mark.parametrize("role", ["employee", "auditor"])
def test_admin_document_list_is_admin_only(app: FastAPI, manifest: Manifest, role: str) -> None:
    user = next(u for u in manifest.tenants[0].users if u.role == role)
    with _client(app, user.email) as client:
        assert client.get("/api/admin/documents").status_code == 403


# ---- GET /api/audit -----------------------------------------------------------------------


def test_auditor_sees_only_their_own_tenants_events(app: FastAPI, manifest: Manifest) -> None:
    kestrel, brightwater = manifest.tenants[0], manifest.tenants[1]
    # Generate events in both tenants.
    for tenant in (kestrel, brightwater):
        for user in tenant.users[:3]:
            _client(app, user.email).close()

    auditor = next(u for u in kestrel.users if u.role == "auditor")
    with _client(app, auditor.email) as client:
        response = client.get("/api/audit")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    events = response.json()["events"]
    kestrel_emails = {u.email for u in kestrel.users}
    assert events, "expected the logins above to be audited"
    assert {e["user"]["email"] for e in events if e["user"]} <= kestrel_emails
    assert {e["event_type"] for e in events} >= {"auth.login_success"}
    times = [e["occurred_at"] for e in events]
    assert times == sorted(times, reverse=True)  # newest first


def test_audit_events_carry_their_chain_position(app: FastAPI, manifest: Manifest) -> None:
    auditor = next(u for u in manifest.tenants[0].users if u.role == "auditor")
    with _client(app, auditor.email) as client:
        events = client.get("/api/audit").json()["events"]
    seqs = [e["chain_seq"] for e in events]
    assert seqs == sorted(seqs, reverse=True)
    assert all(len(e["row_hash"]) == 64 for e in events)


@pytest.mark.parametrize("role", ["auditor", "admin"])
def test_auditors_and_admins_can_verify_their_tenants_chain(
    app: FastAPI, manifest: Manifest, role: str
) -> None:
    user = next(u for u in manifest.tenants[1].users if u.role == role)
    with _client(app, user.email) as client:
        listed = client.get("/api/audit?limit=1").json()["events"]
        response = client.get("/api/audit/verify")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    report = response.json()
    assert report["verified"] is True
    assert report["first_bad_seq"] is None
    assert report["problem"] is None
    # The verified head is this tenant's newest event, and its count matches its position.
    assert report["head_hash"] == listed[0]["row_hash"]
    assert report["rows"] == listed[0]["chain_seq"]


@pytest.mark.parametrize("path", ["/api/audit", "/api/audit/verify"])
def test_the_ledger_is_closed_to_employees(app: FastAPI, manifest: Manifest, path: str) -> None:
    user = next(u for u in manifest.tenants[0].users if u.role == "employee")
    with _client(app, user.email) as client:
        assert client.get(path).status_code == 403


def test_admins_read_only_their_own_tenants_ledger(app: FastAPI, manifest: Manifest) -> None:
    kestrel, brightwater = manifest.tenants[0], manifest.tenants[1]
    _client(app, brightwater.users[0].email).close()
    admin = next(u for u in kestrel.users if u.role == "admin")
    with _client(app, admin.email) as client:
        events = client.get("/api/audit").json()["events"]
    assert {e["user"]["email"] for e in events if e["user"]} <= {u.email for u in kestrel.users}


@pytest.mark.parametrize("limit", ["0", "201", "abc"])
def test_audit_limit_is_validated(app: FastAPI, manifest: Manifest, limit: str) -> None:
    auditor = next(u for u in manifest.tenants[0].users if u.role == "auditor")
    with _client(app, auditor.email) as client:
        assert client.get(f"/api/audit?limit={limit}").status_code == 422
