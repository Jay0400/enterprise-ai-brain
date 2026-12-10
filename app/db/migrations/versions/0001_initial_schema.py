"""Initial schema: tenants, users, groups, ACL sets, documents, chunks, sessions, audit log.

Same-tenant integrity is enforced by the database with composite foreign keys, not only by
service code. A chunk's (tenant_id, acl_set_id) is a foreign key to its document's, with
ON UPDATE CASCADE, so changing a document's access moves every chunk in the same statement.
The BM25 index on chunks is added in T06, where the query that uses it is verified.

Revision ID: 0001
Revises:
Create Date: 2026-12-10
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

APP_ROLE = "brain_app"
SLUG_CHECK = "CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$')"

UPGRADE = [
    # A canonical ACL group list is sorted, has no duplicates and no NULLs, so that the
    # UNIQUE constraint on acl_sets really means "one row per combination of groups".
    """
    CREATE FUNCTION app.is_sorted_unique_ids(ids bigint[]) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT
    AS 'SELECT ids = ARRAY(SELECT DISTINCT u FROM unnest(ids) AS u WHERE u IS NOT NULL ORDER BY u)'
    """,
    f"""
    CREATE TABLE app.tenants (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        slug text NOT NULL UNIQUE {SLUG_CHECK},
        name text NOT NULL CHECK (length(name) > 0),
        created_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE app.users (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tenant_id bigint NOT NULL REFERENCES app.tenants (id),
        email text NOT NULL UNIQUE CHECK (email = lower(email) AND position('@' IN email) > 1),
        name text NOT NULL CHECK (length(name) > 0),
        password_hash text NOT NULL,
        role text NOT NULL CHECK (role IN ('employee', 'admin', 'auditor')),
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (id, tenant_id)
    )
    """,
    f"""
    CREATE TABLE app.groups (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tenant_id bigint NOT NULL REFERENCES app.tenants (id),
        slug text NOT NULL {SLUG_CHECK},
        name text NOT NULL CHECK (length(name) > 0),
        kind text NOT NULL CHECK (kind IN ('department', 'project')),
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (tenant_id, slug),
        UNIQUE (tenant_id, name),
        UNIQUE (id, tenant_id)
    )
    """,
    """
    CREATE TABLE app.user_groups (
        tenant_id bigint NOT NULL,
        user_id bigint NOT NULL,
        group_id bigint NOT NULL,
        PRIMARY KEY (user_id, group_id),
        FOREIGN KEY (user_id, tenant_id) REFERENCES app.users (id, tenant_id),
        FOREIGN KEY (group_id, tenant_id) REFERENCES app.groups (id, tenant_id)
    )
    """,
    "CREATE INDEX user_groups_group_id_idx ON app.user_groups (group_id)",
    """
    CREATE TABLE app.acl_sets (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tenant_id bigint NOT NULL REFERENCES app.tenants (id),
        visibility text NOT NULL CHECK (visibility IN ('tenant', 'groups')),
        group_ids bigint[] NOT NULL DEFAULT '{}',
        created_at timestamptz NOT NULL DEFAULT now(),
        CHECK (
            (visibility = 'tenant' AND cardinality(group_ids) = 0)
            OR (visibility = 'groups' AND cardinality(group_ids) > 0)
        ),
        CHECK (app.is_sorted_unique_ids(group_ids)),
        UNIQUE (tenant_id, visibility, group_ids),
        UNIQUE (id, tenant_id)
    )
    """,
    "CREATE INDEX acl_sets_group_ids_gin ON app.acl_sets USING gin (group_ids)",
    """
    CREATE TABLE app.documents (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id bigint NOT NULL REFERENCES app.tenants (id),
        acl_set_id bigint NOT NULL,
        external_id text,
        title text NOT NULL CHECK (length(title) > 0),
        filename text NOT NULL CHECK (length(filename) > 0),
        mime_type text NOT NULL
            CHECK (mime_type IN ('text/markdown', 'text/plain', 'application/pdf')),
        sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
        size_bytes integer NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 5242880),
        uploaded_by bigint,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (acl_set_id, tenant_id) REFERENCES app.acl_sets (id, tenant_id),
        FOREIGN KEY (uploaded_by, tenant_id) REFERENCES app.users (id, tenant_id),
        UNIQUE (tenant_id, sha256),
        UNIQUE (tenant_id, external_id),
        UNIQUE (id, tenant_id, acl_set_id)
    )
    """,
    """
    CREATE TABLE app.chunks (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        document_id uuid NOT NULL,
        tenant_id bigint NOT NULL,
        acl_set_id bigint NOT NULL,
        ordinal integer NOT NULL CHECK (ordinal >= 0),
        content text NOT NULL CHECK (length(content) > 0),
        heading_path text NOT NULL DEFAULT '',
        page integer CHECK (page IS NULL OR page >= 1),
        embedding vector(768) NOT NULL,
        FOREIGN KEY (document_id, tenant_id, acl_set_id)
            REFERENCES app.documents (id, tenant_id, acl_set_id)
            ON UPDATE CASCADE ON DELETE CASCADE,
        UNIQUE (document_id, ordinal)
    )
    """,
    "CREATE INDEX chunks_tenant_acl_idx ON app.chunks (tenant_id, acl_set_id)",
    """
    CREATE TABLE app.sessions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        token_hash bytea NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
        user_id bigint NOT NULL REFERENCES app.users (id),
        csrf_token text NOT NULL CHECK (length(csrf_token) >= 32),
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        revoked_at timestamptz,
        CHECK (expires_at > created_at)
    )
    """,
    "CREATE INDEX sessions_user_id_idx ON app.sessions (user_id)",
    """
    CREATE TABLE app.audit_log (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tenant_id bigint NOT NULL REFERENCES app.tenants (id),
        user_id bigint,
        event_type text NOT NULL CHECK (event_type IN (
            'query',
            'admin.document_upload',
            'admin.document_access_change',
            'admin.document_delete',
            'admin.user_change'
        )),
        occurred_at timestamptz NOT NULL DEFAULT now(),
        request_id text,
        question text,
        status text,
        answer text,
        retrieved_chunk_ids bigint[] NOT NULL DEFAULT '{}',
        cited_chunk_ids bigint[] NOT NULL DEFAULT '{}',
        timings_ms jsonb NOT NULL DEFAULT '{}',
        prompt_tokens integer CHECK (prompt_tokens IS NULL OR prompt_tokens >= 0),
        completion_tokens integer CHECK (completion_tokens IS NULL OR completion_tokens >= 0),
        model text,
        details jsonb NOT NULL DEFAULT '{}',
        FOREIGN KEY (user_id, tenant_id) REFERENCES app.users (id, tenant_id)
    )
    """,
    "CREATE INDEX audit_log_tenant_time_idx ON app.audit_log (tenant_id, occurred_at DESC)",
    """
    CREATE INDEX audit_log_tenant_user_time_idx
        ON app.audit_log (tenant_id, user_id, occurred_at DESC)
    """,
    # Append-only: the trigger blocks changes even for the table owner. Only a superuser
    # (or the owner deliberately disabling the trigger) can bypass it; both are outside the app.
    """
    CREATE FUNCTION app.audit_log_is_append_only() RETURNS trigger
    LANGUAGE plpgsql
    AS 'BEGIN
        RAISE EXCEPTION USING
            MESSAGE = ''audit_log is append-only: '' || TG_OP || '' is not allowed'',
            ERRCODE = ''insufficient_privilege'';
    END'
    """,
    """
    CREATE TRIGGER audit_log_no_update_or_delete
        BEFORE UPDATE OR DELETE ON app.audit_log
        FOR EACH ROW EXECUTE FUNCTION app.audit_log_is_append_only()
    """,
    """
    CREATE TRIGGER audit_log_no_truncate
        BEFORE TRUNCATE ON app.audit_log
        FOR EACH STATEMENT EXECUTE FUNCTION app.audit_log_is_append_only()
    """,
    # Least privilege for the application role. Nothing here allows DDL, and the app role
    # cannot change or delete audit rows. Tenants and groups are created by the seed.
    f"GRANT SELECT ON app.tenants TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, UPDATE ON app.users TO {APP_ROLE}",
    f"GRANT SELECT, INSERT ON app.groups TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, DELETE ON app.user_groups TO {APP_ROLE}",
    f"GRANT SELECT, INSERT ON app.acl_sets TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON app.documents TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, DELETE ON app.chunks TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON app.sessions TO {APP_ROLE}",
    f"GRANT SELECT, INSERT ON app.audit_log TO {APP_ROLE}",
    f"GRANT SELECT ON app.alembic_version TO {APP_ROLE}",
]

DOWNGRADE = [
    "DROP TABLE app.audit_log",
    "DROP FUNCTION app.audit_log_is_append_only()",
    "DROP TABLE app.sessions",
    "DROP TABLE app.chunks",
    "DROP TABLE app.documents",
    "DROP TABLE app.acl_sets",
    "DROP TABLE app.user_groups",
    "DROP TABLE app.groups",
    "DROP TABLE app.users",
    "DROP TABLE app.tenants",
    "DROP FUNCTION app.is_sorted_unique_ids(bigint[])",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
