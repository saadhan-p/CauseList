"""Add page_views table for first-party traffic analytics.

Revision ID: 0003_page_views
Revises: 0002_fetch_jobs
Create Date: 2026-12-10 11:55:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_page_views"
down_revision: Union[str, Sequence[str], None] = "0002_fetch_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "page_views" not in set(inspector.get_table_names()):
        op.create_table(
            "page_views",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("path", sa.String(length=128), nullable=False),
            sa.Column("visitor_hash", sa.String(length=32), nullable=False),
            sa.Column("referrer_host", sa.String(length=128), nullable=False, server_default="direct"),
            sa.Column("device_type", sa.String(length=24), nullable=False, server_default="desktop"),
            sa.Column("date_ist", sa.String(length=16), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_page_views_path", "page_views", ["path"])
        op.create_index("ix_page_views_date_ist", "page_views", ["date_ist"])
        op.create_index("ix_page_views_created_at", "page_views", ["created_at"])
        op.create_index("idx_page_views_date_path", "page_views", ["date_ist", "path"])
        op.create_index("idx_page_views_date_visitor", "page_views", ["date_ist", "visitor_hash"])


def downgrade() -> None:
    op.drop_index("idx_page_views_date_visitor", table_name="page_views")
    op.drop_index("idx_page_views_date_path", table_name="page_views")
    op.drop_index("ix_page_views_created_at", table_name="page_views")
    op.drop_index("ix_page_views_date_ist", table_name="page_views")
    op.drop_index("ix_page_views_path", table_name="page_views")
    op.drop_table("page_views")
