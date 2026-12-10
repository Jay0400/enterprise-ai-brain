"""Idempotent seed of tenants, groups, users, and group memberships from the corpus manifest.

Runs as brain_owner. Re-running changes nothing unless the manifest changed:
- tenants and groups are upserted by slug, users by email;
- a password is set only when a user is first created (re-runs never rotate it);
- each seeded user's group memberships are made to match the manifest exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import Connection, Engine, text

from app.auth.passwords import hash_password
from app.eval.corpus import Manifest, Tenant


class SeedError(RuntimeError):
    pass


@dataclass
class SeedResult:
    created: dict[str, int] = field(
        default_factory=lambda: {"tenants": 0, "groups": 0, "users": 0, "memberships": 0}
    )
    updated: dict[str, int] = field(default_factory=lambda: {"tenants": 0, "groups": 0, "users": 0})
    removed_memberships: int = 0

    @property
    def changed(self) -> bool:
        return bool(
            sum(self.created.values()) + sum(self.updated.values()) + self.removed_memberships
        )


# `xmax = 0` is true only for a row this statement inserted, which tells inserts from updates.
_UPSERT_TENANT = text(
    """
    INSERT INTO app.tenants (slug, name) VALUES (:slug, :name)
    ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name
        WHERE app.tenants.name IS DISTINCT FROM EXCLUDED.name
    RETURNING id, (xmax = 0) AS inserted
    """
)
_UPSERT_GROUP = text(
    """
    INSERT INTO app.groups (tenant_id, slug, name, kind) VALUES (:tenant_id, :slug, :name, :kind)
    ON CONFLICT (tenant_id, slug) DO UPDATE SET name = EXCLUDED.name, kind = EXCLUDED.kind
        WHERE (app.groups.name, app.groups.kind) IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.kind)
    RETURNING id, (xmax = 0) AS inserted
    """
)
_UPSERT_USER = text(
    """
    INSERT INTO app.users (tenant_id, email, name, password_hash, role)
    VALUES (:tenant_id, :email, :name, :password_hash, :role)
    ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name, role = EXCLUDED.role
        WHERE app.users.tenant_id = EXCLUDED.tenant_id
          AND (app.users.name, app.users.role) IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.role)
    RETURNING id, (xmax = 0) AS inserted
    """
)


def _id_by_key(conn: Connection, sql: str, **params: object) -> int:
    return int(conn.execute(text(sql), params).scalar_one())


def _seed_tenant(conn: Connection, tenant: Tenant, password: str, result: SeedResult) -> None:
    row = conn.execute(_UPSERT_TENANT, {"slug": tenant.slug, "name": tenant.name}).first()
    if row is None:  # unchanged: nothing returned
        tenant_id = _id_by_key(conn, "SELECT id FROM app.tenants WHERE slug = :s", s=tenant.slug)
    else:
        tenant_id = row.id
        (result.created if row.inserted else result.updated)["tenants"] += 1

    group_ids: dict[str, int] = {}
    for group in tenant.groups:
        params = {
            "tenant_id": tenant_id,
            "slug": group.slug,
            "name": group.name,
            "kind": group.kind,
        }
        row = conn.execute(_UPSERT_GROUP, params).first()
        if row is None:
            group_ids[group.slug] = _id_by_key(
                conn,
                "SELECT id FROM app.groups WHERE tenant_id = :t AND slug = :s",
                t=tenant_id,
                s=group.slug,
            )
        else:
            group_ids[group.slug] = row.id
            (result.created if row.inserted else result.updated)["groups"] += 1

    for user in tenant.users:
        existing = conn.execute(
            text("SELECT id, tenant_id FROM app.users WHERE email = :e"), {"e": user.email}
        ).first()
        if existing is not None and existing.tenant_id != tenant_id:
            raise SeedError(f"user {user.email} already exists in another tenant")
        row = conn.execute(
            _UPSERT_USER,
            {
                "tenant_id": tenant_id,
                "email": user.email,
                "name": user.name,
                # Hashing is slow on purpose; only hash when the user will actually be created.
                "password_hash": hash_password(password) if existing is None else "unused",
                "role": user.role,
            },
        ).first()
        if row is None:  # unchanged existing user: the upsert's WHERE skipped the update
            if existing is None:
                raise SeedError(f"user {user.email} was neither inserted nor found")
            user_id = int(existing.id)
        else:
            user_id = row.id
            (result.created if row.inserted else result.updated)["users"] += 1

        wanted = {group_ids[slug] for slug in user.groups}
        current = set(
            conn.execute(
                text("SELECT group_id FROM app.user_groups WHERE user_id = :u"), {"u": user_id}
            ).scalars()
        )
        for group_id in sorted(wanted - current):
            conn.execute(
                text(
                    "INSERT INTO app.user_groups (tenant_id, user_id, group_id) VALUES (:t, :u, :g)"
                ),
                {"t": tenant_id, "u": user_id, "g": group_id},
            )
            result.created["memberships"] += 1
        for group_id in sorted(current - wanted):
            conn.execute(
                text("DELETE FROM app.user_groups WHERE user_id = :u AND group_id = :g"),
                {"u": user_id, "g": group_id},
            )
            result.removed_memberships += 1


def seed(engine: Engine, manifest: Manifest, password: str) -> SeedResult:
    """Apply the manifest's tenants, groups, and users in one transaction."""
    result = SeedResult()
    with engine.begin() as conn:
        for tenant in manifest.tenants:
            _seed_tenant(conn, tenant, password, result)
    return result
