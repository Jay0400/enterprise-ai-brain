"""Hash-chain the audit log, per tenant (tamper evidence).

Adds chain_seq, prev_hash and row_hash to audit_log. A BEFORE INSERT trigger computes them, so
no caller can skip or forge them:

    row_hash = sha256(prev_hash || utf8(audit_log_payload(row)))

- chain_seq counts 1, 2, 3... within each tenant; prev_hash is the previous row's row_hash in
  the same tenant (NULL for the first row).
- audit_log_payload() serialises every column as length-prefixed text ("<len>:<value>", "-" for
  NULL), so no two different rows can produce the same input.
- A per-tenant advisory lock, held until the inserting transaction commits, serialises
  inserts, and UNIQUE (tenant_id, chain_seq) guarantees the chain cannot fork.
- Existing rows are chained in id order during the upgrade.

What it does and does not prove: any edit, deletion or reordering of rows that does not also
rewrite every later hash is detected by app.audit.chain.verify_chain. Someone with owner or
superuser access could rewrite the whole chain; anchoring the head hash outside the database is
the next step (not in the MVP). Adding a column to audit_log means extending the payload
function in a new migration (payload version "audit-v1").

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_PAYLOAD_FIELDS = (
    "r.id::text",
    "r.tenant_id::text",
    "r.chain_seq::text",
    "r.user_id::text",
    "r.event_type",
    """to_char(r.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"')""",
    "r.request_id",
    "r.question",
    "r.status",
    "r.answer",
    "r.retrieved_chunk_ids::text",
    "r.cited_chunk_ids::text",
    "r.timings_ms::text",
    "r.prompt_tokens::text",
    "r.completion_tokens::text",
    "r.model",
    "r.details::text",
)

_ROW_HASH = (
    "sha256(coalesce({prev}, ''::bytea) || convert_to(app.audit_log_payload({row}), 'UTF8'))"
)

UPGRADE = [
    """
    ALTER TABLE app.audit_log
        ADD COLUMN chain_seq bigint,
        ADD COLUMN prev_hash bytea,
        ADD COLUMN row_hash bytea
    """,
    """
    CREATE FUNCTION app.audit_ns(value text) RETURNS text
    LANGUAGE sql IMMUTABLE
    AS $$ SELECT CASE WHEN value IS NULL THEN '-' ELSE length(value)::text || ':' || value END $$
    """,
    f"""
    CREATE FUNCTION app.audit_log_payload(r app.audit_log) RETURNS text
    LANGUAGE sql STABLE
    AS $$ SELECT 'audit-v1|' || {" || ".join(f"app.audit_ns({f})" for f in _PAYLOAD_FIELDS)} $$
    """,
    # Chain the rows that already exist, per tenant in id order. The append-only trigger is
    # switched off only inside this migration's transaction.
    "ALTER TABLE app.audit_log DISABLE TRIGGER audit_log_no_update_or_delete",
    f"""
    DO $$
    DECLARE
        r record;
        current_tenant bigint;
        seq bigint;
        last_hash bytea;
    BEGIN
        FOR r IN SELECT id, tenant_id FROM app.audit_log ORDER BY tenant_id, id LOOP
            IF current_tenant IS DISTINCT FROM r.tenant_id THEN
                current_tenant := r.tenant_id;
                seq := 0;
                last_hash := NULL;
            END IF;
            seq := seq + 1;
            UPDATE app.audit_log SET chain_seq = seq, prev_hash = last_hash WHERE id = r.id;
            UPDATE app.audit_log a SET row_hash = {_ROW_HASH.format(prev="a.prev_hash", row="a")}
                WHERE a.id = r.id
                RETURNING a.row_hash INTO last_hash;
        END LOOP;
    END
    $$
    """,
    "ALTER TABLE app.audit_log ENABLE TRIGGER audit_log_no_update_or_delete",
    """
    ALTER TABLE app.audit_log
        ALTER COLUMN chain_seq SET NOT NULL,
        ALTER COLUMN row_hash SET NOT NULL,
        ADD CONSTRAINT audit_log_chain_seq_positive CHECK (chain_seq >= 1),
        ADD CONSTRAINT audit_log_row_hash_size CHECK (octet_length(row_hash) = 32),
        ADD CONSTRAINT audit_log_prev_hash_matches_position CHECK (
            (chain_seq = 1 AND prev_hash IS NULL)
            OR (chain_seq > 1 AND octet_length(prev_hash) = 32)
        ),
        ADD CONSTRAINT audit_log_tenant_chain_seq_key UNIQUE (tenant_id, chain_seq)
    """,
    f"""
    CREATE FUNCTION app.audit_log_chain() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    DECLARE
        last_seq bigint;
        last_hash bytea;
    BEGIN
        -- One writer per tenant chain at a time, until the inserting transaction ends.
        PERFORM pg_advisory_xact_lock(hashtextextended('app.audit_log chain', NEW.tenant_id));
        SELECT chain_seq, row_hash INTO last_seq, last_hash
            FROM app.audit_log
            WHERE tenant_id = NEW.tenant_id
            ORDER BY chain_seq DESC
            LIMIT 1;
        -- Whatever the caller sent for these columns is replaced.
        NEW.chain_seq := coalesce(last_seq, 0) + 1;
        NEW.prev_hash := last_hash;
        NEW.row_hash := {_ROW_HASH.format(prev="last_hash", row="NEW")};
        RETURN NEW;
    END
    $$
    """,
    """
    CREATE TRIGGER audit_log_chain
        BEFORE INSERT ON app.audit_log
        FOR EACH ROW EXECUTE FUNCTION app.audit_log_chain()
    """,
]

DOWNGRADE = [
    "DROP TRIGGER audit_log_chain ON app.audit_log",
    "DROP FUNCTION app.audit_log_chain()",
    """
    ALTER TABLE app.audit_log
        DROP CONSTRAINT audit_log_tenant_chain_seq_key,
        DROP CONSTRAINT audit_log_prev_hash_matches_position,
        DROP CONSTRAINT audit_log_row_hash_size,
        DROP CONSTRAINT audit_log_chain_seq_positive
    """,
    "DROP FUNCTION app.audit_log_payload(app.audit_log)",
    "DROP FUNCTION app.audit_ns(text)",
    "ALTER TABLE app.audit_log DROP COLUMN row_hash, DROP COLUMN prev_hash, DROP COLUMN chain_seq",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
