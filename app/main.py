"""ASGI entry point (`uvicorn app.main:app`). Fails fast on missing or invalid configuration."""

from fastapi import FastAPI

from app.core.config import ConfigError
from app.core.logging import configure_logging, get_logger
from app.factory import create_app


def _create_app_or_exit() -> FastAPI:
    try:
        return create_app()
    except ConfigError as exc:
        configure_logging()
        get_logger("app").error("config_error", detail=str(exc))
        raise SystemExit(1) from None


app = _create_app_or_exit()
