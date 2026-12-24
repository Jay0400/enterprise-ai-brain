"""Database engine with explicit connect and statement timeouts."""

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("app.db")


def create_db_engine(settings: Settings) -> Engine:
    # Creating the engine does not connect; the first query does.
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        # Error messages must not carry bound values (questions, answers, emails) into logs.
        hide_parameters=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        connect_args={
            "connect_timeout": settings.db_connect_timeout_s,
            "options": f"-c statement_timeout={settings.db_statement_timeout_ms}",
        },
    )


def database_is_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        # Log the error class only: driver messages can include host and user names.
        logger.warning("db_unavailable", error_type=type(exc).__name__)
        return False
    return True
