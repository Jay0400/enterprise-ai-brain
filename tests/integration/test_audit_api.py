"""T11: the audit ledger API: who asked what, filters, cursor pages, tenant isolation, and no
way to write."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.api.pagination import encode_cursor
from app.auth.sessions import CSRF_HEADER
from app.factory import create_app
from app.llm.fake import ExtractiveChat, HashingEmbeddings
from tests.conftest import build_settings, ready_ollama
from tests.integration.conftest import SEED_PASSWORD, IngestedCorpus, TestDatabase

pytestmark = pytest.mark.integration

AUDITOR = "tom.becker@kestrel.example"
EMPLOYEE = "aisha.rahman@kestrel.example"


@pytest.fixture(scope="module")
def app(migrated_database: TestDatabase, ingested_corpus: IngestedCorpus) -> Iterator[FastAPI]:
    app = create_app(
        build_settings(migrated_database.app_url, session_cookie_secure=False),
        ollama=ready_ollama(),
        embeddings=HashingEmbeddings(),
        chat=ExtractiveChat(min_overlap=1),
    )
    yield app
    app.state.engine.dispose()


def _login(app: FastAPI, email: str) -> tuple[TestClient, str]:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": email, "password": SEED_PASSWORD})
    assert response.status_code == 204
    return client, client.get("/api/me").json()["csrf_token"]


def _user_id(engine: Engine, email: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(text("SELECT id FROM users WHERE email = :e"), {"e": email}).scalar_one()
        )


def _walk(client: TestClient, limit: int, pages: int | None = None, **params: Any) -> list[Any]:
    events: list[Any] = []
    cursor = None
    for _ in range(pages or 10_000):
        query = {"limit": limit, **params, **({"cursor": cursor} if cursor else {})}
        body = client.get("/api/audit", params=query).json()
        events += body["events"]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    return events


def test_query_events_show_who_asked_what_and_the_cited_documents(
    app: FastAPI, app_engine: Engine
) -> None:
    employee, csrf = _login(app, EMPLOYEE)
    asked = employee.post(
        "/api/query",
        json={"question": "How much annual leave carries over to next year?"},
        headers={CSRF_HEADER: csrf},
    )
    assert asked.status_code == 200, asked.text
    answer = asked.json()

    auditor, _ = _login(app, AUDITOR)
    listed = auditor.get(
        "/api/audit",
        params={"event_type": "query", "user_id": _user_id(app_engine, EMPLOYEE), "limit": 1},
    ).json()
    [event] = listed["events"]
    assert event["id"] == answer["audit_id"]
    assert event["user"]["email"] == EMPLOYEE
    assert event["request_id"] == answer["request_id"]
    record = event["query"]
    assert record["question"] == "How much annual leave carries over to next year?"
    assert record["status"] == answer["status"]
    assert record["answer"] == answer["answer"]
    assert record["cited_chunk_ids"] == [c["chunk_id"] for c in answer["citations"]]
    assert [d["id"] for d in record["cited_documents"]] == list(
        dict.fromkeys(c["document_id"] for c in answer["citations"])
    )
    titles = {c["document_id"]: c["title"] for c in answer["citations"]}
    assert all(d["title"] == titles[d["id"]] for d in record["cited_documents"])
    assert record["retrieved_chunks"] == answer["retrieved"]
    assert record["timings_ms"]["total"] == answer["timings_ms"]["total"]

    others = auditor.get("/api/audit", params={"event_type": "auth.login_success", "limit": 5})
    assert all(e["query"] is None for e in others.json()["events"])


def test_filters(app: FastAPI, app_engine: Engine) -> None:
    for email in (EMPLOYEE, AUDITOR):  # make sure both users have recent events
        _login(app, email)
    auditor, _ = _login(app, AUDITOR)
    user_id = _user_id(app_engine, EMPLOYEE)

    logins = auditor.get("/api/audit", params={"event_type": "auth.login_success"}).json()
    assert logins["events"]
    assert {e["event_type"] for e in logins["events"]} == {"auth.login_success"}

    two = auditor.get(
        "/api/audit", params=[("event_type", "auth.login_success"), ("event_type", "query")]
    ).json()["events"]
    assert {e["event_type"] for e in two} <= {"auth.login_success", "query"}

    mine = auditor.get("/api/audit", params={"user_id": user_id}).json()["events"]
    assert mine
    assert {e["user"]["id"] for e in mine} == {user_id}

    pivot = datetime.fromisoformat(logins["events"][len(logins["events"]) // 2]["occurred_at"])
    after = auditor.get("/api/audit", params={"from": pivot.isoformat(), "limit": 200}).json()
    before = auditor.get("/api/audit", params={"to": pivot.isoformat(), "limit": 200}).json()
    assert all(datetime.fromisoformat(e["occurred_at"]) >= pivot for e in after["events"])
    assert all(datetime.fromisoformat(e["occurred_at"]) < pivot for e in before["events"])
    window = auditor.get(
        "/api/audit",
        params={"from": (pivot + timedelta(days=1)).isoformat(), "user_id": user_id},
    ).json()
    assert window == {"events": [], "next_cursor": None}


def test_cursor_pages_match_one_big_page_and_end_cleanly(app: FastAPI) -> None:
    for _ in range(3):
        _login(app, EMPLOYEE)
    auditor, _ = _login(app, AUDITOR)
    big = auditor.get("/api/audit", params={"limit": 35}).json()["events"]
    paged = _walk(auditor, 7, pages=5)
    assert [e["id"] for e in paged] == [e["id"] for e in big]

    every_login = _walk(auditor, 4, event_type="auth.login_success")
    seqs = [e["chain_seq"] for e in every_login]
    assert seqs == sorted(set(seqs), reverse=True)  # strictly decreasing: no repeats, no gaps
    with_filter = auditor.get(
        "/api/audit", params={"event_type": "auth.login_success", "limit": 200}
    ).json()["events"]
    assert seqs[: len(with_filter)] == [e["chain_seq"] for e in with_filter]


def test_tenant_isolation_holds_with_cursors_and_filters(
    app: FastAPI, ingested_corpus: IngestedCorpus, app_engine: Engine
) -> None:
    brightwater = next(t for t in ingested_corpus.manifest.tenants if t.slug == "brightwater")
    bw_auditor = next(u for u in brightwater.users if u.role == "auditor")
    bw_emails = {u.email for u in brightwater.users}
    _login(app, EMPLOYEE)  # a fresh Kestrel event
    client, _ = _login(app, bw_auditor.email)
    for params in (
        {"cursor": encode_cursor(10**12)},
        {"user_id": _user_id(app_engine, EMPLOYEE)},  # a Kestrel user: nothing comes back
        {"event_type": "query"},
        {},
    ):
        events = _walk(client, 50, pages=3, **params)
        assert {e["user"]["email"] for e in events if e["user"]} <= bw_emails, params
    assert _walk(client, 50, user_id=_user_id(app_engine, EMPLOYEE)) == []


@pytest.mark.parametrize(
    "params",
    [
        {"cursor": "%%%"},
        {"cursor": encode_cursor("x")},
        {"event_type": "DROP TABLE audit_log"},
        {"event_type": "a" * 65},
        {"user_id": "0"},
        {"from": "yesterday"},
        {"limit": "0"},
    ],
)
def test_invalid_parameters_are_422(app: FastAPI, params: dict[str, str]) -> None:
    auditor, _ = _login(app, AUDITOR)
    assert auditor.get("/api/audit", params=params).status_code == 422


def test_the_api_offers_no_way_to_change_audit_rows(app: FastAPI, app_engine: Engine) -> None:
    auditor, csrf = _login(app, AUDITOR)
    with app_engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*), max(id) FROM audit_log WHERE event_type <> 'auth.login_success'")
        ).one()
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        for path in ("/api/audit", "/api/audit/verify", "/api/audit/1"):
            response = auditor.request(method, path, json={}, headers={CSRF_HEADER: csrf})
            assert response.status_code in (404, 405), (method, path)
    with app_engine.connect() as conn:
        after = conn.execute(
            text("SELECT count(*), max(id) FROM audit_log WHERE event_type <> 'auth.login_success'")
        ).one()
    assert tuple(after) == tuple(before)


def test_verify_reports_a_verified_chain(app: FastAPI) -> None:
    auditor, _ = _login(app, AUDITOR)
    report = auditor.get("/api/audit/verify").json()
    assert report["verified"] is True
    assert report["rows"] > 0
    assert len(report["head_hash"]) == 64
    assert datetime.fromisoformat(report["checked_at"]).tzinfo is not None
