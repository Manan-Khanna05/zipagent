"""add webhook_events.next_attempt_at

Revision ID: 0006_webhook_next_attempt
Revises: 0005_user_role_mfa
Create Date: 2026-12-10

Backoff scheduling for the webhook retry worker (spec part 16): the worker only
retries an event once ``next_attempt_at`` has passed.
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_webhook_next_attempt"
down_revision = "0005_user_role_mfa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "webhook_events",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("webhook_events", "next_attempt_at")
