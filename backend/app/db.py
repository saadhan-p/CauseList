import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from app.config import BASE_DIR
from app.models import (
    CauseListRecord,
    ChannelResult,
    FetchCauseListResponse,
    SourceReference,
)

DB_DIR = BASE_DIR / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_DIR / "causelist.db"


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_collections (
                hearing_date TEXT PRIMARY KEY,
                is_complete INTEGER NOT NULL,
                is_demo_data INTEGER NOT NULL,
                total_channels_checked INTEGER NOT NULL,
                successful_channels INTEGER NOT NULL,
                empty_channels INTEGER NOT NULL,
                failed_channels INTEGER NOT NULL,
                documents_downloaded INTEGER NOT NULL,
                records_requiring_verification INTEGER NOT NULL,
                channel_results_json TEXT NOT NULL,
                warnings_json TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS causelist_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hearing_date TEXT NOT NULL,
                district TEXT NOT NULL,
                court_name TEXT NOT NULL,
                court_hall TEXT NOT NULL,
                judge_name TEXT NOT NULL,
                case_number TEXT NOT NULL,
                petitioner TEXT NOT NULL,
                respondent TEXT NOT NULL,
                lawyer_name TEXT NOT NULL,
                case_stage TEXT NOT NULL,
                telegram_channel TEXT NOT NULL,
                source_message_id TEXT NOT NULL,
                source_references_json TEXT NOT NULL,
                needs_verification INTEGER NOT NULL,
                verification_reason TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_records_date ON causelist_records (hearing_date)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_records_lawyer ON causelist_records (lawyer_name)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_records_hall ON causelist_records (court_hall)"
        )


def save_collection(response: FetchCauseListResponse) -> None:
    init_db()
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO daily_collections (
                hearing_date, is_complete, is_demo_data, total_channels_checked,
                successful_channels, empty_channels, failed_channels,
                documents_downloaded, records_requiring_verification,
                channel_results_json, warnings_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(hearing_date) DO UPDATE SET
                is_complete=excluded.is_complete,
                is_demo_data=excluded.is_demo_data,
                total_channels_checked=excluded.total_channels_checked,
                successful_channels=excluded.successful_channels,
                empty_channels=excluded.empty_channels,
                failed_channels=excluded.failed_channels,
                documents_downloaded=excluded.documents_downloaded,
                records_requiring_verification=excluded.records_requiring_verification,
                channel_results_json=excluded.channel_results_json,
                warnings_json=excluded.warnings_json,
                updated_at=CURRENT_TIMESTAMP
            """,
            (
                response.hearing_date,
                int(response.is_complete),
                int(response.is_demo_data),
                response.total_channels_checked,
                response.successful_channels,
                response.empty_channels,
                response.failed_channels,
                response.documents_downloaded,
                response.records_requiring_verification,
                json.dumps([c.model_dump() for c in response.channel_results]),
                json.dumps(response.warnings),
            ),
        )
        conn.execute(
            "DELETE FROM causelist_records WHERE hearing_date = ?",
            (response.hearing_date,),
        )
        conn.executemany(
            """
            INSERT INTO causelist_records (
                hearing_date, district, court_name, court_hall, judge_name,
                case_number, petitioner, respondent, lawyer_name, case_stage,
                telegram_channel, source_message_id, source_references_json,
                needs_verification, verification_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    response.hearing_date,
                    r.district,
                    r.court_name,
                    r.court_hall,
                    r.judge_name,
                    r.case_number,
                    r.petitioner,
                    r.respondent,
                    r.lawyer_name,
                    r.case_stage,
                    r.telegram_channel,
                    r.source_message_id,
                    json.dumps([ref.model_dump() for ref in r.source_references]),
                    int(r.needs_verification),
                    r.verification_reason,
                )
                for r in response.records
            ],
        )


def load_records(hearing_date: str) -> List[CauseListRecord]:
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM causelist_records WHERE hearing_date = ? ORDER BY id ASC",
            (hearing_date,),
        ).fetchall()
    return [
        CauseListRecord(
            hearing_date=row["hearing_date"],
            district=row["district"],
            court_name=row["court_name"],
            court_hall=row["court_hall"],
            judge_name=row["judge_name"],
            case_number=row["case_number"],
            petitioner=row["petitioner"],
            respondent=row["respondent"],
            lawyer_name=row["lawyer_name"],
            case_stage=row["case_stage"],
            telegram_channel=row["telegram_channel"],
            source_message_id=row["source_message_id"],
            source_references=[SourceReference(**ref) for ref in json.loads(row["source_references_json"])],
            needs_verification=bool(row["needs_verification"]),
            verification_reason=row["verification_reason"],
        )
        for row in rows
    ]


