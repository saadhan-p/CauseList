"""Add fetch_jobs table for multi-worker progress tracking.

Revision ID: 0002_fetch_jobs
Revises: 0001_production_orm_schema
Create Date: 2026-12-04 19:50:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_fetch_jobs"
down_revision: Union[str, Sequence[str], None] = "0001_production_orm_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "fetch_jobs" not in set(inspector.get_table_names()):
        op.create_table(
            "fetch_jobs",
            sa.Column("job_id", sa.String(length=32), nullable=False),
            sa.Column("hearing_date", sa.String(length=16), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="running"),
            sa.Column("percent", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("stage", sa.String(length=128), nullable=False, server_default="Initializing..."),
            sa.Column("detail", sa.Text(), nullable=False, server_default=""),
            sa.Column("completed_items", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_items", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("records_found", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("job_id"),
        )
        op.create_index("ix_fetch_jobs_hearing_date", "fetch_jobs", ["hearing_date"])


def downgrade() -> None:
    op.drop_index("ix_fetch_jobs_hearing_date", table_name="fetch_jobs")
    op.drop_table("fetch_jobs")
