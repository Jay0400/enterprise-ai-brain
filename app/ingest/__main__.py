"""Bulk-ingest the frozen corpus: chunk and embed every catalogued document.

Usage:
    uv run python -m app.ingest corpus

Run `uv run python -m app.db.manage setup` (or `catalog`) first. Connects as the application
role (DATABASE_URL) and embeds with the configured EMBEDDING_PROVIDER. Idempotent: documents
already ingested with the same file, chunker and embedding model are skipped, so an
interrupted run (for example after a provider rate limit) can simply be started again.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.config import ConfigError, load_settings
from app.core.db import create_db_engine
from app.core.logging import configure_logging, get_logger
from app.eval.corpus import CORPUS_DIR, load_manifest
from app.ingest.pipeline import IngestError, ingest_corpus
from app.llm.provider import LLMUnavailableError, embedding_model_id
from app.llm.registry import build_embeddings

logger = get_logger("app.ingest")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest documents")
    parser.add_argument("command", choices=["corpus"])
    parser.add_argument("--corpus-dir", type=Path, default=CORPUS_DIR)
    args = parser.parse_args(argv)

    configure_logging("INFO")
    try:
        settings = load_settings()
    except ConfigError as exc:
        logger.error("config_error", detail=str(exc))
        return 1
    engine = create_db_engine(settings)
    embedder, ollama = build_embeddings(settings)
    try:
        manifest = load_manifest(args.corpus_dir)
        logger.info(
            "ingest_started",
            corpus_version=manifest.version,
            documents=len(manifest.documents),
            embedding_model=embedding_model_id(embedder),
        )
        result = ingest_corpus(engine, embedder, manifest, args.corpus_dir)
    except (IngestError, LLMUnavailableError) as exc:
        reason = exc.reason if isinstance(exc, LLMUnavailableError) else str(exc)
        logger.error("ingest_failed", detail=reason)
        return 1
    finally:
        embedder.close()
        if ollama is not None:
            ollama.close()
        engine.dispose()
    logger.info(
        "ingest_done",
        ingested=result.ingested,
        skipped=result.skipped,
        chunks_written=result.chunks_written,
        seconds=result.seconds,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
