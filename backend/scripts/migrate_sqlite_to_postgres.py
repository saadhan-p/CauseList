"""One-time idempotent data migration from ecourts_data/ecourts.db (SQLite) into PostgreSQL."""

from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import sys

# Ensure backend/ is on sys.path when executed directly
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import get_session, init_db
from app.orm_models import (
    EcourtsAutoSyncConfigModel,
    EcourtsBulkJobModel,
    EcourtsCaseRecordModel,
    EcourtsCauselistEntryModel,
    EcourtsSyncBoardModel,
    EcourtsTrackedCaseModel,
)


def migrate_sqlite_to_postgres(sqlite_path: Path, *, chunk_size: int = 1000) -> dict[str, int]:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite file not found: {sqlite_path}")

    init_db()
    sconn = sqlite3.connect(str(sqlite_path))
    sconn.row_factory = sqlite3.Row
    migrated: dict[str, int] = {}

    try:
        # 1. causelist_entries (skip dates already present in PostgreSQL for idempotency)
        with get_session() as session:
            existing_dates = set(
                session.execute(select(EcourtsCauselistEntryModel.causelist_date).distinct())
                .scalars()
                .all()
            )
            sq_dates = [
                r[0]
                for r in sconn.execute("SELECT DISTINCT causelist_date FROM causelist_entries").fetchall()
            ]
            entries_inserted = 0
            for d_str in sq_dates:
                if d_str in existing_dates:
                    continue
                cur = sconn.execute(
                    "SELECT * FROM causelist_entries WHERE causelist_date = ? ORDER BY id ASC",
                    (d_str,),
                )
                while True:
                    batch = cur.fetchmany(chunk_size)
                    if not batch:
                        break
                    mappings = []
                    for row in batch:
                        r = dict(row)
                        mappings.append(
                            {
                                "causelist_date": r.get("causelist_date") or d_str,
                                "complex_key": r.get("complex_key") or "",
                                "est_code": r.get("est_code"),
                                "court_no": r.get("court_no"),
                                "court_hall": r.get("court_hall"),
                                "judge_name": r.get("judge_name"),
                                "list_type": r.get("list_type"),
                                "serial_number": r.get("serial_number"),
                                "case_number": r.get("case_number"),
                                "case_type": r.get("case_type"),
                                "petitioner": r.get("petitioner"),
                                "respondent": r.get("respondent"),
                                "advocate_petitioner": r.get("advocate_petitioner"),
                                "advocate_respondent": r.get("advocate_respondent"),
                                "next_hearing_date": r.get("next_hearing_date"),
                                "purpose": r.get("purpose"),
                                "raw_json": r.get("raw_json"),
                                "synced_at": r.get("synced_at") or "",
                            }
                        )
                    session.bulk_insert_mappings(EcourtsCauselistEntryModel, mappings)
                    entries_inserted += len(mappings)
            migrated["causelist_entries_inserted"] = entries_inserted

        # 2. causelist_sync_boards
        board_rows = [dict(r) for r in sconn.execute("SELECT * FROM causelist_sync_boards").fetchall()]
        if board_rows:
            dedup_boards = {}
            for b in board_rows:
                key = (
                    b["causelist_date"],
                    b["complex_key"],
                    b["est_code"],
                    b["court_no"],
                    b["list_type"],
                )
                dedup_boards[key] = {
                    "causelist_date": b["causelist_date"],
                    "complex_key": b["complex_key"],
                    "est_code": b["est_code"],
                    "court_no": b["court_no"],
                    "court_name": b.get("court_name"),
                    "list_type": b["list_type"],
                    "status": b.get("status") or "pending",
                    "row_count": int(b.get("row_count") or 0),
                    "error": b.get("error"),
                    "updated_at": b.get("updated_at") or "",
                }
            vals = list(dedup_boards.values())
            with get_session() as session:
                for i in range(0, len(vals), chunk_size):
                    chunk = vals[i : i + chunk_size]
                    stmt = pg_insert(EcourtsSyncBoardModel).values(chunk)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=[
                            "causelist_date",
                            "complex_key",
                            "est_code",
                            "court_no",
                            "list_type",
                        ],
                        set_={
                            "court_name": stmt.excluded.court_name,
                            "status": stmt.excluded.status,
                            "row_count": stmt.excluded.row_count,
                            "error": stmt.excluded.error,
                            "updated_at": stmt.excluded.updated_at,
                        },
                    )
                    session.execute(stmt)
            migrated["causelist_sync_boards_upserted"] = len(vals)

        # 3. auto_sync_config
        cfg_rows = [dict(r) for r in sconn.execute("SELECT * FROM auto_sync_config").fetchall()]
        if cfg_rows:
            with get_session() as session:
                for cfg in cfg_rows:
                    values = {
                        "id": int(cfg.get("id") or 1),
                        "enabled": int(cfg.get("enabled") if cfg.get("enabled") is not None else 1),
                        "run_time_ist": cfg.get("run_time_ist") or "17:00",
                        "complex_key": cfg.get("complex_key") or "all",
                        "full_scan": int(cfg.get("full_scan") or 0),
                        "target_day": cfg.get("target_day") or "tomorrow",
                        "run_date": cfg.get("run_date"),
                        "target_date": cfg.get("target_date"),
                        "auto_retry_enabled": int(
                            cfg.get("auto_retry_enabled") if cfg.get("auto_retry_enabled") is not None else 1
                        ),
                        "retry_delay_minutes": int(cfg.get("retry_delay_minutes") or 30),
                        "pending_retry_at": cfg.get("pending_retry_at"),
                        "pending_retry_target_date": cfg.get("pending_retry_target_date"),
                        "last_retry_status": cfg.get("last_retry_status"),
                        "last_retry_at": cfg.get("last_retry_at"),
                        "last_run_date_ist": cfg.get("last_run_date_ist"),
                        "last_job_id": cfg.get("last_job_id"),
                        "last_status": cfg.get("last_status"),
                        "last_rows_synced": cfg.get("last_rows_synced"),
                        "last_run_at": cfg.get("last_run_at"),
                        "updated_at": cfg.get("updated_at") or "",
                    }
                    stmt = pg_insert(EcourtsAutoSyncConfigModel).values(values)
                    update_cols = {k: getattr(stmt.excluded, k) for k in values if k != "id"}
                    stmt = stmt.on_conflict_do_update(index_elements=["id"], set_=update_cols)
                    session.execute(stmt)
            migrated["auto_sync_config_upserted"] = len(cfg_rows)

        # 4. case_records
        case_rows = [dict(r) for r in sconn.execute("SELECT * FROM case_records").fetchall()]
        if case_rows:
            with get_session() as session:
                for c in case_rows:
                    values = {k: v for k, v in c.items() if k != "id"}
                    stmt = pg_insert(EcourtsCaseRecordModel).values(values)
                    update_cols = {k: getattr(stmt.excluded, k) for k in values if k != "lookup_key"}
                    stmt = stmt.on_conflict_do_update(index_elements=["lookup_key"], set_=update_cols)
                    session.execute(stmt)
            migrated["case_records_upserted"] = len(case_rows)

        # 5. bulk_jobs
        job_rows = [dict(r) for r in sconn.execute("SELECT * FROM bulk_jobs").fetchall()]
        if job_rows:
            with get_session() as session:
                for j in job_rows:
                    stmt = pg_insert(EcourtsBulkJobModel).values(j)
                    update_cols = {k: getattr(stmt.excluded, k) for k in j if k != "job_id"}
                    stmt = stmt.on_conflict_do_update(index_elements=["job_id"], set_=update_cols)
                    session.execute(stmt)
            migrated["bulk_jobs_upserted"] = len(job_rows)

        # 6. tracked_cases
        tracked_rows = [dict(r) for r in sconn.execute("SELECT * FROM tracked_cases").fetchall()]
        if tracked_rows:
            with get_session() as session:
                for t in tracked_rows:
                    stmt = pg_insert(EcourtsTrackedCaseModel).values(t)
                    update_cols = {k: getattr(stmt.excluded, k) for k in t if k != "cnr"}
                    stmt = stmt.on_conflict_do_update(index_elements=["cnr"], set_=update_cols)
                    session.execute(stmt)
            migrated["tracked_cases_upserted"] = len(tracked_rows)

        # Verify totals in PostgreSQL
        with get_session() as session:
            migrated["pg_causelist_entries_total"] = int(
                session.execute(select(func.count()).select_from(EcourtsCauselistEntryModel)).scalar() or 0
            )
            migrated["pg_sync_boards_total"] = int(
                session.execute(select(func.count()).select_from(EcourtsSyncBoardModel)).scalar() or 0
            )
            migrated["pg_bulk_jobs_total"] = int(
                session.execute(select(func.count()).select_from(EcourtsBulkJobModel)).scalar() or 0
            )
    finally:
        sconn.close()

    return migrated


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate ecourts.db SQLite data into PostgreSQL.")
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=BACKEND_DIR / "ecourts_data" / "ecourts.db",
        help="Path to legacy SQLite ecourts.db file",
    )
    args = parser.parse_args()
    summary = migrate_sqlite_to_postgres(args.sqlite_path)
    print("Migration summary:", summary)
