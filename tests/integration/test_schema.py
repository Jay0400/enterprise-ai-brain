"""Schema, privileges, and integrity rules, tested against real Postgres (ParadeDB image)."""

from __future__ import annotations

import hashlib
import uuid
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.db.manage import current_revision, downgrade, migrate
from tests.integration.conftest import TestDatabase

pytestmark = pytest.mark.integration

ZERO_VECTOR = "[" + ",".join(["0"] * 768) + "]"
HEAD = "0006"
CSRF = "c" * 43  # sessions.csrf_token needs at least 32 characters
APP_TABLES = {
    "tenants",
    "users",
    "groups",
    "user_groups",
    "acl_sets",
    "documents",
    "chunks",
    "sessions",
    "audit_log",
    "login_throttle",
}


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def _insert(conn: Connection, sql: str, **params: Any) -> Any:
    return conn.execute(text(sql), params).scalar_one()


def _tenant(conn: Connection) -> int:
    slug = _unique("t")
    return int(
        _insert(conn, "INSERT INTO tenants (slug, name) VALUES (:s, :s) RETURNING id", s=slug)
    )


def _user(conn: Connection, tenant_id: int) -> int:
    return int(
        _insert(
            conn,
            "INSERT INTO users (tenant_id, email, name, password_hash, role) "
            "VALUES (:t, :e, 'U', 'x', 'employee') RETURNING id",
            t=tenant_id,
            e=f"{_unique('u')}@test.example",
        )
    )


def _group(conn: Connection, tenant_id: int) -> int:
    slug = _unique("g")
    return int(
        _insert(
            conn,
            "INSERT INTO groups (tenant_id, slug, name, kind) "
            "VALUES (:t, :s, :s, 'department') RETURNING id",
            t=tenant_id,
            s=slug,
        )
    )


def _acl(conn: Connection, tenant_id: int, group_ids: list[int] | None = None) -> int:
    visibility = "groups" if group_ids else "tenant"
    return int(
        _insert(
            conn,
            "INSERT INTO acl_sets (tenant_id, visibility, group_ids) "
            "VALUES (:t, :v, :g) RETURNING id",
            t=tenant_id,
            v=visibility,
            g=sorted(group_ids or []),
        )
    )


def _document(conn: Connection, tenant_id: int, acl_id: int, content: str = "x") -> str:
    return str(
        _insert(
            conn,
            "INSERT INTO documents (tenant_id, acl_set_id, title, filename, mime_type, sha256, "
            "size_bytes) VALUES (:t, :a, 'Doc', 'doc.md', 'text/markdown', :h, 10) RETURNING id",
            t=tenant_id,
            a=acl_id,
            h=hashlib.sha256(content.encode()).hexdigest(),
        )
    )


def _chunk(conn: Connection, doc_id: str, tenant_id: int, acl_id: int, ordinal: int = 0) -> int:
    return int(
        _insert(
            conn,
            "INSERT INTO chunks (document_id, tenant_id, acl_set_id, ordinal, content, embedding, "
            "char_start, char_end, embedding_model) "
            "VALUES (:d, :t, :a, :o, 'text', CAST(:v AS vector), 0, 4, 'test/zero') RETURNING id",
            d=doc_id,
            t=tenant_id,
            a=acl_id,
            o=ordinal,
            v=ZERO_VECTOR,
        )
    )


def _audit_row(conn: Connection, tenant_id: int) -> int:
    return int(
        _insert(
            conn,
            "INSERT INTO audit_log (tenant_id, event_type, question) "
            "VALUES (:t, 'query', 'q') RETURNING id",
            t=tenant_id,
        )
    )


def _fails(engine: Engine, sql: str, error: type[DBAPIError], **params: Any) -> DBAPIError:
    with pytest.raises(error) as info, engine.begin() as conn:
        conn.execute(text(sql), params)
    return info.value


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


# ---- migrations -------------------------------------------------------------------------


def _tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return set(
                conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'app'")
                ).scalars()
            )
    finally:
        engine.dispose()


