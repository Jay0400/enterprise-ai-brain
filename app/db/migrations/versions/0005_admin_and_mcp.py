"""Admin management (T10) and scoped MCP tokens.

- audit_log.event_type gains 'admin.group_change' (an admin created a group). User changes,
  document access changes and deletions already had event types since 0001.
- sessions.scope: 'web' (the browser cookie; every existing session) or 'mcp' (a token for the
  MCP server). The web API accepts only 'web' sessions and the MCP server only 'mcp' ones, so an
  MCP token cannot be replayed as a cookie, and it can only call the read-only search tool.

Downgrade restores the old event list as NOT VALID (audit rows can never be deleted, so rows
with the new type stay and new ones are blocked), and drops MCP sessions with the column.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_EVENTS_0004 = (
    "'query', 'admin.document_upload', 'admin.document_access_change', "
    "'admin.document_delete', 'admin.user_change', "
    "'auth.login_success', 'auth.login_failed', 'auth.logout', 'ingest.document'"
)


def upgrade() -> None:
    op.execute("ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check")
    op.execute(
        "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
        f"CHECK (event_type IN ({_EVENTS_0004}, 'admin.group_change'))"
    )
    op.execute(
        "ALTER TABLE app.sessions ADD COLUMN scope text NOT NULL DEFAULT 'web' "
        "CONSTRAINT sessions_scope_check CHECK (scope IN ('web', 'mcp'))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM app.sessions WHERE scope <> 'web'")
    op.execute("ALTER TABLE app.sessions DROP COLUMN scope")
    op.execute("ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check")
    op.execute(
        "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
        f"CHECK (event_type IN ({_EVENTS_0004})) NOT VALID"
    )
