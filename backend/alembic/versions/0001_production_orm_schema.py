"""Production ORM schema with channels, ingestion_runs, audit_logs, and fingerprinted records.

Revision ID: 0001_production_orm_schema
Revises:
Create Date: 2026-12-04 13:48:00.000000
"""

import hashlib
import json
import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_production_orm_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _compute_fp(
    hearing_date: str,
    case_number: str,
    court_hall: str,
    court_name: str,
    petitioner: str,
    respondent: str,
    lawyer_name: str,
    source_message_id: str,
) -> str:
    if case_number and case_number.strip():
        norm_case = re.sub(r"\s+", "", case_number.strip().upper())
        hall_or_court = (court_hall or court_name or "").strip().upper()
        raw_key = f"{hearing_date}|{norm_case}|{hall_or_court}"
    else:
        raw_key = "|".join([
            hearing_date,
            (court_hall or "").strip().upper(),
            (court_name or "").strip().upper(),
            (petitioner or "").strip().lower(),
            (respondent or "").strip().lower(),
            (lawyer_name or "").strip().lower(),
            (source_message_id or "").strip(),
        ])
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:48]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "channels" not in existing_tables:
        op.create_table(
            "channels",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("username_or_link", sa.String(length=512), nullable=False),
            sa.Column("district", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("court_name", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("access_type", sa.String(length=32), nullable=False, server_default="public"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("username_or_link"),
        )

    if "daily_collections" not in existing_tables:
        op.create_table(
            "daily_collections",
            sa.Column("hearing_date", sa.String(length=16), nullable=False),
            sa.Column("is_complete", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_demo_data", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_channels_checked", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("successful_channels", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("empty_channels", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed_channels", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("documents_downloaded", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("records_requiring_verification", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("channel_results_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("hearing_date"),
        )

    if "ingestion_runs" not in existing_tables:
        op.create_table(
            "ingestion_runs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("hearing_date", sa.String(length=16), nullable=False),
            sa.Column("channel_id", sa.String(length=64), nullable=False),
            sa.Column("channel_name", sa.String(length=255), nullable=False),
            sa.Column("district", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("messages_scanned", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("documents_downloaded", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("records_extracted", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["hearing_date"], ["daily_collections.hearing_date"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_ingestion_runs_hearing_date", "ingestion_runs", ["hearing_date"])
        op.create_index("ix_ingestion_runs_channel_id", "ingestion_runs", ["channel_id"])

        # Backfill ingestion_runs from existing daily_collections.channel_results_json
        if "daily_collections" in existing_tables:
            collections = bind.execute(
                sa.text("SELECT hearing_date, channel_results_json FROM daily_collections")
            ).fetchall()
            for hearing_date, ch_json in collections:
                try:
                    items = json.loads(ch_json or "[]")
                except Exception:
                    items = []
                for item in items:
                    bind.execute(
                        sa.text(
                            "INSERT INTO ingestion_runs "
                            "(hearing_date, channel_id, channel_name, district, status, messages_scanned, documents_downloaded, records_extracted, error) "
                            "VALUES (:hearing_date, :channel_id, :channel_name, :district, :status, :messages_scanned, :documents_downloaded, :records_extracted, :error)"
                        ),
                        {
                            "hearing_date": hearing_date,
                            "channel_id": item.get("channel_id", "unknown"),
                            "channel_name": item.get("channel_name", "unknown"),
                            "district": item.get("district", ""),
                            "status": item.get("status", "empty"),
                            "messages_scanned": int(item.get("messages_scanned", 0)),
                            "documents_downloaded": int(item.get("documents_downloaded", 0)),
                            "records_extracted": int(item.get("records_extracted", 0)),
                            "error": item.get("error"),
                        },
                    )

    if "causelist_records" not in existing_tables:
        op.create_table(
            "causelist_records",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("hearing_date", sa.String(length=16), nullable=False),
            sa.Column("record_fingerprint", sa.String(length=64), nullable=True),
            sa.Column("district", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("court_name", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("court_hall", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("judge_name", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("case_number", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("petitioner", sa.Text(), nullable=False, server_default=""),
            sa.Column("respondent", sa.Text(), nullable=False, server_default=""),
            sa.Column("lawyer_name", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("case_stage", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("telegram_channel", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("source_message_id", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("source_references_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("needs_verification", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("verification_reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id"),
        )
    else:
        existing_cols = {c["name"] for c in inspector.get_columns("causelist_records")}
        with op.batch_alter_table("causelist_records") as batch_op:
            if "record_fingerprint" not in existing_cols:
                batch_op.add_column(sa.Column("record_fingerprint", sa.String(length=64), nullable=True))
            if "created_at" not in existing_cols:
                batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))

        # Backfill fingerprints for existing rows safely without duplicates
        rows = bind.execute(
            sa.text(
                "SELECT id, hearing_date, case_number, court_hall, court_name, petitioner, respondent, lawyer_name, source_message_id, record_fingerprint "
                "FROM causelist_records ORDER BY id ASC"
            )
        ).fetchall()
        seen_by_date: dict[str, set[str]] = {}
        for row in rows:
            row_id, h_date, c_num, hall, c_name, pet, resp, lawyer, msg_id, existing_fp = row
            seen = seen_by_date.setdefault(h_date, set())
            if existing_fp:
                seen.add(existing_fp)
                continue
            base_fp = _compute_fp(h_date, c_num, hall, c_name, pet, resp, lawyer, msg_id)
            fp = base_fp
            dup_idx = 1
            while fp in seen:
                fp = f"{base_fp[:42]}_d{dup_idx}"
                dup_idx += 1
            seen.add(fp)
            bind.execute(
                sa.text("UPDATE causelist_records SET record_fingerprint = :fp WHERE id = :id"),
                {"fp": fp, "id": row_id},
            )

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("causelist_records")} if "causelist_records" in existing_tables else set()
    for idx_name, cols, is_unique in [
        ("idx_records_date", ["hearing_date"], False),
        ("idx_records_lawyer", ["lawyer_name"], False),
        ("idx_records_hall", ["court_hall"], False),
        ("idx_records_date_district_hall", ["hearing_date", "district", "court_hall"], False),
        ("idx_records_date_case", ["hearing_date", "case_number"], False),
        ("uq_records_date_fingerprint", ["hearing_date", "record_fingerprint"], True),
    ]:
        if idx_name not in existing_indexes:
            op.create_index(idx_name, "causelist_records", cols, unique=is_unique)

    if "audit_logs" not in existing_tables:
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("hearing_date", sa.String(length=16), nullable=True),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"])
        op.create_index("ix_audit_logs_hearing_date", "audit_logs", ["hearing_date"])
        op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("ingestion_runs")
    op.drop_table("channels")
    op.drop_index("uq_records_date_fingerprint", table_name="causelist_records")
    op.drop_index("idx_records_date_case", table_name="causelist_records")
    op.drop_index("idx_records_date_district_hall", table_name="causelist_records")
    with op.batch_alter_table("causelist_records") as batch_op:
        batch_op.drop_column("created_at")
        batch_op.drop_column("record_fingerprint")
