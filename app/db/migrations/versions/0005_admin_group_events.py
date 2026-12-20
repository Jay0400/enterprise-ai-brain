"""Admin management (T10): audit group changes.

- audit_log.event_type gains 'admin.group_change' (an admin created a group). User changes,
  document access changes and deletions already had event types since 0001.
- documents.updated_at is set by the application on access changes; no schema change.

Downgrade restores the old list as NOT VALID: audit rows can never be deleted, so rows with the
new type stay, and new ones are blocked.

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


def downgrade() -> None:
    op.execute("ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check")
    op.execute(
        "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
        f"CHECK (event_type IN ({_EVENTS_0004})) NOT VALID"
    )
