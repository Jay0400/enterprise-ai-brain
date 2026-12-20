"""Database setup CLI.

Usage:
    uv run python -m app.db.manage setup       # bootstrap + migrate + seed + catalog (idempotent)
    uv run python -m app.db.manage bootstrap   # roles, schema, extensions (superuser)
    uv run python -m app.db.manage migrate     # alembic upgrade head (as brain_owner)
    uv run python -m app.db.manage downgrade   # alembic downgrade to base, or --to REVISION
    uv run python -m app.db.manage seed        # tenants, groups, users from the corpus manifest
    uv run python -m app.db.manage catalog     # corpus documents and their access settings
    uv run python -m app.db.manage current     # print the applied migration revision

Reads DATABASE_ADMIN_URL, MIGRATION_DATABASE_URL, DATABASE_URL and SEED_USER_PASSWORD
from the environment or .env (see .env.example).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine

from app.core.config import AdminSettings, ConfigError, load_admin_settings
from app.core.logging import configure_logging, get_logger
from app.db.bootstrap import bootstrap
from app.db.catalog import load_catalog
from app.db.seed import seed
from app.eval.corpus import CORPUS_DIR, load_manifest

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

logger = get_logger("app.db.manage")


def alembic_config(database_url: str, connect_timeout_s: int = 5) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["database_url"] = database_url
    config.attributes["connect_timeout_s"] = connect_timeout_s
    return config


def migrate(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)


def downgrade(database_url: str, revision: str = "base") -> None:
    command.downgrade(alembic_config(database_url), revision)


def current_revision(database_url: str) -> str | None:
    engine = create_engine(database_url, connect_args={"options": "-c search_path=app,public"})
    try:
        with engine.connect() as conn:
            return MigrationContext.configure(
                conn, opts={"version_table_schema": "app"}
            ).get_current_revision()
    finally:
        engine.dispose()


def run_seed(settings: AdminSettings, manifest_dir: Path = CORPUS_DIR) -> None:
    if settings.seed_user_password is None:
        raise ConfigError("Missing or invalid environment variables: SEED_USER_PASSWORD (missing)")
    engine = create_engine(
        settings.migration_database_url.get_secret_value(),
        connect_args={"connect_timeout": settings.db_connect_timeout_s},
    )
    try:
        result = seed(
            engine, load_manifest(manifest_dir), settings.seed_user_password.get_secret_value()
        )
    finally:
        engine.dispose()
    logger.info(
        "seed_done",
        created=result.created,
        updated=result.updated,
        removed_memberships=result.removed_memberships,
    )


def run_catalog(settings: AdminSettings, corpus_dir: Path = CORPUS_DIR) -> None:
    engine = create_engine(
        settings.migration_database_url.get_secret_value(),
        connect_args={"connect_timeout": settings.db_connect_timeout_s},
    )
    try:
        result = load_catalog(engine, load_manifest(corpus_dir), corpus_dir)
    finally:
        engine.dispose()
    logger.info(
        "catalog_done",
        created=result.created,
        updated=result.updated,
        unchanged=result.unchanged,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Database setup")
    parser.add_argument(
        "command",
        choices=["setup", "bootstrap", "migrate", "downgrade", "seed", "catalog", "current"],
    )
    parser.add_argument("--to", default=None, help="target revision for migrate/downgrade")
    args = parser.parse_args(argv)

    configure_logging("INFO")
    try:
        settings = load_admin_settings()
    except ConfigError as exc:
        logger.error("config_error", detail=str(exc))
        return 1

    admin = settings.database_admin_url.get_secret_value()
    owner = settings.migration_database_url.get_secret_value()
    app = settings.database_url.get_secret_value()

    if args.command in {"setup", "bootstrap"}:
        bootstrap(admin, owner, app, connect_timeout_s=settings.db_connect_timeout_s)
        logger.info("bootstrap_done")
    if args.command in {"setup", "migrate"}:
        migrate(owner, args.to or "head")
        logger.info("migrate_done", revision=current_revision(owner))
    if args.command == "downgrade":
        downgrade(owner, args.to or "base")
        logger.info("downgrade_done", revision=current_revision(owner))
    if args.command in {"setup", "seed"}:
        try:
            run_seed(settings)
        except ConfigError as exc:
            logger.error("config_error", detail=str(exc))
            return 1
    if args.command in {"setup", "catalog"}:
        run_catalog(settings)
    if args.command == "current":
        print(current_revision(owner) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
