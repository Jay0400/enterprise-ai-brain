"""Allow authentication events in the audit log.

Adds auth.login_success, auth.login_failed and auth.logout to audit_log.event_type.
Downgrade restores the old list as NOT VALID: audit rows can never be deleted, so rows with the
new event types may already exist; NOT VALID keeps them while blocking new ones.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_BASE_EVENTS = (
    "'query', 'admin.document_upload', 'admin.document_access_change', "
    "'admin.document_delete', 'admin.user_change'"
)
_AUTH_EVENTS = "'auth.login_success', 'auth.login_failed', 'auth.logout'"


def upgrade() -> None:
    op.execute("ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check")
    op.execute(
        "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
        f"CHECK (event_type IN ({_BASE_EVENTS}, {_AUTH_EVENTS}))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_event_type_check")
    op.execute(
        "ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_event_type_check "
        f"CHECK (event_type IN ({_BASE_EVENTS})) NOT VALID"
    )
