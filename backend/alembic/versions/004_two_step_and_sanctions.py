"""Two-step sign-in; sanctions lists and the matches people decide on

Revision ID: 004
Revises: 003
"""
import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as t:
        t.add_column(sa.Column("two_step_on", sa.Boolean(), nullable=False, server_default=sa.false()))
        t.add_column(sa.Column("two_step_secret", sa.String(300), nullable=True))
        t.add_column(sa.Column("two_step_last", sa.Integer(), nullable=False, server_default="0"))
        t.add_column(sa.Column("backup_codes", sa.Text(), nullable=True))
    for table in ("customers", "transactions"):
        with op.batch_alter_table(table) as t:
            t.add_column(sa.Column("sanctions_version", sa.String(64), nullable=True))
    op.create_table(
        "sanctions_lists",
        sa.Column("source", sa.String(10), primary_key=True),
        sa.Column("published", sa.String(40), nullable=True),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.Column("names", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
    )
    op.create_table(
        "sanctioned_names",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(10), nullable=False, index=True),
        sa.Column("ref", sa.String(100), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("details", sa.String(500), nullable=True),
    )
    op.create_table(
        "sanctions_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False, index=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("is_customer", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("ref", sa.String(100), nullable=False),
        sa.Column("listed_name", sa.String(500), nullable=False),
        sa.Column("details", sa.String(500), nullable=True),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("decision", sa.String(10), nullable=False, server_default="pending", index=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("cases.id"), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("sanctions_matches")
    op.drop_table("sanctioned_names")
    op.drop_table("sanctions_lists")
    for table in ("transactions", "customers"):
        with op.batch_alter_table(table) as t:
            t.drop_column("sanctions_version")
    with op.batch_alter_table("users") as t:
        for c in ("backup_codes", "two_step_last", "two_step_secret", "two_step_on"):
            t.drop_column(c)
