"""Ingestion and search: chunk spans, embedding model, ingest tracking, BM25 index.

- chunks.char_start / char_end: where the chunk's text sits in its source (the decoded file for
  Markdown and text, the page's extracted text for PDFs), so the UI can highlight the passage.
  `content` is exactly that slice of the source.
- chunks.embedding_model: which model produced the vector. Vector search only compares vectors
  from the configured model, so switching EMBEDDING_PROVIDER can never mix vector spaces.
- documents.ingest_key / ingested_at: what the current chunks were built from
  (file hash, chunker version, embedding model). The bulk ingest skips documents whose key
  matches, which makes it idempotent and resumable.
- audit_log.event_type gains 'ingest.document' (bulk ingest; no user).
- The ParadeDB BM25 index over content and heading path, with tenant_id and acl_set_id indexed
  so the access filter is pushed into the index scan (int8 = ANY(int8[]) is a documented
  pushdown in pg_search 0.27.1). English stemming; the query text goes through the same
  tokenizer (`|||`), never through the query parser.

The chunks table is empty before this revision (T05 is the first writer), so the new NOT NULL
columns need no default.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_EVENTS_0002 = (
    "'query', 'admin.document_upload', 'admin.document_access_change', "
    "'admin.document_delete', 'admin.user_change', "
    "'auth.login_success', 'auth.login_failed', 'auth.logout'"
)
_TOKENIZER = "pdb.simple('stemmer=english')"

UPGRADE = [
    """
    ALTER TABLE app.documents
        ADD COLUMN ingest_key text CHECK (ingest_key IS NULL OR length(ingest_key) > 0),
        ADD COLUMN ingested_at timestamptz,
        ADD CONSTRAINT documents_ingested_together
            CHECK ((ingest_key IS NULL) = (ingested_at IS NULL))
    """,
    """
    ALTER TABLE app.chunks
        ADD COLUMN char_start integer NOT NULL,
        ADD COLUMN char_end integer NOT NULL,
        ADD COLUMN embedding_model text NOT NULL,
        ADD CONSTRAINT chunks_span_valid CHECK (char_start >= 0 AND char_end > char_start),
        ADD CONSTRAINT chunks_embedding_model_nonempty CHECK (length(embedding_model) > 0)
    """,
    "ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check",
    "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
    f"CHECK (event_type IN ({_EVENTS_0002}, 'ingest.document'))",
    f"""
    CREATE INDEX chunks_search_idx ON app.chunks
    USING paradedb (
        id,
        (content::{_TOKENIZER}),
        (heading_path::{_TOKENIZER}),
        tenant_id,
        acl_set_id
    )
    """,
]

DOWNGRADE = [
    "DROP INDEX app.chunks_search_idx",
    # Audit rows can never be deleted: NOT VALID keeps existing ingest rows, blocks new ones.
    "ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check",
    "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
    f"CHECK (event_type IN ({_EVENTS_0002})) NOT VALID",
    # Chunks built with spans cannot be kept without them; they are rebuilt by re-ingesting.
    "DELETE FROM app.chunks",
    """
    ALTER TABLE app.chunks
        DROP CONSTRAINT chunks_embedding_model_nonempty,
        DROP CONSTRAINT chunks_span_valid,
        DROP COLUMN embedding_model,
        DROP COLUMN char_end,
        DROP COLUMN char_start
    """,
    """
    ALTER TABLE app.documents
        DROP CONSTRAINT documents_ingested_together,
        DROP COLUMN ingested_at,
        DROP COLUMN ingest_key
    """,
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
