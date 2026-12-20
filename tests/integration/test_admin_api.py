"""T10: admin users, groups, document access and deletion, and the blast-radius preview.

Everything runs in a throwaway tenant ("org") with its own users, groups and uploaded documents,
so access changes here never disturb the corpus tenants the leak tests use as their oracle.
Revocation is checked through the real retrievers (BM25 and vector), not the admin API.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.auth.passwords import hash_password
from app.auth.sessions import CSRF_HEADER
from app.eval.retrieval import user_scope
from app.factory import create_app
from app.llm.fake import HashingEmbeddings
from app.retrieval.retriever import retrieve
from tests.conftest import build_settings, ready_ollama
from tests.integration.conftest import SEED_PASSWORD, IngestedCorpus, TestDatabase

pytestmark = pytest.mark.integration

EMBEDDER = HashingEmbeddings()
GROUPS = ("ops", "finance", "legal")


@dataclass(frozen=True)
class Org:
    id: int
    slug: str
    emails: dict[str, str]  # admin, alice (ops), bob (finance), carol (no groups), auditor
    user_ids: dict[str, int]


@pytest.fixture(scope="module")
def org(owner_engine: Engine, migrated_database: TestDatabase) -> Org:
    slug = f"org-{uuid.uuid4().hex[:8]}"
    password_hash = hash_password(SEED_PASSWORD)
    people = {
        "admin": ("admin", ()),
        "alice": ("employee", ("ops",)),
        "bob": ("employee", ("finance",)),
        "carol": ("employee", ()),
        "auditor": ("auditor", ()),
    }
    with owner_engine.begin() as conn:
        tenant_id = conn.execute(
            text("INSERT INTO tenants (slug, name) VALUES (:s, :s) RETURNING id"), {"s": slug}
        ).scalar_one()
        group_ids = {
            g: conn.execute(
                text(
                    "INSERT INTO groups (tenant_id, slug, name, kind) "
                    "VALUES (:t, :s, :n, 'department') RETURNING id"
                ),
                {"t": tenant_id, "s": g, "n": g.title()},
            ).scalar_one()
            for g in GROUPS
        }
        emails, user_ids = {}, {}
        for key, (role, groups) in people.items():
            email = f"{key}@{slug}.example"
            user_id = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, email, name, password_hash, role) "
                    "VALUES (:t, :e, :n, :h, :r) RETURNING id"
                ),
                {"t": tenant_id, "e": email, "n": key.title(), "h": password_hash, "r": role},
            ).scalar_one()
            for g in groups:
                conn.execute(
                    text(
                        "INSERT INTO user_groups (tenant_id, user_id, group_id) VALUES (:t, :u, :g)"
                    ),
                    {"t": tenant_id, "u": user_id, "g": group_ids[g]},
                )
            emails[key], user_ids[key] = email, user_id
    return Org(tenant_id, slug, emails, user_ids)


@pytest.fixture(scope="module")
def app(migrated_database: TestDatabase, ingested_corpus: IngestedCorpus) -> Iterator[FastAPI]:
    app = create_app(
        build_settings(migrated_database.app_url, session_cookie_secure=False),
        ollama=ready_ollama(),
        embeddings=HashingEmbeddings(),
    )
    yield app
    app.state.engine.dispose()


def _login(app: FastAPI, email: str, password: str = SEED_PASSWORD) -> tuple[TestClient, str]:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 204, email
    return client, client.get("/api/me").json()["csrf_token"]


@pytest.fixture
def admin(app: FastAPI, org: Org) -> tuple[TestClient, dict[str, str]]:
    client, csrf = _login(app, org.emails["admin"])
    return client, {CSRF_HEADER: csrf}


def _upload(
    admin: tuple[TestClient, dict[str, str]], visibility: str, *groups: str
) -> tuple[UUID, str]:
    """Upload a document with a unique word in every sentence; returns (id, word)."""
    client, headers = admin
    word = f"zq{uuid.uuid4().hex[:10]}"
    body = " ".join(f"{word} note {i} about the quarterly depot schedule." for i in range(150))
    params: dict[str, Any] = {"filename": f"{word}.md", "visibility": visibility}
    if groups:
        params["group"] = list(groups)
    response = client.post(
        "/api/admin/documents",
        params=params,
        content=f"# Doc {word}\n\n{body}\n".encode(),
        headers={**headers, "content-type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["document_id"]), word


def _visible(engine: Engine, email: str, query: str) -> set[UUID]:
    """Documents whose chunks this user's BM25 or vector search returns (top 50 each)."""
    with engine.connect() as conn:
        scope = user_scope(conn, email)
        return {
            hit.document_id
            for mode in ("bm25", "vector")
            for hit in retrieve(
                conn, scope, query, EMBEDDER, mode=mode, candidates=50, top_k=50
            ).hits
        }


