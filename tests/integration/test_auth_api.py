"""Login, logout, /api/me, CSRF, role guards and tenant binding, against real Postgres.

Each test builds its own tenant(s) with random slugs in the session's throwaway database, so
tests do not depend on each other or on the seeded corpus users.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated, Any

import pytest
from argon2 import PasswordHasher
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.auth import throttle
from app.auth.deps import CurrentUser, require_role
from app.auth.passwords import hash_password, verify_password
from app.auth.principal import Principal
from app.auth.sessions import CSRF_HEADER, SESSION_COOKIE, hash_token
from app.core.logging import configure_logging
from app.factory import create_app
from tests.conftest import build_settings, ready_ollama
from tests.integration.conftest import TestDatabase

pytestmark = pytest.mark.integration

PASSWORD = "correct-horse-battery"
GENERIC_401 = {"code": "unauthorized", "message": "Incorrect email or password."}


# ---- fixtures and helpers -----------------------------------------------------------------


@dataclass(frozen=True)
class SeededUser:
    id: int
    email: str
    tenant_id: int
    tenant_slug: str


@dataclass(frozen=True)
class SeededTenant:
    id: int
    slug: str
    group_ids: dict[str, int]  # slug -> id
    users: dict[str, SeededUser]  # role -> user


def _make_tenant(engine: Engine, *, password_hash: str | None = None) -> SeededTenant:
    """A tenant with groups `ops` and `finance`, and one active user per role."""
    slug = f"t-{uuid.uuid4().hex[:10]}"
    password_hash = password_hash or hash_password(PASSWORD)
    with engine.begin() as conn:
        tenant_id = conn.execute(
            text("INSERT INTO tenants (slug, name) VALUES (:s, :n) RETURNING id"),
            {"s": slug, "n": f"Tenant {slug}"},
        ).scalar_one()
        group_ids = {
            g: conn.execute(
                text(
                    "INSERT INTO groups (tenant_id, slug, name, kind) "
                    "VALUES (:t, :s, :n, 'department') RETURNING id"
                ),
                {"t": tenant_id, "s": g, "n": g.title()},
            ).scalar_one()
            for g in ("ops", "finance")
        }
        users = {}
        for role in ("employee", "admin", "auditor"):
            email = f"{role}.{slug}@test.example"
            user_id = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, email, name, password_hash, role) "
                    "VALUES (:t, :e, :n, :h, :r) RETURNING id"
                ),
                {"t": tenant_id, "e": email, "n": role.title(), "h": password_hash, "r": role},
            ).scalar_one()
            users[role] = SeededUser(user_id, email, tenant_id, slug)
        conn.execute(
            text("INSERT INTO user_groups (tenant_id, user_id, group_id) VALUES (:t, :u, :g)"),
            {"t": tenant_id, "u": users["employee"].id, "g": group_ids["ops"]},
        )
    return SeededTenant(tenant_id, slug, group_ids, users)


@pytest.fixture
def tenant(owner_engine: Engine) -> SeededTenant:
    return _make_tenant(owner_engine)


def _build_app(db: TestDatabase, **overrides: Any) -> FastAPI:
    app = create_app(
        build_settings(db.app_url, **{"session_cookie_secure": False, **overrides}),
        ollama=ready_ollama(),
    )

    # Test-only routes that exercise the dependencies the real routes will use.
    @app.get("/api/_test/admin-only")
    def admin_only(p: Annotated[Principal, Depends(require_role("admin"))]) -> dict[str, int]:
        return {"tenant_id": p.tenant_id}

    @app.get("/api/_test/staff")
    def staff(
        p: Annotated[Principal, Depends(require_role("admin", "auditor"))],
    ) -> dict[str, str]:
        return {"role": p.role}

    @app.post("/api/_test/write")
    def write(p: CurrentUser) -> dict[str, int]:
        return {"user_id": p.user_id}

    return app


@pytest.fixture(scope="module")
def app(migrated_database: TestDatabase) -> Iterator[FastAPI]:
    app = _build_app(migrated_database)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str = PASSWORD) -> Any:
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _signed_in(client: TestClient, email: str) -> str:
    """Log in and return the CSRF token."""
    assert _login(client, email).status_code == 204
    me = client.get("/api/me")
    assert me.status_code == 200
    token: str = me.json()["csrf_token"]
    return token


def _error(response: Any) -> dict[str, Any]:
    body: dict[str, Any] = response.json()["error"]
    return {k: body[k] for k in ("code", "message")}


def _audit_rows(engine: Engine, user_id: int) -> list[tuple[str, dict[str, Any]]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT event_type, details FROM audit_log WHERE user_id = :u ORDER BY id"),
            {"u": user_id},
        ).all()
    return [(r.event_type, r.details) for r in rows]


# ---- login --------------------------------------------------------------------------------


def test_login_sets_a_hardened_session_cookie(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    response = _login(client, tenant.users["employee"].email)

    assert response.status_code == 204
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    attributes = {part.strip().split("=")[0].lower() for part in cookie.split(";")}
    assert {"httponly", "path", "max-age", "samesite"} <= attributes
    assert "samesite=lax" in cookie.lower()
    assert "max-age=28800" in cookie.lower()  # 8 hours
    assert "secure" not in attributes  # disabled for this plain-HTTP test app

    token = client.cookies[SESSION_COOKIE]
    with owner_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT token_hash FROM sessions WHERE token_hash = :h"), {"h": hash_token(token)}
        ).scalar_one()
        raw = conn.execute(
            text("SELECT count(*) FROM sessions WHERE encode(token_hash, 'escape') = :t"),
            {"t": token},
        ).scalar_one()
    assert bytes(stored) == hash_token(token)
    assert raw == 0  # only the hash is stored, never the token


def test_secure_cookie_flag_follows_settings(
    migrated_database: TestDatabase, tenant: SeededTenant
) -> None:
    app = _build_app(migrated_database, session_cookie_secure=True)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            response = _login(client, tenant.users["employee"].email)
    finally:
        app.state.engine.dispose()
    assert response.status_code == 204
    assert "secure" in {p.strip().lower() for p in response.headers["set-cookie"].split(";")}


def test_email_is_matched_case_insensitively(client: TestClient, tenant: SeededTenant) -> None:
    assert _login(client, "  " + tenant.users["employee"].email.upper()).status_code == 204


def test_failed_logins_are_indistinguishable(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    inactive = tenant.users["auditor"]
    with owner_engine.begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false WHERE id = :u"), {"u": inactive.id})

    responses = [
        _login(client, f"nobody-{uuid.uuid4().hex[:6]}@test.example"),
        _login(client, tenant.users["employee"].email, "wrong-password"),
        _login(client, inactive.email),  # correct password, inactive account
    ]

    for response in responses:
        assert response.status_code == 401
        assert _error(response) == GENERIC_401
        assert "set-cookie" not in response.headers


def test_login_failures_and_successes_are_audited(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    employee, inactive = tenant.users["employee"], tenant.users["auditor"]
    with owner_engine.begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false WHERE id = :u"), {"u": inactive.id})

    _login(client, employee.email, "wrong-password")
    _login(client, inactive.email)
    csrf = _signed_in(client, employee.email)
    client.post("/api/auth/logout", headers={CSRF_HEADER: csrf})

    assert _audit_rows(owner_engine, employee.id) == [
        ("auth.login_failed", {"reason": "wrong_password"}),
        ("auth.login_success", {}),
        ("auth.logout", {}),
    ]
    assert _audit_rows(owner_engine, inactive.id) == [
        ("auth.login_failed", {"reason": "inactive_user"}),
    ]
    with owner_engine.connect() as conn:
        # Scoped to this test's tenant: other tests share the database.
        orphan_rows = conn.execute(
            text(
                "SELECT count(*) FROM audit_log "
                "WHERE tenant_id = :t AND event_type LIKE 'auth.%' AND user_id IS NULL"
            ),
            {"t": tenant.id},
        ).scalar_one()
    assert orphan_rows == 0  # unknown emails are logged, not audited (no tenant to file them under)


@pytest.mark.parametrize(
    "extra", [{"tenant_id": 1}, {"group_ids": [1, 2]}, {"role": "admin"}, {"user_id": 1}]
)
def test_login_rejects_unexpected_fields(
    client: TestClient, tenant: SeededTenant, extra: dict[str, Any]
) -> None:
    body = {"email": tenant.users["employee"].email, "password": PASSWORD, **extra}
    response = client.post("/api/auth/login", json=body)
    assert response.status_code == 422
    assert PASSWORD not in response.text  # submitted values are never echoed back
    assert "set-cookie" not in response.headers


def test_login_accepts_json_only(client: TestClient, tenant: SeededTenant) -> None:
    # What a cross-site HTML form could send: no CSRF token exists before login.
    response = client.post(
        "/api/auth/login",
        data={"email": tenant.users["employee"].email, "password": PASSWORD},
    )
    assert response.status_code == 415
    assert "set-cookie" not in response.headers


def test_logging_in_again_revokes_the_previous_session(
    client: TestClient, tenant: SeededTenant
) -> None:
    _login(client, tenant.users["employee"].email)
    first = client.cookies[SESSION_COOKIE]
    _login(client, tenant.users["admin"].email)
    second = client.cookies[SESSION_COOKIE]

    assert first != second
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, first)
    assert client.get("/api/me").status_code == 401


def test_outdated_password_hash_is_upgraded_on_login(
    client: TestClient, owner_engine: Engine
) -> None:
    weak = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1).hash(PASSWORD)
    user = _make_tenant(owner_engine, password_hash=weak).users["employee"]

    assert _login(client, user.email).status_code == 204

    with owner_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT password_hash FROM users WHERE id = :u"), {"u": user.id}
        ).scalar_one()
    assert stored != weak
    assert verify_password(stored, PASSWORD)


# ---- login throttling (S3) ----------------------------------------------------------------

MAX_FAILURES = 5  # the default for login_max_failures


def _fail_logins(client: TestClient, email: str, times: int) -> None:
    for _ in range(times):
        assert _login(client, email, "wrong-password").status_code == 401


def _throttle_row(engine: Engine, email: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT failures, locked_until FROM login_throttle WHERE email_hash = :k"),
            {"k": throttle.email_key(email)},
        ).first()


def test_repeated_failures_lock_the_email_even_for_the_right_password(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    employee = tenant.users["employee"]
    _fail_logins(client, employee.email, MAX_FAILURES)

    response = _login(client, employee.email)  # correct password, but locked

    assert response.status_code == 429
    assert _error(response) == {
        "code": "too_many_requests",
        "message": "Too many failed sign-in attempts. Try again in 15 minutes.",
    }
    assert 1 <= int(response.headers["retry-after"]) <= 15 * 60
    assert "set-cookie" not in response.headers
    # Locked attempts are not audited: the ledger grows by at most MAX_FAILURES per window.
    assert (
        _audit_rows(owner_engine, employee.id)
        == [("auth.login_failed", {"reason": "wrong_password"})] * MAX_FAILURES
    )
    # The lock is per email: a colleague in the same tenant is unaffected.
    assert _login(client, tenant.users["admin"].email).status_code == 204


def test_unknown_and_known_emails_are_locked_the_same_way(
    client: TestClient, tenant: SeededTenant
) -> None:
    known = tenant.users["employee"].email
    unknown = f"nobody-{uuid.uuid4().hex[:6]}@test.example"
    _fail_logins(client, known, MAX_FAILURES)
    _fail_logins(client, unknown, MAX_FAILURES)

    known_response, unknown_response = _login(client, known), _login(client, unknown)

    assert known_response.status_code == unknown_response.status_code == 429
    assert _error(known_response) == _error(unknown_response)
    assert "retry-after" in unknown_response.headers


def test_a_successful_login_resets_the_failure_count(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    email = tenant.users["employee"].email
    _fail_logins(client, email, MAX_FAILURES - 1)
    assert _login(client, email).status_code == 204
    assert _throttle_row(owner_engine, email) is None

    _fail_logins(client, email, MAX_FAILURES - 1)
    assert _login(client, email).status_code == 204


def test_failures_are_counted_under_the_email_hash_only(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    email = tenant.users["employee"].email
    _fail_logins(client, email, 2)

    row = _throttle_row(owner_engine, "  " + email.upper())  # normalised like the login form
    assert row.failures == 2
    assert row.locked_until is None


def test_the_lock_expires_after_the_window(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    email = tenant.users["employee"].email
    _fail_logins(client, email, MAX_FAILURES)
    assert _login(client, email).status_code == 429

    with owner_engine.begin() as conn:  # move the clock instead of waiting 15 minutes
        conn.execute(
            text(
                "UPDATE login_throttle SET locked_until = now() - interval '1 second', "
                "window_started_at = now() - interval '16 minutes' WHERE email_hash = :k"
            ),
            {"k": throttle.email_key(email)},
        )

    assert _login(client, email).status_code == 204
    assert _throttle_row(owner_engine, email) is None


def test_expired_rows_are_pruned_on_the_next_failure(
    client: TestClient, owner_engine: Engine
) -> None:
    stale = throttle.email_key(f"stale-{uuid.uuid4().hex[:6]}@test.example")
    with owner_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO login_throttle (email_hash, failures, window_started_at) "
                "VALUES (:k, 3, now() - interval '1 hour')"
            ),
            {"k": stale},
        )

    _fail_logins(client, f"nobody-{uuid.uuid4().hex[:6]}@test.example", 1)

    with owner_engine.connect() as conn:
        left = conn.execute(
            text("SELECT count(*) FROM login_throttle WHERE email_hash = :k"), {"k": stale}
        ).scalar_one()
    assert left == 0


def test_lockout_threshold_and_length_come_from_settings(
    migrated_database: TestDatabase, tenant: SeededTenant
) -> None:
    app = _build_app(migrated_database, login_max_failures=1, login_lockout_minutes=1)
    try:
        with TestClient(app) as client:
            email = tenant.users["employee"].email
            _fail_logins(client, email, 1)
            response = _login(client, email)
            assert response.status_code == 429
            assert _error(response)["message"].endswith("Try again in 1 minute.")
            assert int(response.headers["retry-after"]) <= 60
    finally:
        app.state.engine.dispose()


# ---- /api/me and the principal ------------------------------------------------------------


def test_me_requires_a_session(client: TestClient) -> None:
    response = client.get("/api/me")
    assert response.status_code == 401
    assert _error(response)["code"] == "unauthorized"


def test_me_describes_the_signed_in_user(client: TestClient, tenant: SeededTenant) -> None:
    employee = tenant.users["employee"]
    _login(client, employee.email)

    response = client.get("/api/me")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["user_id"] == employee.id
    assert body["email"] == employee.email
    assert body["role"] == "employee"
    assert body["tenant"] == {"slug": tenant.slug, "name": f"Tenant {tenant.slug}"}
    assert body["groups"] == [{"slug": "ops", "name": "Ops", "kind": "department"}]
    assert len(body["csrf_token"]) >= 32
    assert "password_hash" not in body


def test_group_changes_apply_to_the_next_request(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    employee = tenant.users["employee"]
    _login(client, employee.email)
    with owner_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM user_groups WHERE user_id = :u"),
            {"u": employee.id},
        )
        conn.execute(
            text("INSERT INTO user_groups (tenant_id, user_id, group_id) VALUES (:t, :u, :g)"),
            {"t": tenant.id, "u": employee.id, "g": tenant.group_ids["finance"]},
        )

    groups = [g["slug"] for g in client.get("/api/me").json()["groups"]]

    assert groups == ["finance"]  # no new login needed


def test_principal_is_bound_to_the_users_own_tenant(
    client: TestClient, owner_engine: Engine
) -> None:
    # Two tenants with identical group slugs: nothing from tenant B may appear for tenant A.
    tenant_a, tenant_b = _make_tenant(owner_engine), _make_tenant(owner_engine)
    with owner_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO user_groups (tenant_id, user_id, group_id) VALUES (:t, :u, :g)"),
            {"t": tenant_a.id, "u": tenant_a.users["admin"].id, "g": tenant_a.group_ids["ops"]},
        )

    _login(client, tenant_a.users["admin"].email)
    me = client.get("/api/me").json()
    scoped = client.get("/api/_test/admin-only").json()

    assert me["tenant"]["slug"] == tenant_a.slug
    assert scoped == {"tenant_id": tenant_a.id}
    assert [g["slug"] for g in me["groups"]] == ["ops"]
    with owner_engine.connect() as conn:
        tenant_b_group_ids = set(tenant_b.group_ids.values())
        my_group_ids = set(
            conn.execute(
                text("SELECT group_id FROM user_groups WHERE user_id = :u"),
                {"u": tenant_a.users["admin"].id},
            ).scalars()
        )
    assert my_group_ids == {tenant_a.group_ids["ops"]}
    assert not my_group_ids & tenant_b_group_ids


# ---- session lifecycle --------------------------------------------------------------------


def test_expired_session_is_rejected(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    _login(client, tenant.users["employee"].email)
    token = client.cookies[SESSION_COOKIE]
    with owner_engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE sessions SET created_at = now() - interval '9 hours', "
                "expires_at = now() - interval '1 hour' WHERE token_hash = :h"
            ),
            {"h": hash_token(token)},
        )
    assert client.get("/api/me").status_code == 401


def test_revoked_session_is_rejected(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    _login(client, tenant.users["employee"].email)
    token = client.cookies[SESSION_COOKIE]
    with owner_engine.begin() as conn:
        conn.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE token_hash = :h"),
            {"h": hash_token(token)},
        )
    assert client.get("/api/me").status_code == 401


def test_deactivated_users_session_is_rejected(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    employee = tenant.users["employee"]
    _login(client, employee.email)
    with owner_engine.begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false WHERE id = :u"), {"u": employee.id})
    assert client.get("/api/me").status_code == 401


def test_unknown_token_is_rejected(client: TestClient) -> None:
    client.cookies.set(SESSION_COOKIE, "not-a-real-session-token")
    assert client.get("/api/me").status_code == 401


def test_logout_revokes_the_session_and_clears_the_cookie(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    csrf = _signed_in(client, tenant.users["employee"].email)
    token = client.cookies[SESSION_COOKIE]

    response = client.post("/api/auth/logout", headers={CSRF_HEADER: csrf})

    assert response.status_code == 204
    assert f"{SESSION_COOKIE}=" in response.headers["set-cookie"]
    assert "max-age=0" in response.headers["set-cookie"].lower()
    with owner_engine.connect() as conn:
        revoked_at = conn.execute(
            text("SELECT revoked_at FROM sessions WHERE token_hash = :h"),
            {"h": hash_token(token)},
        ).scalar_one()
    assert revoked_at is not None
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, token)  # a copied cookie is useless after logout
    assert client.get("/api/me").status_code == 401


def test_logout_requires_a_session(client: TestClient) -> None:
    assert client.post("/api/auth/logout", headers={CSRF_HEADER: "x" * 43}).status_code == 401


# ---- CSRF ---------------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/api/auth/logout", "/api/_test/write"])
@pytest.mark.parametrize("csrf", [None, "", "wrong-token-" + "x" * 32])
def test_state_changing_requests_need_the_csrf_token(
    client: TestClient, tenant: SeededTenant, path: str, csrf: str | None
) -> None:
    _signed_in(client, tenant.users["employee"].email)
    headers = {} if csrf is None else {CSRF_HEADER: csrf}

    response = client.post(path, headers=headers)

    assert response.status_code == 403
    assert _error(response)["code"] == "forbidden"
    assert client.get("/api/me").status_code == 200  # the session is untouched


def test_csrf_token_from_another_session_is_rejected(app: FastAPI, tenant: SeededTenant) -> None:
    with TestClient(app) as alice, TestClient(app) as mallory:
        _signed_in(alice, tenant.users["employee"].email)
        mallory_csrf = _signed_in(mallory, tenant.users["admin"].email)
        assert (
            alice.post("/api/_test/write", headers={CSRF_HEADER: mallory_csrf}).status_code == 403
        )


def test_state_changing_request_with_the_right_token_succeeds(
    client: TestClient, tenant: SeededTenant
) -> None:
    employee = tenant.users["employee"]
    csrf = _signed_in(client, employee.email)
    response = client.post("/api/_test/write", headers={CSRF_HEADER: csrf})
    assert response.status_code == 200
    assert response.json() == {"user_id": employee.id}


# ---- role guards --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "admin_only", "staff"),
    [("employee", 403, 403), ("admin", 200, 200), ("auditor", 403, 200)],
)
def test_role_guards(
    client: TestClient, tenant: SeededTenant, role: str, admin_only: int, staff: int
) -> None:
    _login(client, tenant.users[role].email)
    assert client.get("/api/_test/admin-only").status_code == admin_only
    assert client.get("/api/_test/staff").status_code == staff


def test_role_guard_without_a_session_is_401_not_403(client: TestClient) -> None:
    assert client.get("/api/_test/admin-only").status_code == 401


def test_role_change_applies_to_the_next_request(
    client: TestClient, tenant: SeededTenant, owner_engine: Engine
) -> None:
    admin = tenant.users["admin"]
    _login(client, admin.email)
    assert client.get("/api/_test/admin-only").status_code == 200
    with owner_engine.begin() as conn:
        conn.execute(text("UPDATE users SET role = 'employee' WHERE id = :u"), {"u": admin.id})
    assert client.get("/api/_test/admin-only").status_code == 403


# ---- no secrets in logs -------------------------------------------------------------------


def test_logs_never_contain_passwords_tokens_or_emails(
    client: TestClient, tenant: SeededTenant, capfd: pytest.CaptureFixture[str]
) -> None:
    configure_logging("INFO")  # attach the JSON handler to the captured stdout
    employee = tenant.users["employee"]
    _login(client, employee.email, "wrong-password-in-logs?")
    csrf = _signed_in(client, employee.email)
    token = client.cookies[SESSION_COOKIE]
    client.post("/api/auth/logout", headers={CSRF_HEADER: csrf})

    out, err = capfd.readouterr()
    logs = out + err
    assert '"event": "login_success"' in logs  # the logs were captured
    for secret in (PASSWORD, "wrong-password-in-logs?", token, csrf, employee.email):
        assert secret not in logs