def load_collection(hearing_date: str) -> Optional[FetchCauseListResponse]:
    init_db()
    with _get_conn() as conn:
        meta = conn.execute(
            "SELECT * FROM daily_collections WHERE hearing_date = ?",
            (hearing_date,),
        ).fetchone()
    if not meta:
        return None
    records = load_records(hearing_date)
    return FetchCauseListResponse(
        hearing_date=meta["hearing_date"],
        is_complete=bool(meta["is_complete"]),
        is_demo_data=bool(meta["is_demo_data"]),
        total_channels_checked=meta["total_channels_checked"],
        successful_channels=meta["successful_channels"],
        empty_channels=meta["empty_channels"],
        failed_channels=meta["failed_channels"],
        documents_downloaded=meta["documents_downloaded"],
        records_extracted=len(records),
        records_requiring_verification=meta["records_requiring_verification"],
        channel_results=[ChannelResult(**c) for c in json.loads(meta["channel_results_json"])],
        records=records,
        warnings=json.loads(meta["warnings_json"]),
    )


def list_stored_dates() -> List[str]:
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT hearing_date FROM daily_collections ORDER BY hearing_date DESC"
        ).fetchall()
    return [r["hearing_date"] for r in rows]


def get_db_stats() -> Dict[str, Any]:
    init_db()
    file_size = 0
    if DB_PATH.exists():
        file_size = os.path.getsize(DB_PATH)

    def format_size(bytes_num: int) -> str:
        for unit in ["B", "KB", "MB", "GB"]:
            if bytes_num < 1024.0:
                return f"{bytes_num:.2f} {unit}"
            bytes_num /= 1024.0
        return f"{bytes_num:.2f} TB"

    tables_info = []
    total_records = 0
    total_collections = 0
    dates_breakdown = []

    with _get_conn() as conn:
        for tbl in ["causelist_records", "daily_collections"]:
            cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            col_info = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
            cols = [c["name"] for c in col_info]
            tables_info.append({
                "name": tbl,
                "row_count": cnt,
                "columns": cols,
            })
            if tbl == "causelist_records":
                total_records = cnt
            elif tbl == "daily_collections":
                total_collections = cnt

        rows = conn.execute(
            """
            SELECT hearing_date, COUNT(*) as record_count 
            FROM causelist_records 
            GROUP BY hearing_date 
            ORDER BY hearing_date DESC
            """
        ).fetchall()
        for r in rows:
            dates_breakdown.append({
                "hearing_date": r["hearing_date"],
                "record_count": r["record_count"],
            })

    return {
        "db_path": str(DB_PATH),
        "db_filename": DB_PATH.name,
        "file_size_bytes": file_size,
        "file_size_formatted": format_size(file_size),
        "total_records": total_records,
        "total_collections": total_collections,
        "tables": tables_info,
        "dates": dates_breakdown,
    }


def query_table(
    table_name: str,
    limit: int = 50,
    offset: int = 0,
    search: Optional[str] = None,
    hearing_date: Optional[str] = None,
    needs_verification: Optional[bool] = None,
) -> Dict[str, Any]:
    init_db()
    allowed_tables = {"causelist_records", "daily_collections"}
    if table_name not in allowed_tables:
        table_name = "causelist_records"

    limit = min(max(1, limit), 200)
    offset = max(0, offset)

    where_clauses = []
    params: List[Any] = []

    if table_name == "causelist_records":
        if hearing_date:
            where_clauses.append("hearing_date = ?")
            params.append(hearing_date)
        if needs_verification is not None:
            where_clauses.append("needs_verification = ?")
            params.append(1 if needs_verification else 0)
        if search and search.strip():
            search_pattern = f"%{search.strip()}%"
            where_clauses.append(
                "(case_number LIKE ? OR lawyer_name LIKE ? OR court_hall LIKE ? OR district LIKE ? OR court_name LIKE ? OR petitioner LIKE ? OR respondent LIKE ? OR judge_name LIKE ?)"
            )
            params.extend([search_pattern] * 8)
    elif table_name == "daily_collections":
        if hearing_date:
            where_clauses.append("hearing_date = ?")
            params.append(hearing_date)
        if search and search.strip():
            search_pattern = f"%{search.strip()}%"
            where_clauses.append("hearing_date LIKE ?")
            params.append(search_pattern)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    with _get_conn() as conn:
        col_info = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        columns = [c["name"] for c in col_info]

        count_sql = f"SELECT COUNT(*) FROM {table_name} {where_sql}"
        total = conn.execute(count_sql, params).fetchone()[0]

        order_col = "id" if "id" in columns else "hearing_date"
        query_sql = f"SELECT * FROM {table_name} {where_sql} ORDER BY {order_col} DESC LIMIT ? OFFSET ?"
        rows_data = conn.execute(query_sql, params + [limit, offset]).fetchall()
        rows = [dict(r) for r in rows_data]

    return {
        "table_name": table_name,
        "total": total,
        "limit": limit,
        "offset": offset,
        "columns": columns,
        "rows": rows,
    }


