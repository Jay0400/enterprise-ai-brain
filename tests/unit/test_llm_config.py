"""LLM_PROVIDER / EMBEDDING_PROVIDER resolution and fail-fast validation."""

import pytest

from app.core.config import ConfigError, load_settings

DB_URL = "postgresql+psycopg://u:p@localhost/db"
GROQ_KEY = "gsk-secret-groq-key-value"
GEMINI_KEY = "gm-secret-gemini-key-value"
_PROVIDER_VARS = (
    "LLM_PROVIDER",
    "EMBEDDING_PROVIDER",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_BASE_URL",
    "GEMINI_BASE_URL",
)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in _PROVIDER_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    return monkeypatch


@pytest.mark.parametrize(
    ("keys", "llm", "embeddings"),
    [
        ({}, "ollama", "ollama"),
        ({"GROQ_API_KEY": GROQ_KEY}, "groq", "ollama"),
        ({"GEMINI_API_KEY": GEMINI_KEY}, "gemini", "gemini"),
        ({"GROQ_API_KEY": GROQ_KEY, "GEMINI_API_KEY": GEMINI_KEY}, "groq", "gemini"),
        ({"GROQ_API_KEY": "   "}, "ollama", "ollama"),  # blank means unset
    ],
)
def test_providers_default_from_the_keys_that_are_set(
    env: pytest.MonkeyPatch, keys: dict[str, str], llm: str, embeddings: str
) -> None:
    for name, value in keys.items():
        env.setenv(name, value)
    settings = load_settings(env_file=None)
    assert (settings.llm_provider, settings.embedding_provider) == (llm, embeddings)
    assert settings.uses_ollama == ("ollama" in (llm, embeddings))


def test_explicit_provider_wins_over_the_default(env: pytest.MonkeyPatch) -> None:
    env.setenv("GROQ_API_KEY", GROQ_KEY)
    env.setenv("LLM_PROVIDER", "ollama")
    assert load_settings(env_file=None).llm_provider == "ollama"


@pytest.mark.parametrize(
    ("variables", "expected"),
    [
        ({"LLM_PROVIDER": "groq"}, "GROQ_API_KEY"),
        ({"LLM_PROVIDER": "gemini"}, "GEMINI_API_KEY"),
        ({"EMBEDDING_PROVIDER": "gemini", "GROQ_API_KEY": GROQ_KEY}, "GEMINI_API_KEY"),
    ],
)
def test_a_chosen_provider_without_its_key_fails_at_startup(
    env: pytest.MonkeyPatch, variables: dict[str, str], expected: str
) -> None:
    for name, value in variables.items():
        env.setenv(name, value)
    with pytest.raises(ConfigError, match=expected) as info:
        load_settings(env_file=None)
    assert GROQ_KEY not in str(info.value)


def test_unknown_provider_is_rejected(env: pytest.MonkeyPatch) -> None:
    env.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ConfigError, match="LLM_PROVIDER"):
        load_settings(env_file=None)


def test_groq_cannot_be_used_for_embeddings(env: pytest.MonkeyPatch) -> None:
    env.setenv("EMBEDDING_PROVIDER", "groq")
    with pytest.raises(ConfigError, match="EMBEDDING_PROVIDER"):
        load_settings(env_file=None)


def test_cloud_base_urls_must_be_https(env: pytest.MonkeyPatch) -> None:
    env.setenv("GROQ_BASE_URL", "http://api.groq.com/openai/v1")
    with pytest.raises(ConfigError, match="GROQ_BASE_URL"):
        load_settings(env_file=None)


def test_api_keys_are_hidden(env: pytest.MonkeyPatch) -> None:
    env.setenv("GROQ_API_KEY", GROQ_KEY)
    env.setenv("GEMINI_API_KEY", GEMINI_KEY)
    settings = load_settings(env_file=None)
    for shown in (repr(settings), str(settings.model_dump())):
        assert GROQ_KEY not in shown
        assert GEMINI_KEY not in shown
