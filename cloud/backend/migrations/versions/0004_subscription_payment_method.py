"""add subscriptions.payment_method

Revision ID: 0004_subscription_payment_method
Revises: 0003_device_activations
Create Date: 2026-12-10

Payment method learned from Paddle (e.g. "upi", "card"); drives UPI-specific
dunning and re-authorization (spec part 11).
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_subscription_payment_method"
down_revision = "0003_device_activations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("payment_method", sa.String(16), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("subscriptions", "payment_method")