def test_migrations_upgrade_downgrade_and_upgrade_again(empty_database: TestDatabase) -> None:
    owner = empty_database.owner_url

    migrate(owner)
    assert current_revision(owner) == HEAD
    assert _tables(owner) == APP_TABLES | {"alembic_version"}

    downgrade(owner)
    assert current_revision(owner) is None
    assert _tables(owner) == {"alembic_version"}

    migrate(owner)
    assert current_revision(owner) == HEAD
    assert _tables(owner) == APP_TABLES | {"alembic_version"}


def test_auth_events_survive_a_downgrade_of_0002(empty_database: TestDatabase) -> None:
    """Audit rows can never be deleted, so 0002's downgrade must work with auth rows present."""
    owner = empty_database.owner_url
    migrate(owner)
    engine = create_engine(owner)
    try:
        with engine.begin() as conn:
            tenant_id = _tenant(conn)
            conn.execute(
                text("INSERT INTO audit_log (tenant_id, event_type) VALUES (:t, 'auth.logout')"),
                {"t": tenant_id},
            )
        downgrade(owner, "0001")
        assert current_revision(owner) == "0001"
        exc = _fails(
            engine,
            "INSERT INTO audit_log (tenant_id, event_type) VALUES (:t, 'auth.logout')",
            IntegrityError,
            t=tenant_id,
        )
        assert _sqlstate(exc) == "23514"  # new auth rows are blocked again
        with engine.connect() as conn:
            kept = conn.execute(
                text("SELECT count(*) FROM audit_log WHERE event_type = 'auth.logout'")
            ).scalar_one()
        assert kept == 1
        migrate(owner)
        assert current_revision(owner) == HEAD
    finally:
        engine.dispose()


def test_downgrade_of_0004_keeps_ingest_audit_rows(empty_database: TestDatabase) -> None:
    """0004's downgrade must work with chunks and ingest audit rows present."""
    owner = empty_database.owner_url
    migrate(owner)
    engine = create_engine(owner)
    try:
        with engine.begin() as conn:
            tenant_id = _tenant(conn)
            acl = _acl(conn, tenant_id)
            doc_id = _document(conn, tenant_id, acl, content=_unique("doc"))
            _chunk(conn, doc_id, tenant_id, acl)
            conn.execute(
                text(
                    "INSERT INTO audit_log (tenant_id, event_type) VALUES (:t, 'ingest.document')"
                ),
                {"t": tenant_id},
            )
        downgrade(owner, "0003")
        assert current_revision(owner) == "0003"
        with engine.connect() as conn:
            kept = conn.execute(
                text("SELECT count(*) FROM audit_log WHERE event_type = 'ingest.document'")
            ).scalar_one()
        assert kept == 1
        migrate(owner)
        assert current_revision(owner) == HEAD
    finally:
        engine.dispose()


def test_downgrade_of_0005_keeps_group_change_audit_rows(empty_database: TestDatabase) -> None:
    owner = empty_database.owner_url
    migrate(owner)
    engine = create_engine(owner)
    insert = "INSERT INTO audit_log (tenant_id, event_type) VALUES (:t, 'admin.group_change')"
    try:
        with engine.begin() as conn:
            tenant_id = _tenant(conn)
            conn.execute(text(insert), {"t": tenant_id})
        downgrade(owner, "0004")
        with engine.connect() as conn:
            kept = conn.execute(
                text("SELECT count(*) FROM audit_log WHERE event_type = 'admin.group_change'")
            ).scalar_one()
        assert kept == 1
        exc = _fails(engine, insert, IntegrityError, t=tenant_id)
        assert "audit_log_event_type_check" in str(exc)
        migrate(owner)
        assert current_revision(owner) == HEAD
    finally:
        engine.dispose()


