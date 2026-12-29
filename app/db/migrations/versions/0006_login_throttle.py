"""Login throttling (stretch S3).

login_throttle counts failed sign-ins per email inside a time window. After too many failures
the email is locked until `locked_until`: the API answers 429 without checking the password or
writing an audit row, so a scripted attack can no longer grow the audit chain without bound.

The email is stored only as its SHA-256 hash, so typed-in emails of people without an account
are not kept in clear text. Unknown and known emails are throttled the same way, so the 429
reveals nothing about which accounts exist.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-29
"""

from alembic import op

APP_ROLE = "brain_app"  # fixed here, like 0001: a migration must not change with app code

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE app.login_throttle (
            email_hash bytea PRIMARY KEY CHECK (octet_length(email_hash) = 32),
            failures integer NOT NULL CHECK (failures >= 1),
            window_started_at timestamptz NOT NULL,
            locked_until timestamptz
        )
        """
    )
    op.execute("CREATE INDEX login_throttle_window_idx ON app.login_throttle (window_started_at)")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON app.login_throttle TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP TABLE app.login_throttle")
