"""Expected monthly volume on customers; audit log index for sign-in limits

Revision ID: 003
Revises: 002
"""
import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("customers") as t:
        t.add_column(sa.Column("expected_monthly_volume", sa.Float(), nullable=True))
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_timestamp", "audit_logs")
    with op.batch_alter_table("customers") as t:
        t.drop_column("expected_monthly_volume")
