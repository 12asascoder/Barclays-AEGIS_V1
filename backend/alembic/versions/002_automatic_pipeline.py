"""Automatic pipeline: decisions, reminders, screenings

Revision ID: 002
Revises: 001
"""
import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("transactions") as t:
        t.add_column(sa.Column("direction", sa.String(3), nullable=True))
        t.add_column(sa.Column("counterparty", sa.String(200), nullable=True))
        t.add_column(sa.Column("country", sa.String(100), nullable=True))
        t.add_column(sa.Column("screened_at", sa.DateTime(), nullable=True))
        t.create_index("ix_transactions_screened_at", ["screened_at"])
    # People already handled what is here; only new transactions go through the pipeline
    op.execute("UPDATE transactions SET screened_at = CURRENT_TIMESTAMP")

    with op.batch_alter_table("sar_reports") as t:
        t.add_column(sa.Column("decision", sa.String(20), nullable=False, server_default="pending"))
        t.add_column(sa.Column("decided_by", sa.Integer(), nullable=True))
        t.add_column(sa.Column("decided_at", sa.DateTime(), nullable=True))
        t.add_column(sa.Column("decision_note", sa.Text(), nullable=True))
        t.add_column(sa.Column("reminders_sent", sa.Integer(), nullable=False, server_default="0"))
        t.add_column(sa.Column("last_reminded_at", sa.DateTime(), nullable=True))
        t.create_foreign_key("fk_sar_reports_decided_by", "users", ["decided_by"], ["id"])
        t.create_index("ix_sar_reports_decision", ["decision"])
    op.execute(sa.text("UPDATE sar_reports SET decision = 'approved', decided_at = updated_at WHERE approved = :yes").bindparams(sa.bindparam("yes", True, sa.Boolean())))

    op.create_table(
        "screenings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("cases.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("transactions", sa.Integer(), nullable=False),
        sa.Column("model_score", sa.Float(), nullable=True),
        sa.Column("model_version", sa.String(20), nullable=True),
        sa.Column("findings", sa.Text(), nullable=False),
        sa.Column("spot_check", sa.Boolean(), nullable=False),
        sa.Column("checked_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("checked_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_screenings_id", "screenings", ["id"])
    op.create_index("ix_screenings_customer_id", "screenings", ["customer_id"])
    op.create_table(
        "pipeline_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("last_run_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("pipeline_state")
    op.drop_table("screenings")
    with op.batch_alter_table("sar_reports") as t:
        t.drop_index("ix_sar_reports_decision")
        t.drop_constraint("fk_sar_reports_decided_by", type_="foreignkey")
        for c in ("last_reminded_at", "reminders_sent", "decision_note", "decided_at", "decided_by", "decision"):
            t.drop_column(c)
    with op.batch_alter_table("transactions") as t:
        t.drop_index("ix_transactions_screened_at")
        for c in ("screened_at", "country", "counterparty", "direction"):
            t.drop_column(c)
