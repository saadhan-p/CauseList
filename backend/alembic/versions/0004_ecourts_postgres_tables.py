"""Add eCourts scraper, sync board, auto-sync, and bulk Excel tables to PostgreSQL.

Revision ID: 0004_ecourts_postgres_tables
Revises: 0003_page_views
Create Date: 2026-12-10 12:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_ecourts_postgres_tables"
down_revision: Union[str, Sequence[str], None] = "0003_page_views"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())

    if "causelist_entries" not in existing:
        op.create_table(
            "causelist_entries",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("causelist_date", sa.String(length=16), nullable=False),
            sa.Column("complex_key", sa.String(length=64), nullable=False),
            sa.Column("est_code", sa.String(length=64), nullable=True),
            sa.Column("court_no", sa.String(length=64), nullable=True),
            sa.Column("court_hall", sa.String(length=128), nullable=True),
            sa.Column("judge_name", sa.String(length=255), nullable=True),
            sa.Column("list_type", sa.String(length=32), nullable=True),
            sa.Column("serial_number", sa.String(length=64), nullable=True),
            sa.Column("case_number", sa.String(length=128), nullable=True),
            sa.Column("case_type", sa.String(length=64), nullable=True),
            sa.Column("petitioner", sa.Text(), nullable=True),
            sa.Column("respondent", sa.Text(), nullable=True),
            sa.Column("advocate_petitioner", sa.Text(), nullable=True),
            sa.Column("advocate_respondent", sa.Text(), nullable=True),
            sa.Column("next_hearing_date", sa.String(length=32), nullable=True),
            sa.Column("purpose", sa.Text(), nullable=True),
            sa.Column("raw_json", sa.Text(), nullable=True),
            sa.Column("synced_at", sa.String(length=64), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_causelist_lookup",
            "causelist_entries",
            ["causelist_date", "complex_key", "court_hall", "case_number"],
        )
        op.create_index(
            "idx_causelist_board",
            "causelist_entries",
            ["causelist_date", "complex_key", "est_code", "court_no", "list_type"],
        )

    if "case_records" not in existing:
        op.create_table(
            "case_records",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("lookup_key", sa.String(length=128), nullable=False),
            sa.Column("complex_key", sa.String(length=64), nullable=True),
            sa.Column("case_type", sa.String(length=64), nullable=True),
            sa.Column("case_number_raw", sa.String(length=64), nullable=True),
            sa.Column("registration_year", sa.String(length=16), nullable=True),
            sa.Column("case_number_formatted", sa.String(length=128), nullable=True),
            sa.Column("cnr_number", sa.String(length=32), nullable=True),
            sa.Column("court_name", sa.String(length=255), nullable=True),
            sa.Column("filing_number", sa.String(length=64), nullable=True),
            sa.Column("filing_date", sa.String(length=32), nullable=True),
            sa.Column("registration_date", sa.String(length=32), nullable=True),
            sa.Column("petitioner_name", sa.Text(), nullable=True),
            sa.Column("respondent_name", sa.Text(), nullable=True),
            sa.Column("advocate_names", sa.Text(), nullable=True),
            sa.Column("previous_hearing_date", sa.String(length=32), nullable=True),
            sa.Column("next_hearing_date", sa.String(length=32), nullable=True),
            sa.Column("current_case_stage", sa.Text(), nullable=True),
            sa.Column("case_status", sa.String(length=128), nullable=True),
            sa.Column("disposal_date", sa.String(length=32), nullable=True),
            sa.Column("case_history", sa.Text(), nullable=True),
            sa.Column("acts_and_sections", sa.Text(), nullable=True),
            sa.Column("orders_and_judgments", sa.Text(), nullable=True),
            sa.Column("last_retrieved_at", sa.String(length=64), nullable=False),
            sa.Column("retrieval_status", sa.String(length=64), nullable=False),
            sa.Column("retrieval_error", sa.Text(), nullable=True),
            sa.Column("raw_json", sa.Text(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("lookup_key"),
        )
        op.create_index("idx_case_records_cnr", "case_records", ["cnr_number"])

    if "tracked_cases" not in existing:
        op.create_table(
            "tracked_cases",
            sa.Column("cnr", sa.String(length=32), nullable=False),
            sa.Column("complex_key", sa.String(length=64), nullable=True),
            sa.Column("case_number", sa.String(length=128), nullable=True),
            sa.Column("petitioner", sa.Text(), nullable=True),
            sa.Column("respondent", sa.Text(), nullable=True),
            sa.Column("case_status", sa.String(length=128), nullable=True),
            sa.Column("next_hearing_date", sa.String(length=32), nullable=True),
            sa.Column("court_hall", sa.String(length=128), nullable=True),
            sa.Column("raw_json", sa.Text(), nullable=False),
            sa.Column("updated_at", sa.String(length=64), nullable=False),
            sa.PrimaryKeyConstraint("cnr"),
        )

    if "bulk_jobs" not in existing:
        op.create_table(
            "bulk_jobs",
            sa.Column("job_id", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("processed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("retrieved_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cache_hits", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("current_case", sa.String(length=128), nullable=True),
            sa.Column("current_step", sa.Text(), nullable=True),
            sa.Column("elapsed_seconds", sa.Float(), nullable=True),
            sa.Column("eta_seconds", sa.Float(), nullable=True),
            sa.Column("download_url", sa.String(length=255), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("pid", sa.Integer(), nullable=True),
            sa.Column("updated_at", sa.String(length=64), nullable=False),
            sa.PrimaryKeyConstraint("job_id"),
        )

    if "auto_sync_config" not in existing:
        op.create_table(
            "auto_sync_config",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("enabled", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("run_time_ist", sa.String(length=16), nullable=False, server_default="17:00"),
            sa.Column("complex_key", sa.String(length=64), nullable=False, server_default="all"),
            sa.Column("full_scan", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("target_day", sa.String(length=16), nullable=False, server_default="tomorrow"),
            sa.Column("run_date", sa.String(length=32), nullable=True),
            sa.Column("target_date", sa.String(length=32), nullable=True),
            sa.Column("auto_retry_enabled", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("retry_delay_minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("pending_retry_at", sa.String(length=64), nullable=True),
            sa.Column("pending_retry_target_date", sa.String(length=32), nullable=True),
            sa.Column("last_retry_status", sa.String(length=64), nullable=True),
            sa.Column("last_retry_at", sa.String(length=64), nullable=True),
            sa.Column("last_run_date_ist", sa.String(length=32), nullable=True),
            sa.Column("last_job_id", sa.String(length=64), nullable=True),
            sa.Column("last_status", sa.String(length=64), nullable=True),
            sa.Column("last_rows_synced", sa.Integer(), nullable=True),
            sa.Column("last_run_at", sa.String(length=64), nullable=True),
            sa.Column("updated_at", sa.String(length=64), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )

    if "causelist_sync_boards" not in existing:
        op.create_table(
            "causelist_sync_boards",
            sa.Column("causelist_date", sa.String(length=16), nullable=False),
            sa.Column("complex_key", sa.String(length=64), nullable=False),
            sa.Column("est_code", sa.String(length=64), nullable=False),
            sa.Column("court_no", sa.String(length=64), nullable=False),
            sa.Column("court_name", sa.String(length=255), nullable=True),
            sa.Column("list_type", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
            sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("updated_at", sa.String(length=64), nullable=False),
            sa.PrimaryKeyConstraint(
                "causelist_date", "complex_key", "est_code", "court_no", "list_type"
            ),
        )


def downgrade() -> None:
    op.drop_table("causelist_sync_boards")
    op.drop_table("auto_sync_config")
    op.drop_table("bulk_jobs")
    op.drop_table("tracked_cases")
    op.drop_index("idx_case_records_cnr", table_name="case_records")
    op.drop_table("case_records")
    op.drop_index("idx_causelist_board", table_name="causelist_entries")
    op.drop_index("idx_causelist_lookup", table_name="causelist_entries")
    op.drop_table("causelist_entries")
