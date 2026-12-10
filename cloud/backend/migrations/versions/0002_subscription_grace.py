"""add subscriptions.grace_until

Revision ID: 0002_subscription_grace
Revises: 0001_initial
Create Date: 2026-12-10

Persists the disclosed grace deadline opened by a failed payment (spec part 10).
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_subscription_grace"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("grace_until", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("subscriptions", "grace_until")