def _names(people: list[dict[str, Any]]) -> list[str]:
    return [p["name"] for p in people]


def _audit(engine: Engine, audit_id: int) -> Any:
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM audit_log WHERE id = :i"), {"i": audit_id}).one()


# ---- blast radius + revocation ---------------------------------------------------------------


def test_preview_predicts_the_change_and_revocation_is_immediate(
    app: FastAPI, org: Org, admin: tuple[TestClient, dict[str, str]], app_engine: Engine
) -> None:
    doc_id, word = _upload(admin, "groups", "ops")
    alice, bob = org.emails["alice"], org.emails["bob"]
    assert doc_id in _visible(app_engine, alice, word)
    assert doc_id not in _visible(app_engine, bob, word)
    client, headers = admin
    change = {"visibility": "groups", "groups": ["finance"]}

    with app_engine.connect() as conn:
        audit_rows = conn.execute(text("SELECT count(*) FROM audit_log")).scalar_one()
    preview = client.post(
        "/api/admin/acl/preview",
        json={"change": "document_access", "document_id": str(doc_id), **change},
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    impact = preview.json()
    assert _names(impact["users_losing"]) == ["Alice"]
    assert _names(impact["users_gaining"]) == ["Bob"]
    assert [d["id"] for d in impact["documents_revoked"]] == [str(doc_id)]
    assert impact["chunks_revoked"] == impact["chunks_unlocked"] > 0
    with app_engine.connect() as conn:  # the preview wrote nothing
        assert conn.execute(text("SELECT count(*) FROM audit_log")).scalar_one() == audit_rows
    assert doc_id in _visible(app_engine, alice, word)

    applied = client.patch(f"/api/admin/documents/{doc_id}/access", json=change, headers=headers)
    assert applied.status_code == 200, applied.text
    assert applied.json()["impact"] == impact
    assert applied.json()["groups"] == ["finance"]

    # The very next search: the former reader sees nothing from it, the new reader does.
    assert doc_id not in _visible(app_engine, alice, word)
    assert doc_id in _visible(app_engine, bob, word)
    with app_engine.connect() as conn:
        mismatched = conn.execute(
            text(
                "SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.document_id "
                "WHERE d.id = :d AND c.acl_set_id <> d.acl_set_id"
            ),
            {"d": doc_id},
        ).scalar_one()
    assert mismatched == 0

    row = _audit(app_engine, applied.json()["audit_id"])
    assert row.event_type == "admin.document_access_change"
    assert row.user_id == org.user_ids["admin"]
    assert row.details["before"] == {"visibility": "groups", "groups": ["ops"]}
    assert row.details["after"] == {"visibility": "groups", "groups": ["finance"]}
    assert (row.details["users_losing"], row.details["users_gaining"]) == (1, 1)

    again = client.patch(f"/api/admin/documents/{doc_id}/access", json=change, headers=headers)
    assert again.json()["audit_id"] is None  # no change, no audit row
    assert again.json()["impact"]["unchanged"] is True


def test_removing_a_user_from_a_group_revokes_access(
    app: FastAPI, org: Org, admin: tuple[TestClient, dict[str, str]], app_engine: Engine
) -> None:
    doc_id, word = _upload(admin, "groups", "legal")
    client, headers = admin
    carol = org.user_ids["carol"]
    added = client.patch(f"/api/admin/users/{carol}", json={"groups": ["legal"]}, headers=headers)
    assert added.status_code == 200, added.text
    assert doc_id in _visible(app_engine, org.emails["carol"], word)

    preview = client.post(
        "/api/admin/acl/preview",
        json={"change": "user", "user_id": carol, "groups": []},
        headers=headers,
    ).json()
    assert _names(preview["users_losing"]) == ["Carol"]
    assert str(doc_id) in [d["id"] for d in preview["users_losing"][0]["documents"]]
    assert preview["users_gaining"] == []

    removed = client.patch(f"/api/admin/users/{carol}", json={"groups": []}, headers=headers)
    assert removed.status_code == 200
    assert doc_id not in _visible(app_engine, org.emails["carol"], word)
    row = _audit(app_engine, removed.json()["audit_id"])
    assert row.event_type == "admin.user_change"
    assert row.details["changes"]["groups"] == {"added": [], "removed": ["legal"]}


def test_deactivated_users_session_is_rejected(
    app: FastAPI, org: Org, admin: tuple[TestClient, dict[str, str]], app_engine: Engine
) -> None:
    client, headers = admin
    email = f"temp-{uuid.uuid4().hex[:6]}@{org.slug}.example"
    created = client.post(
        "/api/admin/users",
        json={
            "email": email.upper(),
            "name": "Temp",
            "password": "a-long-password-1",
            "role": "employee",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    temp, _ = _login(app, email, "a-long-password-1")
    assert temp.get("/api/me").status_code == 200

    off = client.patch(f"/api/admin/users/{user_id}", json={"is_active": False}, headers=headers)
    assert off.status_code == 200
    assert temp.get("/api/me").status_code == 401
    assert (
        TestClient(app)
        .post("/api/auth/login", json={"email": email, "password": "a-long-password-1"})
        .status_code
        == 401
    )
    with app_engine.connect() as conn:
        open_sessions = conn.execute(
            text("SELECT count(*) FROM sessions WHERE user_id = :u AND revoked_at IS NULL"),
            {"u": user_id},
        ).scalar_one()
    assert open_sessions == 0
    assert _audit(app_engine, off.json()["audit_id"]).details["changes"]["is_active"] == [
        True,
        False,
    ]


def test_other_tenants_ids_and_groups_are_rejected(
    org: Org,
    admin: tuple[TestClient, dict[str, str]],
    ingested_corpus: IngestedCorpus,
    app_engine: Engine,
) -> None:
    client, headers = admin
    with app_engine.connect() as conn:
        kestrel_user = conn.execute(
            text(
                "SELECT u.id FROM users u JOIN tenants t ON t.id = u.tenant_id "
                "WHERE t.slug = 'kestrel' LIMIT 1"
            )
        ).scalar_one()
        kestrel_doc = conn.execute(
            text(
                "SELECT d.id FROM documents d JOIN tenants t ON t.id = d.tenant_id "
                "WHERE t.slug = 'kestrel' LIMIT 1"
            )
        ).scalar_one()
    foreign_group = "project-falcon"  # a Kestrel group; this org has no such group
    alice = org.user_ids["alice"]
    assert (
        client.patch(
            f"/api/admin/users/{alice}", json={"groups": [foreign_group]}, headers=headers
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/admin/users/{kestrel_user}", json={"role": "admin"}, headers=headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/admin/documents/{kestrel_doc}/access",
            json={"visibility": "tenant"},
            headers=headers,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/admin/documents/{kestrel_doc}", headers=headers).status_code == 404
    assert (
        client.post(
            "/api/admin/acl/preview",
            json={
                "change": "document_access",
                "document_id": str(kestrel_doc),
                "visibility": "tenant",
            },
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/admin/acl/preview",
            json={"change": "user", "user_id": kestrel_user},
            headers=headers,
        ).status_code
        == 404
    )
    doc_id, _ = _upload(admin, "tenant")
    assert (
        client.patch(
            f"/api/admin/documents/{doc_id}/access",
            json={"visibility": "groups", "groups": [foreign_group]},
            headers=headers,
        ).status_code
        == 422
    )
    with app_engine.connect() as conn:  # nothing changed in Kestrel
        assert (
            conn.execute(
                text("SELECT count(*) FROM documents WHERE id = :d"), {"d": kestrel_doc}
            ).scalar_one()
            == 1
        )


def test_deleted_documents_chunks_are_gone_and_audit_rows_stay(
    org: Org, admin: tuple[TestClient, dict[str, str]], app_engine: Engine
) -> None:
    doc_id, word = _upload(admin, "tenant")
    client, headers = admin
    assert doc_id in _visible(app_engine, org.emails["carol"], word)
    response = client.delete(f"/api/admin/documents/{doc_id}", headers=headers)
    assert response.status_code == 204
    assert doc_id not in _visible(app_engine, org.emails["carol"], word)
    with app_engine.connect() as conn:
        chunks = conn.execute(
            text("SELECT count(*) FROM chunks WHERE document_id = :d"), {"d": doc_id}
        ).scalar_one()
        events = conn.execute(
            text(
                "SELECT event_type, details FROM audit_log WHERE tenant_id = :t "
                "AND details->>'document_id' = :d ORDER BY id"
            ),
            {"t": org.id, "d": str(doc_id)},
        ).all()
    assert chunks == 0
    assert [e.event_type for e in events] == ["admin.document_upload", "admin.document_delete"]
    deleted = events[-1].details
    assert deleted["title"] == f"Doc {word}"
    assert deleted["chunk_count"] > 0
    with app_engine.connect() as conn:
        active = conn.execute(
            text("SELECT count(*) FROM users WHERE tenant_id = :t AND is_active"), {"t": org.id}
        ).scalar_one()
    assert deleted["readers"] == active  # every active user could read a tenant-wide document
    assert client.delete(f"/api/admin/documents/{doc_id}", headers=headers).status_code == 404


# ---- users and groups --------------------------------------------------------------------------


def test_create_group_and_user_with_audit(
    app: FastAPI, org: Org, admin: tuple[TestClient, dict[str, str]], app_engine: Engine
) -> None:
    client, headers = admin
    name = f"Project {uuid.uuid4().hex[:6]}"
    group = client.post(
        "/api/admin/groups", json={"name": name, "kind": "project"}, headers=headers
    )
    assert group.status_code == 201, group.text
    slug = group.json()["slug"]
    assert slug == name.lower().replace(" ", "-")
    assert (
        client.post(
            "/api/admin/groups", json={"name": name, "kind": "project"}, headers=headers
        ).status_code
        == 409
    )

    email = f"new-{uuid.uuid4().hex[:6]}@{org.slug}.example"
    payload = {
        "email": email,
        "name": "New",
        "password": "another-long-pw",
        "role": "employee",
        "groups": [slug],
    }
    created = client.post("/api/admin/users", json=payload, headers=headers)
    assert created.status_code == 201
    assert client.post("/api/admin/users", json=payload, headers=headers).status_code == 409
    users = client.get("/api/admin/users", params={"limit": 200}).json()["users"]
    new = next(u for u in users if u["email"] == email)
    assert new["groups"] == [{"slug": slug, "name": name}]
    assert "password" not in str(new)
    assert "hash" not in str(new)
    groups = client.get("/api/admin/groups").json()["groups"]
    assert next(g for g in groups if g["slug"] == slug)["members"] == 1

    with app_engine.connect() as conn:
        events = conn.execute(
            text(
                "SELECT event_type, details FROM audit_log WHERE tenant_id = :t AND "
                "event_type IN ('admin.group_change', 'admin.user_change') ORDER BY id"
            ),
            {"t": org.id},
        ).all()
    assert any(e.event_type == "admin.group_change" and e.details["slug"] == slug for e in events)
    assert any(e.details.get("target_user_id") == created.json()["id"] for e in events)
    assert all("another-long-pw" not in str(e.details) for e in events)


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "name": "X", "password": "long-enough-pw", "role": "employee"},
        {"email": "a@b.example", "name": "X", "password": "short", "role": "employee"},
        {"email": "a@b.example", "name": "X", "password": "long-enough-pw", "role": "superuser"},
        {
            "email": "a@b.example",
            "name": "X",
            "password": "long-enough-pw",
            "role": "employee",
            "tenant_id": 1,
        },
    ],
)
def test_invalid_user_payloads_are_422(
    admin: tuple[TestClient, dict[str, str]], payload: dict[str, Any]
) -> None:
    client, headers = admin
    response = client.post("/api/admin/users", json=payload, headers=headers)
    assert response.status_code == 422
    assert "long-enough-pw" not in response.text


def test_admin_cannot_lock_themselves_out(
    org: Org, admin: tuple[TestClient, dict[str, str]]
) -> None:
    client, headers = admin
    me = org.user_ids["admin"]
    for body in ({"role": "employee"}, {"is_active": False}):
        response = client.patch(f"/api/admin/users/{me}", json=body, headers=headers)
        assert response.status_code == 409
    assert (
        client.patch(
            f"/api/admin/users/{me}", json={"groups": ["ops"]}, headers=headers
        ).status_code
        == 200
    )
    assert (
        client.patch(f"/api/admin/users/{me}", json={"groups": []}, headers=headers).status_code
        == 200
    )


def test_cursor_pagination_walks_every_row_once(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, _ = admin
    for _ in range(3):
        _upload(admin, "tenant")
    for path, key in (
        ("/api/admin/users", "users"),
        ("/api/admin/groups", "groups"),
        ("/api/admin/documents", "documents"),
    ):
        full = client.get(path, params={"limit": 200}).json()
        assert full["next_cursor"] is None
        seen: list[Any] = []
        cursor = None
        while True:
            params: dict[str, Any] = {"limit": 2}
            if cursor:
                params["cursor"] = cursor
            page = client.get(path, params=params).json()
            seen += [item["id"] for item in page[key]]
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert seen == [item["id"] for item in full[key]], path
        assert len(seen) >= 3
    for bad in ("not-base64!", "WzFd" * 200, "eyJhIjoxfQ", "WyJ4Il0"):
        assert client.get("/api/admin/users", params={"cursor": bad}).status_code == 422
    assert client.get("/api/admin/documents", params={"cursor": "WyJ4IiwieSJd"}).status_code == 422


# ---- authorisation -------------------------------------------------------------------------------


ENDPOINTS = [
    ("GET", "/api/admin/users", None),
    (
        "POST",
        "/api/admin/users",
        {"email": "x@y.example", "name": "X", "password": "long-enough-pw", "role": "admin"},
    ),
    ("PATCH", "/api/admin/users/1", {"role": "admin"}),
    ("GET", "/api/admin/groups", None),
    ("POST", "/api/admin/groups", {"name": "Sneaky", "kind": "project"}),
    ("PATCH", f"/api/admin/documents/{uuid.uuid4()}/access", {"visibility": "tenant"}),
    ("DELETE", f"/api/admin/documents/{uuid.uuid4()}", None),
    ("POST", "/api/admin/acl/preview", {"change": "user", "user_id": 1}),
]


@pytest.mark.parametrize("who", ["alice", "auditor"])
@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_non_admins_get_403(
    app: FastAPI, org: Org, who: str, method: str, path: str, body: dict[str, Any] | None
) -> None:
    client, csrf = _login(app, org.emails[who])
    response = client.request(method, path, json=body, headers={CSRF_HEADER: csrf})
    assert response.status_code == 403


@pytest.mark.parametrize(("method", "path", "body"), [e for e in ENDPOINTS if e[0] != "GET"])
def test_admin_changes_need_csrf(
    admin: tuple[TestClient, dict[str, str]], method: str, path: str, body: dict[str, Any] | None
) -> None:
    client, _ = admin
    assert client.request(method, path, json=body).status_code == 403
