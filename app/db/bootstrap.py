"""One-time, idempotent database bootstrap, run as the Postgres superuser.

Creates the two login roles (brain_owner owns the schema and runs migrations; brain_app is
what the application uses), the `app` schema, and the extensions that need a superuser.
Table-level grants live in the migrations, next to the tables they protect.
"""

from __future__ import annotations

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL, make_url

from app.core.config import APP_ROLE, OWNER_ROLE

SCHEMA = "app"
EXTENSIONS = ("vector", "pg_search")


def libpq_conninfo(url: str | URL, *, database: str | None = None) -> str:
    """Turn a SQLAlchemy URL into a libpq connection string for psycopg."""
    parsed = make_url(url) if isinstance(url, str) else url
    if database is not None:
        parsed = parsed.set(database=database)
    return parsed.set(drivername="postgresql").render_as_string(hide_password=False)


def bootstrap(admin_url: str, owner_url: str, app_url: str, *, connect_timeout_s: int = 5) -> None:
    """Create roles, schema, and extensions in the database named by owner_url."""
    owner, app = make_url(owner_url), make_url(app_url)
    if owner.username != OWNER_ROLE or app.username != APP_ROLE:
        raise ValueError(f"owner and app URLs must use roles {OWNER_ROLE} and {APP_ROLE}")
    database = owner.database
    if not database or database != app.database:
        raise ValueError("owner and app URLs must name the same database")

    conninfo = libpq_conninfo(admin_url, database=database)
    with psycopg.connect(conninfo, connect_timeout=connect_timeout_s, autocommit=True) as conn:
        for role, password in ((OWNER_ROLE, owner.password), (APP_ROLE, app.password)):
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            if exists is None:
                conn.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION"
                    ).format(sql.Identifier(role))
                )
            if password:
                # Utility statements take no bind parameters; Literal quotes the value safely.
                conn.execute(
                    sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(str(password))
                    )
                )

        db = sql.Identifier(database)
        owner_role, app_role, schema = (
            sql.Identifier(OWNER_ROLE),
            sql.Identifier(APP_ROLE),
            sql.Identifier(SCHEMA),
        )
        for extension in EXTENSIONS:
            conn.execute(
                sql.SQL("CREATE EXTENSION IF NOT EXISTS {}").format(sql.Identifier(extension))
            )
        statements: list[sql.SQL | sql.Composed] = [
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(db, owner_role, app_role),
            # Postgres 15+ already denies this by default; stated explicitly for clarity.
            sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC"),
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {} AUTHORIZATION {}").format(schema, owner_role),
            sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, app_role),
            # pg_search's `pdb` schema: tokenizer types for the BM25 index (owner) and
            # pdb.score() at query time (app). Stated explicitly rather than relying on the
            # extension's default privileges.
            sql.SQL("GRANT USAGE ON SCHEMA pdb TO {}, {}").format(owner_role, app_role),
            sql.SQL("ALTER ROLE {} IN DATABASE {} SET search_path = {}, public").format(
                owner_role, db, schema
            ),
            sql.SQL("ALTER ROLE {} IN DATABASE {} SET search_path = {}, public").format(
                app_role, db, schema
            ),
        ]
        for statement in statements:
            conn.execute(statement)
