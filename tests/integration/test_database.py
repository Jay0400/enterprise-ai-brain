from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core.config import Settings
from app.factory import create_app
from tests.conftest import down_ollama, ready_ollama

pytestmark = pytest.mark.integration


def test_health_returns_200_when_database_is_up(
    make_settings: Callable[..., Settings], test_database_url: str
) -> None:
    app = create_app(make_settings(test_database_url), ready_ollama())
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "db": "ok",
        "ollama": "ok",
        "llm_provider": "ollama",
        "embedding_provider": "ollama",
    }


def test_health_returns_503_when_only_ollama_is_down(
    make_settings: Callable[..., Settings], test_database_url: str
) -> None:
    app = create_app(make_settings(test_database_url), down_ollama())
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "db": "ok",
        "ollama": "unavailable",
        "llm_provider": "ollama",
        "embedding_provider": "ollama",
    }


def test_required_extensions_are_available(test_database_url: str) -> None:
    """The pinned ParadeDB image must ship both BM25 (pg_search) and pgvector."""
    engine = create_engine(test_database_url, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT name, default_version FROM pg_available_extensions "
                    "WHERE name IN ('pg_search', 'vector')"
                )
            ).all()
            server_version = conn.execute(text("SHOW server_version")).scalar_one()
    finally:
        engine.dispose()
    available = {str(row[0]): str(row[1]) for row in rows}
    assert set(available) == {"pg_search", "vector"}
    assert str(server_version).startswith("18.")


def test_statement_timeout_is_applied(
    make_settings: Callable[..., Settings], test_database_url: str
) -> None:
    app = create_app(make_settings(test_database_url, db_statement_timeout_ms=1500))
    with app.state.engine.connect() as conn:
        timeout = conn.execute(text("SHOW statement_timeout")).scalar_one()
    app.state.engine.dispose()
    assert timeout == "1500ms"
