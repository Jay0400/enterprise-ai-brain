"""Seeding tenants, groups and users from the frozen corpus manifest."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from app.auth.passwords import verify_password
from app.db.seed import SeedError, seed
from app.eval.corpus import Manifest, Tenant, load_manifest
from tests.integration.conftest import SEED_PASSWORD

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = SEED_PASSWORD


@pytest.fixture(scope="module")
def manifest(owner_engine: Engine) -> Manifest:
    manifest = load_manifest(ROOT / "data" / "corpus")
    seed(owner_engine, manifest, PASSWORD)
    return manifest


def _with_tenants(manifest: Manifest, tenants: list[Tenant]) -> Manifest:
    # model_copy skips validation, so tests can build inputs the manifest validator would reject.
    return manifest.model_copy(update={"tenants": tenants})


def _memberships(engine: Engine) -> set[tuple[str, str]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT u.email, g.slug FROM user_groups ug "
                "JOIN users u ON u.id = ug.user_id JOIN groups g ON g.id = ug.group_id"
            )
        ).all()
    return {(r.email, r.slug) for r in rows}


def test_seed_creates_everything_in_the_manifest(manifest: Manifest, app_engine: Engine) -> None:
    tenants = manifest.tenants
    with app_engine.connect() as conn:  # the app role can read what the owner seeded
        slugs = set(conn.execute(text("SELECT slug FROM tenants")).scalars())
        users = {(r.email, r.role) for r in conn.execute(text("SELECT email, role FROM users"))}
        groups = {
            (r.tenant, r.slug)
            for r in conn.execute(
                text(
                    "SELECT t.slug AS tenant, g.slug FROM groups g "
                    "JOIN tenants t ON t.id = g.tenant_id"
                )
            )
        }

    assert {t.slug for t in tenants} <= slugs
    assert {(u.email, u.role) for t in tenants for u in t.users} <= users
    assert {(t.slug, g.slug) for t in tenants for g in t.groups} <= groups
    expected = {(u.email, g) for t in tenants for u in t.users for g in u.groups}
    seeded_emails = {u.email for t in tenants for u in t.users}
    assert {m for m in _memberships(app_engine) if m[0] in seeded_emails} == expected


def test_seeded_password_is_an_argon2id_hash_that_verifies(
    manifest: Manifest, owner_engine: Engine
) -> None:
    email = manifest.tenants[0].users[0].email
    with owner_engine.connect() as conn:
        password_hash = conn.execute(
            text("SELECT password_hash FROM users WHERE email = :e"), {"e": email}
        ).scalar_one()
    assert password_hash.startswith("$argon2id$")
    assert PASSWORD not in password_hash
    assert verify_password(password_hash, PASSWORD)
    assert not verify_password(password_hash, "wrong password")


def test_seed_is_idempotent_and_never_rotates_passwords(
    manifest: Manifest, owner_engine: Engine
) -> None:
    query = text("SELECT id, email, password_hash FROM users ORDER BY id")
    with owner_engine.connect() as conn:
        before = conn.execute(query).all()
    memberships_before = _memberships(owner_engine)

    result = seed(owner_engine, manifest, "a-different-password")

    assert not result.changed
    with owner_engine.connect() as conn:
        assert conn.execute(query).all() == before
    assert _memberships(owner_engine) == memberships_before


def test_seed_makes_memberships_match_the_manifest(
    manifest: Manifest, owner_engine: Engine
) -> None:
    tenant = manifest.tenants[0]
    user = next(u for u in tenant.users if len(u.groups) >= 2)
    dropped = user.groups[-1]
    fewer = user.model_copy(update={"groups": user.groups[:-1]})
    changed = tenant.model_copy(update={"users": [fewer if u is user else u for u in tenant.users]})

    result = seed(owner_engine, _with_tenants(manifest, [changed]), PASSWORD)
    assert result.removed_memberships == 1
    assert (user.email, dropped) not in _memberships(owner_engine)

    restored = seed(owner_engine, manifest, PASSWORD)
    assert restored.created["memberships"] == 1
    assert (user.email, dropped) in _memberships(owner_engine)


def test_seed_refuses_to_move_a_user_to_another_tenant(
    manifest: Manifest, owner_engine: Engine
) -> None:
    first, second = manifest.tenants[0], manifest.tenants[1]
    intruder = second.users[0].model_copy(update={"email": first.users[0].email, "groups": []})
    bad = second.model_copy(update={"users": [intruder]})

    with pytest.raises(SeedError, match="another tenant"):
        seed(owner_engine, _with_tenants(manifest, [bad]), PASSWORD)

    with owner_engine.connect() as conn:  # the whole seed rolled back
        tenant_slug = conn.execute(
            text(
                "SELECT t.slug FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.email = :e"
            ),
            {"e": first.users[0].email},
        ).scalar_one()
    assert tenant_slug == first.slug
