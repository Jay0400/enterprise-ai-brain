"""Application factory, separate from `app.main` so tests can build apps with test settings."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import audit, auth, documents, health
from app.core.config import Settings, load_settings
from app.core.db import create_db_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.llm.ollama import OllamaClient

logger = get_logger("app")


def create_app(settings: Settings | None = None, ollama: OllamaClient | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings)
    ollama_client = ollama or OllamaClient.from_settings(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("startup", app_env=settings.app_env)
        yield
        ollama_client.close()
        engine.dispose()
        logger.info("shutdown")

    app = FastAPI(
        title="Enterprise AI Brain",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.ollama = ollama_client
    register_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(documents.router)
    app.include_router(audit.router)
    return app
