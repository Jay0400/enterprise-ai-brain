import pytest

from app.core.config import ConfigError, load_admin_settings

SECRET = "s3cr3t-value-that-must-not-leak"
ADMIN = f"postgresql+psycopg://postgres:{SECRET}@db:5432/brain"
OWNER = f"postgresql+psycopg://brain_owner:{SECRET}@db:5432/brain"
APP = f"postgresql+psycopg://brain_app:{SECRET}@db:5432/brain"
VARIABLES = (
    "DATABASE_ADMIN_URL",
    "MIGRATION_DATABASE_URL",
    "DATABASE_URL",
    "SEED_USER_PASSWORD",
    "DB_CONNECT_TIMEOUT_S",
)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_ADMIN_URL", ADMIN)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", OWNER)
    monkeypatch.setenv("DATABASE_URL", APP)
    return monkeypatch


def test_valid_admin_settings_hide_secrets(env: pytest.MonkeyPatch) -> None:
    env.setenv("SEED_USER_PASSWORD", "long-enough-password")
    settings = load_admin_settings(env_file=None)
    assert settings.seed_user_password is not None
    assert SECRET not in repr(settings)
    assert "long-enough-password" not in repr(settings)


def test_seed_password_is_optional(env: pytest.MonkeyPatch) -> None:
    assert load_admin_settings(env_file=None).seed_user_password is None


@pytest.mark.parametrize("name", ["DATABASE_ADMIN_URL", "MIGRATION_DATABASE_URL", "DATABASE_URL"])
def test_each_url_is_required(env: pytest.MonkeyPatch, name: str) -> None:
    env.delenv(name)
    with pytest.raises(ConfigError, match=name):
        load_admin_settings(env_file=None)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MIGRATION_DATABASE_URL", APP),  # wrong role
        ("DATABASE_URL", OWNER),  # the app must never run as the schema owner
        ("DATABASE_URL", f"postgresql://brain_app:{SECRET}@db:5432/brain"),  # wrong driver
        ("SEED_USER_PASSWORD", "short"),
    ],
)
def test_invalid_values_are_rejected_without_echoing_them(
    env: pytest.MonkeyPatch, name: str, value: str
) -> None:
    env.setenv(name, value)
    with pytest.raises(ConfigError, match=name) as info:
        load_admin_settings(env_file=None)
    assert SECRET not in str(info.value)
    assert value not in str(info.value)


def test_owner_and_app_must_use_the_same_database(env: pytest.MonkeyPatch) -> None:
    env.setenv("DATABASE_URL", f"postgresql+psycopg://brain_app:{SECRET}@db:5432/other")
    with pytest.raises(ConfigError) as info:
        load_admin_settings(env_file=None)
    assert SECRET not in str(info.value)
