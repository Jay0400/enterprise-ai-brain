from collections.abc import Callable

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.factory import create_app
from tests.conftest import UNREACHABLE_DB_URL, down_ollama, ready_ollama


def test_health_returns_503_when_database_is_unreachable(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(UNREACHABLE_DB_URL, db_connect_timeout_s=1), ready_ollama())
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "db": "unavailable",
        "ollama": "ok",
        "llm_provider": "ollama",
        "embedding_provider": "ollama",
    }
    # No internal details (hosts, users, driver messages) in the body.
    assert "127.0.0.1" not in response.text


def test_health_reports_each_dependency_separately(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(UNREACHABLE_DB_URL, db_connect_timeout_s=1), down_ollama())
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "db": "unavailable",
        "ollama": "unavailable",
        "llm_provider": "ollama",
        "embedding_provider": "ollama",
    }


def test_health_skips_ollama_when_cloud_providers_are_configured(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(
        UNREACHABLE_DB_URL,
        db_connect_timeout_s=1,
        llm_provider="groq",
        groq_api_key="gsk-test-key",
        embedding_provider="gemini",
        gemini_api_key="gm-test-key",
    )
    # down_ollama() would report "unavailable" if it were consulted; it must not be.
    app = create_app(settings, down_ollama())
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.json() == {
        "status": "unavailable",
        "db": "unavailable",
        "ollama": "not_used",
        "llm_provider": "groq",
        "embedding_provider": "gemini",
    }
    assert "test-key" not in response.text