def test_session_scope_is_checked_and_downgrade_drops_mcp_sessions(
    empty_database: TestDatabase,
) -> None:
    owner = empty_database.owner_url
    migrate(owner)
    engine = create_engine(owner)
    insert = (
        "INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, scope) "
        "VALUES (:h, :u, :c, now() + interval '1 hour', :scope)"
    )
    try:
        with engine.begin() as conn:
            user_id = _user(conn, _tenant(conn))
            for scope in ("web", "mcp"):
                conn.execute(
                    text(insert),
                    {
                        "h": hashlib.sha256(scope.encode()).digest(),
                        "u": user_id,
                        "c": CSRF,
                        "scope": scope,
                    },
                )
            default = conn.execute(
                text(
                    "INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at) "
                    "VALUES (:h, :u, :c, now() + interval '1 hour') RETURNING scope"
                ),
                {"h": hashlib.sha256(b"default").digest(), "u": user_id, "c": CSRF},
            ).scalar_one()
        assert default == "web"
        exc = _fails(engine, insert, IntegrityError, h=b"x" * 32, u=user_id, c=CSRF, scope="admin")
        assert "sessions_scope_check" in str(exc)

        downgrade(owner, "0004")
        with engine.connect() as conn:
            left = conn.execute(text("SELECT count(*) FROM sessions")).scalar_one()
        assert left == 2  # the web session and the default one; the MCP session is gone
        migrate(owner)
        assert current_revision(owner) == HEAD
    finally:
        engine.dispose()


