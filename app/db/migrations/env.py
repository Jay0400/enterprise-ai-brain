"""Alembic environment. Run migrations through `python -m app.db.manage`, which passes the URL."""

from alembic import context
from sqlalchemy import create_engine, pool

database_url = context.config.attributes.get("database_url")
if not database_url:
    raise RuntimeError("Run migrations with `python -m app.db.manage migrate`.")
if context.is_offline_mode():
    raise RuntimeError("Offline (SQL script) migrations are not supported.")

engine = create_engine(
    database_url,
    poolclass=pool.NullPool,
    connect_args={
        "connect_timeout": context.config.attributes.get("connect_timeout_s", 5),
        # Every object lives in the `app` schema; extension types (vector) live in public.
        # lock_timeout stops a migration from queueing forever behind a long transaction.
        "options": "-c search_path=app,public -c lock_timeout=10s",
    },
)
try:
    with engine.connect() as connection:
        context.configure(connection=connection, version_table_schema="app")
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
