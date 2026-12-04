import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import ConfigError, load_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
SECRET_PASSWORD = "s3cr3t-value-that-must-not-leak"


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in ("DATABASE_URL", "APP_ENV", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_missing_database_url_fails_with_field_name(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_settings(env_file=None)


def test_invalid_database_url_does_not_echo_value(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DATABASE_URL", f"mysql://user:{SECRET_PASSWORD}@host/db")
    with pytest.raises(ConfigError) as exc_info:
        load_settings(env_file=None)
    assert "DATABASE_URL" in str(exc_info.value)
    assert SECRET_PASSWORD not in str(exc_info.value)


def test_invalid_enum_value_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    clean_env.setenv("APP_ENV", "staging")
    with pytest.raises(ConfigError, match="APP_ENV"):
        load_settings(env_file=None)


def test_valid_settings_hide_secret_in_repr(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DATABASE_URL", f"postgresql+psycopg://u:{SECRET_PASSWORD}@localhost/db")
    settings = load_settings(env_file=None)
    assert settings.app_env == "local"
    assert SECRET_PASSWORD not in repr(settings)
    assert SECRET_PASSWORD not in str(settings.model_dump())


def test_entrypoint_exits_with_json_error_when_config_missing(tmp_path: Path) -> None:
    """Fail-fast startup: importing the ASGI entrypoint without DATABASE_URL exits with code 1."""
    env = {k: v for k, v in os.environ.items() if k not in {"DATABASE_URL", "APP_ENV"}}
    env["PYTHONPATH"] = str(REPO_ROOT)
    # Run from an empty directory so no .env file is picked up.
    result = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 1
    lines = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    assert any(
        line["event"] == "config_error" and "DATABASE_URL" in line["detail"] for line in lines
    )
