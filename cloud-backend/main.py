"""Lightweight FastAPI cloud backend for Azure App Service (Linux, Python 3.14)."""

from __future__ import annotations

import hmac
import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from psycopg.rows import dict_row
from pydantic import BaseModel, Field


def _get_allowed_origins() -> list[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "*").strip()
    if not raw or raw == "*":
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _get_database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise HTTPException(status_code=500, detail="DATABASE_URL is not configured")
    # Normalize SQLAlchemy-style URLs if present
    if url.startswith("postgresql+psycopg://"):
        url = "postgresql://" + url[len("postgresql+psycopg://") :]
    elif url.startswith("postgresql+psycopg2://"):
        url = "postgresql://" + url[len("postgresql+psycopg2://") :]
    elif url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    return url


def _get_conn() -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(_get_database_url(), row_factory=dict_row)


app = FastAPI(title="CauseList Cloud API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Instant health probe with zero DB or external calls."""
    return {"status": "ok"}


@app.get("/api/causelists")
def get_causelists(
    date: Optional[str] = Query(default=None, description="Cause list date (DD-MM-YYYY)"),
    complex_key: Optional[str] = Query(
        default=None,
        description="cmm, city_civil, nyaya_degula, small_causes, mayo_hall, commercial_court",
    ),
    court_hall: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, description="Search case, party, advocate, or judge"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """Server-side paginated query over causelist_entries."""
    conditions: list[str] = []
    params: list[Any] = []

    if date:
        conditions.append("causelist_date = %s")
        params.append(date.strip())
    if complex_key:
        conditions.append("complex_key = %s")
        params.append(complex_key.strip())
    if court_hall:
        conditions.append("court_hall ILIKE %s")
        params.append(f"%{court_hall.strip()}%")
    if q:
        like = f"%{q.strip()}%"
        conditions.append(
            "("
            "case_number ILIKE %s OR "
            "petitioner ILIKE %s OR "
            "respondent ILIKE %s OR "
            "advocate_petitioner ILIKE %s OR "
            "advocate_respondent ILIKE %s OR "
            "judge_name ILIKE %s"
            ")"
        )
        params.extend([like, like, like, like, like, like])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    offset = (page - 1) * page_size

    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS cnt FROM causelist_entries {where_sql}", params)
            total = int(cur.fetchone()["cnt"])

            cur.execute(
                f"""
                SELECT
                    id, causelist_date, complex_key, est_code, court_no, court_hall,
                    judge_name, list_type, serial_number, case_number, case_type,
                    petitioner, respondent, advocate_petitioner, advocate_respondent,
                    next_hearing_date, purpose, raw_json, synced_at
                FROM causelist_entries
                {where_sql}
                ORDER BY id DESC
                LIMIT %s OFFSET %s
                """,
                [*params, page_size, offset],
            )
            rows = cur.fetchall()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "rows": rows,
    }


@app.get("/api/cases")
def get_cases(
    q: Optional[str] = Query(default=None, description="Search case number, CNR, or party name"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """Server-side paginated query over case_records."""
    conditions: list[str] = []
    params: list[Any] = []

    if q:
        like = f"%{q.strip()}%"
        conditions.append(
            "("
            "case_number_formatted ILIKE %s OR "
            "cnr_number ILIKE %s OR "
            "petitioner_name ILIKE %s OR "
            "respondent_name ILIKE %s"
            ")"
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    offset = (page - 1) * page_size

    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS cnt FROM case_records {where_sql}", params)
            total = int(cur.fetchone()["cnt"])

            cur.execute(
                f"""
                SELECT
                    id, lookup_key, complex_key, case_type, case_number_raw,
                    registration_year, case_number_formatted, cnr_number, court_name,
                    filing_number, filing_date, registration_date, petitioner_name,
                    respondent_name, advocate_names, previous_hearing_date,
                    next_hearing_date, current_case_stage, case_status, disposal_date,
                    case_history, acts_and_sections, orders_and_judgments,
                    last_retrieved_at, retrieval_status, retrieval_error, raw_json
                FROM case_records
                {where_sql}
                ORDER BY id DESC
                LIMIT %s OFFSET %s
                """,
                [*params, page_size, offset],
            )
            rows = cur.fetchall()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "rows": rows,
    }


class IngestPayload(BaseModel):
    replace_causelist_scope: bool = False
    causelist_rows: list[dict[str, Any]] = Field(default_factory=list)
    case_records: list[dict[str, Any]] = Field(default_factory=list)


def _as_text_json(val: Any) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return json.dumps(val, ensure_ascii=False)


@app.post("/api/admin/ingest")
def ingest_data(
    payload: IngestPayload,
    x_ingest_key: Optional[str] = Header(default=None, alias="X-Ingest-Key"),
) -> dict[str, Any]:
    """Protected batch ingest endpoint for local Mac scraper sync."""
    expected_key = os.getenv("INGEST_API_KEY", "").strip()
    if not expected_key:
        raise HTTPException(status_code=500, detail="INGEST_API_KEY is not configured")
    if not x_ingest_key or not hmac.compare_digest(x_ingest_key, expected_key):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Key")

    now_iso = datetime.now(timezone.utc).isoformat()
    inserted_causelists = 0
    upserted_cases = 0

    with _get_conn() as conn:
        with conn.cursor() as cur:
            if payload.causelist_rows:
                if payload.replace_causelist_scope:
                    scopes = {
                        (row.get("causelist_date"), row.get("complex_key"))
                        for row in payload.causelist_rows
                        if row.get("causelist_date") and row.get("complex_key")
                    }
                    for c_date, c_key in scopes:
                        cur.execute(
                            "DELETE FROM causelist_entries WHERE causelist_date = %s AND complex_key = %s",
                            (c_date, c_key),
                        )

                causelist_values = [
                    (
                        row.get("causelist_date", ""),
                        row.get("complex_key", ""),
                        row.get("est_code"),
                        row.get("court_no"),
                        row.get("court_hall"),
                        row.get("judge_name"),
                        row.get("list_type"),
                        row.get("serial_number"),
                        row.get("case_number"),
                        row.get("case_type"),
                        row.get("petitioner"),
                        row.get("respondent"),
                        row.get("advocate_petitioner"),
                        row.get("advocate_respondent"),
                        row.get("next_hearing_date"),
                        row.get("purpose"),
                        _as_text_json(row.get("raw_json")),
                        row.get("synced_at") or row.get("fetched_at") or now_iso,
                    )
                    for row in payload.causelist_rows
                ]
                cur.executemany(
                    """
                    INSERT INTO causelist_entries (
                        causelist_date, complex_key, est_code, court_no, court_hall,
                        judge_name, list_type, serial_number, case_number, case_type,
                        petitioner, respondent, advocate_petitioner, advocate_respondent,
                        next_hearing_date, purpose, raw_json, synced_at
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s
                    )
                    """,
                    causelist_values,
                )
                inserted_causelists = len(causelist_values)

            if payload.case_records:
                case_values = [
                    (
                        row["lookup_key"],
                        row.get("complex_key"),
                        row.get("case_type"),
                        row.get("case_number_raw"),
                        row.get("registration_year"),
                        row.get("case_number_formatted"),
                        row.get("cnr_number"),
                        row.get("court_name"),
                        row.get("filing_number"),
                        row.get("filing_date"),
                        row.get("registration_date"),
                        row.get("petitioner_name"),
                        row.get("respondent_name"),
                        row.get("advocate_names"),
                        row.get("previous_hearing_date"),
                        row.get("next_hearing_date"),
                        row.get("current_case_stage"),
                        row.get("case_status"),
                        row.get("disposal_date"),
                        _as_text_json(row.get("case_history")),
                        _as_text_json(row.get("acts_and_sections")),
                        _as_text_json(row.get("orders_and_judgments")),
                        row.get("last_retrieved_at") or now_iso,
                        row.get("retrieval_status") or "success",
                        row.get("retrieval_error"),
                        _as_text_json(row.get("raw_json")),
                    )
                    for row in payload.case_records
                    if row.get("lookup_key")
                ]
                if case_values:
                    cur.executemany(
                        """
                        INSERT INTO case_records (
                            lookup_key, complex_key, case_type, case_number_raw,
                            registration_year, case_number_formatted, cnr_number, court_name,
                            filing_number, filing_date, registration_date, petitioner_name,
                            respondent_name, advocate_names, previous_hearing_date,
                            next_hearing_date, current_case_stage, case_status, disposal_date,
                            case_history, acts_and_sections, orders_and_judgments,
                            last_retrieved_at, retrieval_status, retrieval_error, raw_json
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s, %s
                        )
                        ON CONFLICT (lookup_key) DO UPDATE SET
                            complex_key = EXCLUDED.complex_key,
                            case_type = EXCLUDED.case_type,
                            case_number_raw = EXCLUDED.case_number_raw,
                            registration_year = EXCLUDED.registration_year,
                            case_number_formatted = EXCLUDED.case_number_formatted,
                            cnr_number = EXCLUDED.cnr_number,
                            court_name = EXCLUDED.court_name,
                            filing_number = EXCLUDED.filing_number,
                            filing_date = EXCLUDED.filing_date,
                            registration_date = EXCLUDED.registration_date,
                            petitioner_name = EXCLUDED.petitioner_name,
                            respondent_name = EXCLUDED.respondent_name,
                            advocate_names = EXCLUDED.advocate_names,
                            previous_hearing_date = EXCLUDED.previous_hearing_date,
                            next_hearing_date = EXCLUDED.next_hearing_date,
                            current_case_stage = EXCLUDED.current_case_stage,
                            case_status = EXCLUDED.case_status,
                            disposal_date = EXCLUDED.disposal_date,
                            case_history = EXCLUDED.case_history,
                            acts_and_sections = EXCLUDED.acts_and_sections,
                            orders_and_judgments = EXCLUDED.orders_and_judgments,
                            last_retrieved_at = EXCLUDED.last_retrieved_at,
                            retrieval_status = EXCLUDED.retrieval_status,
                            retrieval_error = EXCLUDED.retrieval_error,
                            raw_json = EXCLUDED.raw_json
                        """,
                        case_values,
                    )
                    upserted_cases = len(case_values)

        conn.commit()

    return {
        "status": "ok",
        "inserted_causelists": inserted_causelists,
        "upserted_cases": upserted_cases,
    }