def test_chunk_spans_and_model_are_checked(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
        acl = _acl(conn, tenant_id)
        doc_id = _document(conn, tenant_id, acl, content=_unique("doc"))
    for start, end, model in [(5, 5, "m"), (-1, 3, "m"), (0, 3, "")]:
        exc = _fails(
            owner_engine,
            "INSERT INTO chunks (document_id, tenant_id, acl_set_id, ordinal, content, "
            "embedding, char_start, char_end, embedding_model) "
            "VALUES (:d, :t, :a, 0, 'text', CAST(:v AS vector), :s, :e, :m)",
            IntegrityError,
            d=doc_id,
            t=tenant_id,
            a=acl,
            v=ZERO_VECTOR,
            s=start,
            e=end,
            m=model,
        )
        assert _sqlstate(exc) == "23514"


def test_unknown_audit_event_types_are_rejected(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
    exc = _fails(
        owner_engine,
        "INSERT INTO audit_log (tenant_id, event_type) VALUES (:t, 'auth.password_reset')",
        IntegrityError,
        t=tenant_id,
    )
    assert _sqlstate(exc) == "23514"


def test_tables_are_owned_by_the_owner_role(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        owners = set(
            conn.execute(
                text("SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'app'")
            ).scalars()
        )
    assert owners == {"brain_owner"}


# ---- append-only audit log --------------------------------------------------------------


def test_app_role_can_insert_and_read_audit_rows(app_engine: Engine, owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
    with app_engine.begin() as conn:
        row_id = _audit_row(conn, tenant_id)
        question = conn.execute(
            text("SELECT question FROM audit_log WHERE id = :i"), {"i": row_id}
        ).scalar_one()
    assert question == "q"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET question = 'changed' WHERE id = :i",
        "DELETE FROM audit_log WHERE id = :i",
        "TRUNCATE audit_log",
    ],
)
def test_app_role_cannot_change_audit_rows(
    app_engine: Engine, owner_engine: Engine, statement: str
) -> None:
    with owner_engine.begin() as conn:
        row_id = _audit_row(conn, _tenant(conn))
    params = {"i": row_id} if ":i" in statement else {}
    exc = _fails(app_engine, statement, ProgrammingError, **params)
    assert _sqlstate(exc) == "42501"  # insufficient_privilege: no grant at all
    assert "permission denied" in str(exc.orig)


@pytest.mark.parametrize(
    ("statement", "operation"),
    [
        ("UPDATE audit_log SET question = 'changed' WHERE id = :i", "UPDATE"),
        ("DELETE FROM audit_log WHERE id = :i", "DELETE"),
        ("TRUNCATE audit_log", "TRUNCATE"),
    ],
)
def test_owner_role_cannot_change_audit_rows_either(
    owner_engine: Engine, statement: str, operation: str
) -> None:
    with owner_engine.begin() as conn:
        row_id = _audit_row(conn, _tenant(conn))
    params = {"i": row_id} if ":i" in statement else {}
    exc = _fails(owner_engine, statement, ProgrammingError, **params)
    assert f"audit_log is append-only: {operation} is not allowed" in str(exc.orig)
    with owner_engine.connect() as conn:
        still_there = conn.execute(
            text("SELECT question FROM audit_log WHERE id = :i"), {"i": row_id}
        ).scalar_one()
    assert still_there == "q"


# ---- app role cannot change the schema --------------------------------------------------


@pytest.mark.parametrize(
    "statement",
    [
        "ALTER TABLE users ADD COLUMN sneaky text",
        "ALTER TABLE audit_log DISABLE TRIGGER audit_log_no_update_or_delete",
        "DROP TABLE sessions",
        "CREATE TABLE app.sneaky (id int)",
        "CREATE TABLE public.sneaky (id int)",
    ],
)
def test_app_role_cannot_alter_tables(app_engine: Engine, statement: str) -> None:
    exc = _fails(app_engine, statement, ProgrammingError)
    assert _sqlstate(exc) == "42501"


def test_app_role_cannot_write_tenants(app_engine: Engine) -> None:
    exc = _fails(app_engine, "INSERT INTO tenants (slug, name) VALUES ('x', 'x')", ProgrammingError)
    assert _sqlstate(exc) == "42501"


# ---- uniqueness and integrity -----------------------------------------------------------


def test_uniqueness_constraints_hold(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
        other_tenant = _tenant(conn)
        slug = conn.execute(
            text("SELECT slug FROM tenants WHERE id = :t"), {"t": tenant_id}
        ).scalar_one()
        email = f"{_unique('dup')}@test.example"
        conn.execute(
            text(
                "INSERT INTO users (tenant_id, email, name, password_hash, role) "
                "VALUES (:t, :e, 'U', 'x', 'admin')"
            ),
            {"t": tenant_id, "e": email},
        )
        group_id = _group(conn, tenant_id)
        group_slug = conn.execute(
            text("SELECT slug FROM groups WHERE id = :g"), {"g": group_id}
        ).scalar_one()
        acl_id = _acl(conn, tenant_id, [group_id])
        _document(conn, tenant_id, acl_id, content="same bytes")
        # Same file in another tenant is fine.
        _document(conn, other_tenant, _acl(conn, other_tenant), content="same bytes")

    duplicates = [
        ("INSERT INTO tenants (slug, name) VALUES (:s, 'Other')", {"s": slug}),
        (
            "INSERT INTO users (tenant_id, email, name, password_hash, role) "
            "VALUES (:t, :e, 'U', 'x', 'employee')",
            {"t": other_tenant, "e": email},
        ),
        (
            "INSERT INTO groups (tenant_id, slug, name, kind) VALUES (:t, :s, 'Other', 'project')",
            {"t": tenant_id, "s": group_slug},
        ),
        (
            "INSERT INTO acl_sets (tenant_id, visibility, group_ids) VALUES (:t, 'groups', :g)",
            {"t": tenant_id, "g": [group_id]},
        ),
        (
            "INSERT INTO documents (tenant_id, acl_set_id, title, filename, mime_type, sha256, "
            "size_bytes) VALUES (:t, :a, 'Again', 'a.md', 'text/markdown', :h, 10)",
            {"t": tenant_id, "a": acl_id, "h": hashlib.sha256(b"same bytes").hexdigest()},
        ),
    ]
    for sql, params in duplicates:
        exc = _fails(owner_engine, sql, IntegrityError, **params)
        assert _sqlstate(exc) == "23505", sql  # unique_violation


@pytest.mark.parametrize("email", ["Mixed.Case@test.example", "no-at-sign"])
def test_emails_must_be_lowercase_addresses(owner_engine: Engine, email: str) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
    exc = _fails(
        owner_engine,
        "INSERT INTO users (tenant_id, email, name, password_hash, role) "
        "VALUES (:t, :e, 'U', 'x', 'employee')",
        IntegrityError,
        t=tenant_id,
        e=email,
    )
    assert _sqlstate(exc) == "23514"  # check_violation


def test_group_membership_cannot_cross_tenants(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_a, tenant_b = _tenant(conn), _tenant(conn)
        user_a = _user(conn, tenant_a)
        group_b = _group(conn, tenant_b)
    for tenant_id in (tenant_a, tenant_b):
        exc = _fails(
            owner_engine,
            "INSERT INTO user_groups (tenant_id, user_id, group_id) VALUES (:t, :u, :g)",
            IntegrityError,
            t=tenant_id,
            u=user_a,
            g=group_b,
        )
        assert _sqlstate(exc) == "23503"  # foreign_key_violation


def test_document_cannot_use_another_tenants_acl_set(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_a, tenant_b = _tenant(conn), _tenant(conn)
        acl_b = _acl(conn, tenant_b)
    exc = _fails(
        owner_engine,
        "INSERT INTO documents (tenant_id, acl_set_id, title, filename, mime_type, sha256, "
        "size_bytes) VALUES (:t, :a, 'D', 'd.md', 'text/markdown', :h, 10)",
        IntegrityError,
        t=tenant_a,
        a=acl_b,
        h="0" * 64,
    )
    assert _sqlstate(exc) == "23503"


@pytest.mark.parametrize(
    ("visibility", "group_ids"),
    [("tenant", [1]), ("groups", []), ("groups", [3, 2]), ("groups", [2, 2])],
)
def test_acl_sets_must_be_canonical(
    owner_engine: Engine, visibility: str, group_ids: list[int]
) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
    exc = _fails(
        owner_engine,
        "INSERT INTO acl_sets (tenant_id, visibility, group_ids) VALUES (:t, :v, :g)",
        IntegrityError,
        t=tenant_id,
        v=visibility,
        g=group_ids,
    )
    assert _sqlstate(exc) == "23514"  # check_violation


def test_chunks_follow_their_documents_access(owner_engine: Engine, app_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
        group_id = _group(conn, tenant_id)
        public_acl = _acl(conn, tenant_id)
        restricted_acl = _acl(conn, tenant_id, [group_id])
        doc_id = _document(conn, tenant_id, public_acl, content=_unique("doc"))
        first = _chunk(conn, doc_id, tenant_id, public_acl, 0)
        second = _chunk(conn, doc_id, tenant_id, public_acl, 1)

    # The app role changes only the document; the database moves every chunk with it.
    with app_engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET acl_set_id = :a WHERE id = :d"),
            {"a": restricted_acl, "d": doc_id},
        )
        acls = conn.execute(
            text("SELECT DISTINCT acl_set_id FROM chunks WHERE id IN (:a, :b)"),
            {"a": first, "b": second},
        ).scalars()
        assert list(acls) == [restricted_acl]

    # A chunk can never carry different access from its document.
    exc = _fails(
        owner_engine,
        "INSERT INTO chunks (document_id, tenant_id, acl_set_id, ordinal, content, embedding, "
        "char_start, char_end, embedding_model) "
        "VALUES (:d, :t, :a, 5, 'text', CAST(:v AS vector), 0, 4, 'test/zero')",
        IntegrityError,
        d=doc_id,
        t=tenant_id,
        a=public_acl,
        v=ZERO_VECTOR,
    )
    assert _sqlstate(exc) == "23503"


def test_deleting_a_document_deletes_its_chunks(owner_engine: Engine, app_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
        acl = _acl(conn, tenant_id)
        doc_id = _document(conn, tenant_id, acl, content=_unique("doc"))
        _chunk(conn, doc_id, tenant_id, acl)
    with app_engine.begin() as conn:
        conn.execute(text("DELETE FROM documents WHERE id = :d"), {"d": doc_id})
        remaining = conn.execute(
            text("SELECT count(*) FROM chunks WHERE document_id = :d"), {"d": doc_id}
        ).scalar_one()
    assert remaining == 0
