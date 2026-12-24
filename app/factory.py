"""Application factory, separate from `app.main` so tests can build apps with test settings."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import admin, audit, auth, documents, health, query
from app.core.config import Settings, load_settings
from app.core.db import create_db_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import BodyLimitMiddleware, RequestContextMiddleware
from app.ingest.parsing import MAX_BYTES as MAX_UPLOAD_BYTES
from app.llm.ollama import OllamaClient
from app.llm.provider import ChatProvider, EmbeddingProvider
from app.llm.registry import build_providers

MAX_JSON_BODY_BYTES = 64 * 1024

logger = get_logger("app")


def create_app(
    settings: Settings | None = None,
    ollama: OllamaClient | None = None,
    embeddings: EmbeddingProvider | None = None,
    chat: ChatProvider | None = None,
) -> FastAPI:
    """`ollama`, `embeddings` and `chat` let tests inject fakes; production builds them from
    settings."""
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings)
    # Fails fast at startup if the configured provider is missing its API key (Settings).
    providers = build_providers(settings, ollama)
    if embeddings is not None:
        providers.embeddings.close()
        providers.embeddings = embeddings
    if chat is not None:
        providers.chat.close()
        providers.chat = chat

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "startup",
            app_env=settings.app_env,
            llm_provider=providers.chat.name,
            llm_model=providers.chat.model,
            embedding_provider=providers.embeddings.name,
            embedding_model=providers.embeddings.model,
        )
        yield
        providers.close()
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
    app.state.providers = providers
    register_error_handlers(app)
    # JSON bodies are small (a question is at most 1000 characters); the upload route streams
    # with its own 5 MB check, so its limit is one byte higher and its own message wins.
    app.add_middleware(
        BodyLimitMiddleware,
        default_limit=MAX_JSON_BODY_BYTES,
        overrides={("POST", "/api/admin/documents"): MAX_UPLOAD_BYTES + 1},
    )
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(documents.router)
    app.include_router(admin.router)
    app.include_router(audit.router)
    app.include_router(query.router)
    return app
