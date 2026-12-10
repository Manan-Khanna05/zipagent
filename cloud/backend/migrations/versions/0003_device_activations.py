"""add device_activations history

Revision ID: 0003_device_activations
Revises: 0002_subscription_grace
Create Date: 2026-12-10

Append-only activation history for the self-service device view and abuse
detection (spec part 6).
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_device_activations"
down_revision = "0002_subscription_grace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_activations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("license_id", sa.String(32), sa.ForeignKey("licenses.id"), nullable=False),
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), nullable=True),
        sa.Column("install_id", sa.String(64), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_device_activations_license", "device_activations", ["license_id", "created_at"])


def downgrade() -> None:
    op.drop_table("device_activations")
