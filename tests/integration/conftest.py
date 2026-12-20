"""Fixtures for tests that need the real schema.

Each test session creates its own throwaway database (brain_test_<random>), bootstraps and
migrates it, and drops it at the end, so the developer's database is never touched. The
cluster-wide roles brain_owner and brain_app use the passwords from MIGRATION_DATABASE_URL
and DATABASE_URL, so running the tests does not change the developer's credentials.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url

from app.core.config import APP_ROLE, OWNER_ROLE
from app.db.bootstrap import bootstrap, libpq_conninfo
from app.db.catalog import load_catalog
from app.db.manage import migrate
from app.db.seed import seed
from app.eval.corpus import Manifest, load_manifest
from app.ingest.pipeline import CorpusIngestResult, ingest_corpus
from app.llm.fake import HashingEmbeddings

# Password for the corpus users seeded into test databases (set once, when a user is created).
SEED_PASSWORD = "seed-password-for-tests"
CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


class _RoleEnv(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    migration_database_url: str | None = None
    database_url: str | None = None


@dataclass(frozen=True)
class TestDatabase:
    __test__ = False  # not a test class, despite the name

    name: str
    # URLs contain passwords: keep them out of repr, so failing tests never print them.
    admin_url: str = field(repr=False)  # superuser, connected to this database
    owner_url: str = field(repr=False)
    app_url: str = field(repr=False)


def _role_url(admin_url: str, env_url: str | None, role: str, database: str) -> str:
    if not env_url or make_url(env_url).username != role:
        pytest.fail(
            f"Set {'MIGRATION_DATABASE_URL' if role == OWNER_ROLE else 'DATABASE_URL'} "
            f"(role {role}) in the environment or .env; see .env.example."
        )
    password = make_url(env_url).password
    return (
        make_url(admin_url)
        .set(username=role, password=password, database=database)
        .render_as_string(hide_password=False)
    )


def create_test_database(admin_url: str) -> TestDatabase:
    """Create and bootstrap an empty database. The caller must drop it."""
    roles = _RoleEnv()
    name = f"brain_test_{secrets.token_hex(4)}"
    with psycopg.connect(libpq_conninfo(admin_url), autocommit=True, connect_timeout=5) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    db = TestDatabase(
        name=name,
        admin_url=make_url(admin_url).set(database=name).render_as_string(hide_password=False),
        owner_url=_role_url(admin_url, roles.migration_database_url, OWNER_ROLE, name),
        app_url=_role_url(admin_url, roles.database_url, APP_ROLE, name),
    )
    bootstrap(db.admin_url, db.owner_url, db.app_url)
    return db


def drop_test_database(admin_url: str, name: str) -> None:
    with psycopg.connect(libpq_conninfo(admin_url), autocommit=True, connect_timeout=5) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


@pytest.fixture
def empty_database(test_database_url: str) -> Iterator[TestDatabase]:
    """A bootstrapped database with no migrations applied (one per test)."""
    db = create_test_database(test_database_url)
    try:
        yield db
    finally:
        drop_test_database(test_database_url, db.name)


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> Iterator[TestDatabase]:
    """A bootstrapped database migrated to head, shared by the session."""
    db = create_test_database(test_database_url)
    try:
        migrate(db.owner_url)
        yield db
    finally:
        drop_test_database(test_database_url, db.name)


def _engine(url: str) -> Engine:
    return create_engine(url, connect_args={"connect_timeout": 5})


@pytest.fixture(scope="session")
def owner_engine(migrated_database: TestDatabase) -> Iterator[Engine]:
    engine = _engine(migrated_database.owner_url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app_engine(migrated_database: TestDatabase) -> Iterator[Engine]:
    engine = _engine(migrated_database.app_url)
    yield engine
    engine.dispose()


@dataclass(frozen=True)
class IngestedCorpus:
    manifest: Manifest
    first_run: CorpusIngestResult


def _never_sleep(_seconds: float) -> None:
    raise AssertionError("the fake embedder never rate-limits")


@pytest.fixture(scope="session")
def ingested_corpus(owner_engine: Engine, app_engine: Engine) -> IngestedCorpus:
    """The frozen corpus seeded, catalogued and ingested (as the app role) with the offline
    hashing embedder, so CI needs no API key. Shared by the ingest, retrieval and eval tests."""
    manifest = load_manifest(CORPUS)
    seed(owner_engine, manifest, SEED_PASSWORD)
    load_catalog(owner_engine, manifest, CORPUS)
    first = ingest_corpus(app_engine, HashingEmbeddings(), manifest, CORPUS, sleep=_never_sleep)
    return IngestedCorpus(manifest=manifest, first_run=first)
