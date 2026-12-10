"""add users.role + TOTP MFA columns

Revision ID: 0005_user_role_mfa
Revises: 0004_subscription_payment_method
Create Date: 2026-12-10

RBAC role and TOTP second factor for the admin dashboard (spec part 14).
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_user_role_mfa"
down_revision = "0004_subscription_payment_method"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("role", sa.String(16), nullable=False, server_default="user"),
    )
    op.add_column("users", sa.Column("mfa_secret", sa.String(64), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "mfa_enabled")
    op.drop_column("users", "mfa_secret")
    op.drop_column("users", "role")
