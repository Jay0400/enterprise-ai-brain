"""The per-tenant audit hash chain (migration 0003) and its verifier, on real Postgres."""

from __future__ import annotations

import itertools
import threading
import uuid
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, create_engine, text

from app.audit.chain import verify_chain
from app.db.manage import migrate
from tests.integration.conftest import TestDatabase

pytestmark = pytest.mark.integration


def _tenant(conn: Connection) -> int:
    slug = f"chain-{uuid.uuid4().hex[:10]}"
    return int(
        conn.execute(
            text("INSERT INTO tenants (slug, name) VALUES (:s, :s) RETURNING id"), {"s": slug}
        ).scalar_one()
    )


def _event(conn: Connection, tenant_id: int, **extra: Any) -> None:
    conn.execute(
        text(
            "INSERT INTO audit_log (tenant_id, event_type, request_id, details) "
            "VALUES (:t, 'auth.logout', :r, CAST(:d AS jsonb))"
        ),
        {"t": tenant_id, "r": uuid.uuid4().hex, "d": extra.get("details", '{"n": 1}')},
    )


def _new_tenant_with_events(engine: Engine, count: int) -> int:
    with engine.begin() as conn:
        tenant_id = _tenant(conn)
    for i in range(count):
        with engine.begin() as conn:
            _event(conn, tenant_id, details=f'{{"n": {i}}}')
    return tenant_id


def _tamper(owner_engine: Engine, sql: str, **params: Any) -> None:
    """Change audit rows the only way possible: as the owner, with the guard trigger off."""
    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_no_update_or_delete"))
        conn.execute(text(sql), params)
        conn.execute(text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_no_update_or_delete"))


def test_inserts_build_a_valid_chain(app_engine: Engine, owner_engine: Engine) -> None:
    tenant_id = _new_tenant_with_events(owner_engine, 5)
    with app_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT chain_seq, prev_hash, row_hash FROM audit_log "
                "WHERE tenant_id = :t ORDER BY chain_seq"
            ),
            {"t": tenant_id},
        ).all()
        report = verify_chain(conn, tenant_id)
    assert [r.chain_seq for r in rows] == [1, 2, 3, 4, 5]
    assert rows[0].prev_hash is None
    for before, after in itertools.pairwise(rows):
        assert after.prev_hash == before.row_hash
    assert len({bytes(r.row_hash) for r in rows}) == 5
    assert report.ok
    assert report.rows == 5
    assert report.head_hash == bytes(rows[-1].row_hash).hex()


def test_each_tenant_has_its_own_chain(owner_engine: Engine) -> None:
    first = _new_tenant_with_events(owner_engine, 2)
    second = _new_tenant_with_events(owner_engine, 1)
    with owner_engine.connect() as conn:
        seqs = conn.execute(
            text("SELECT tenant_id, chain_seq FROM audit_log WHERE tenant_id IN (:a, :b)"),
            {"a": first, "b": second},
        ).all()
    assert sorted((r.tenant_id, r.chain_seq) for r in seqs) == [(first, 1), (first, 2), (second, 1)]


def test_values_supplied_by_the_caller_are_replaced(
    app_engine: Engine, owner_engine: Engine
) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
    with app_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO audit_log (tenant_id, event_type, chain_seq, prev_hash, row_hash) "
                "VALUES (:t, 'auth.logout', 99, NULL, :h)"
            ),
            {"t": tenant_id, "h": b"\x00" * 32},
        )
    with app_engine.connect() as conn:
        row = conn.execute(
            text("SELECT chain_seq, row_hash FROM audit_log WHERE tenant_id = :t"), {"t": tenant_id}
        ).one()
        assert verify_chain(conn, tenant_id).ok
    assert row.chain_seq == 1
    assert bytes(row.row_hash) != b"\x00" * 32


def test_an_edited_row_is_detected(app_engine: Engine, owner_engine: Engine) -> None:
    tenant_id = _new_tenant_with_events(owner_engine, 4)
    _tamper(
        owner_engine,
        "UPDATE audit_log SET details = '{\"n\": 999}' WHERE tenant_id = :t AND chain_seq = 3",
        t=tenant_id,
    )
    with app_engine.connect() as conn:
        report = verify_chain(conn, tenant_id)
    assert not report.ok
    assert report.first_bad_seq == 3
    assert report.rows == 2
    assert report.problem is not None
    assert "changed" in report.problem


def test_a_deleted_row_is_detected(app_engine: Engine, owner_engine: Engine) -> None:
    tenant_id = _new_tenant_with_events(owner_engine, 4)
    _tamper(
        owner_engine, "DELETE FROM audit_log WHERE tenant_id = :t AND chain_seq = 2", t=tenant_id
    )
    with app_engine.connect() as conn:
        report = verify_chain(conn, tenant_id)
    assert not report.ok
    assert report.first_bad_seq == 2
    assert report.problem is not None
    assert "missing" in report.problem


def test_a_rehashed_row_still_breaks_the_next_link(
    app_engine: Engine, owner_engine: Engine
) -> None:
    """Recomputing one row's hash after editing it is not enough: the next row's prev_hash
    still points at the old hash."""
    tenant_id = _new_tenant_with_events(owner_engine, 3)
    _tamper(
        owner_engine,
        "UPDATE audit_log a SET details = '{\"n\": 999}' WHERE tenant_id = :t AND chain_seq = 2",
        t=tenant_id,
    )
    _tamper(
        owner_engine,
        "UPDATE audit_log a SET row_hash = sha256(coalesce(a.prev_hash, ''::bytea) "
        "|| convert_to(app.audit_log_payload(a), 'UTF8')) WHERE tenant_id = :t AND chain_seq = 2",
        t=tenant_id,
    )
    with app_engine.connect() as conn:
        report = verify_chain(conn, tenant_id)
    assert not report.ok
    assert report.first_bad_seq == 3
    assert report.problem == "does not link to the previous row"


def test_concurrent_inserts_never_fork_the_chain(app_engine: Engine, owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        tenant_id = _tenant(conn)
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            for _ in range(10):
                with app_engine.begin() as conn:
                    _event(conn, tenant_id)
        except BaseException as exc:  # surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=writer) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors
    with app_engine.connect() as conn:
        report = verify_chain(conn, tenant_id)
    assert report.ok
    assert report.rows == 60


def test_upgrade_chains_rows_written_before_0003(empty_database: TestDatabase) -> None:
    owner = empty_database.owner_url
    migrate(owner, "0002")
    engine = create_engine(owner)
    try:
        with engine.begin() as conn:
            tenants = [_tenant(conn), _tenant(conn)]
            for i in range(3):
                for tenant_id in tenants:
                    conn.execute(
                        text(
                            "INSERT INTO audit_log (tenant_id, event_type, details) "
                            "VALUES (:t, 'auth.logout', CAST(:d AS jsonb))"
                        ),
                        {"t": tenant_id, "d": f'{{"n": {i}}}'},
                    )
        migrate(owner)
        with engine.begin() as conn:
            _event(conn, tenants[0])  # a new row continues the backfilled chain
        with engine.connect() as conn:
            reports = [verify_chain(conn, t) for t in tenants]
    finally:
        engine.dispose()
    assert [(r.ok, r.rows) for r in reports] == [(True, 4), (True, 3)]
