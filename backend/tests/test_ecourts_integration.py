from fastapi.testclient import TestClient

from app.config import settings
from app.ecourts.adapter import (
    _combine_advocates,
    load_ecourts_records_from_sqlite,
    to_ecourts_date,
    to_iso_date,
)
from app.main import app
from app.models import CauseListRecord, ChannelCollectionStatus, ChannelResult
from app.services.report_service import build_frequent_lawyers

client = TestClient(app)


def test_ecourts_date_and_advocate_helpers():
    assert to_ecourts_date("2026-12-10") == "10-12-2026"
    assert to_iso_date("10-12-2026") == "2026-12-10"
    assert _combine_advocates("Adv A", "Adv B") == "Adv A / Adv B"
    assert _combine_advocates("Adv A", "Adv A") == "Adv A"
    assert _combine_advocates("", "Adv B") == "Adv B"


def _setup_clean_test_db(monkeypatch):
    import os
    from sqlalchemy import text
    from app import db
    from app.config import settings
    from app.orm_models import Base

    test_db_url = os.getenv(
        "TEST_DATABASE_URL",
        "postgresql://saadhan@localhost:5432/causelist_test",
    )
    monkeypatch.setattr(settings, "database_url", test_db_url)
    db.init_db()
    with db.get_engine().begin() as conn:
        for tbl in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"TRUNCATE TABLE {tbl.name} RESTART IDENTITY CASCADE"))
    return db


def test_ecourts_sqlite_adapter_mapping(monkeypatch):
    from app.ecourts.storage import mark_sync_board, save_causelist_board_rows, seed_sync_boards

    _setup_clean_test_db(monkeypatch)
    seed_sync_boards(
        "10-12-2026",
        "small_causes",
        [("1^705", "705", "SCCH-25", "CIVIL")],
    )
    save_causelist_board_rows(
        "10-12-2026",
        "small_causes",
        "1^705",
        "705",
        "CIVIL",
        [
            {
                "est_code": "1^705",
                "court_no": "705",
                "court_hall": "SCCH-25",
                "judge_name": "Hon Judge",
                "list_type": "CIVIL",
                "serial_number": "1",
                "case_number": "SC/100/2026",
                "petitioner": "Alpha",
                "respondent": "Beta",
                "advocate_petitioner": "Adv A",
                "advocate_respondent": "Adv B",
                "purpose": "Evidence",
            }
        ],
    )
    mark_sync_board(
        "10-12-2026", "small_causes", "1^705", "705", "CIVIL", status="done", row_count=1
    )

    records, channel_results, docs_count, _warnings = load_ecourts_records_from_sqlite("2026-12-10")
    assert len(records) == 1
    assert len(channel_results) == 6
    assert docs_count > 0
    sample = records[0]
    assert sample.hearing_date == "2026-12-10"
    assert sample.district == "Bengaluru"
    assert sample.telegram_channel == "ecourts:small_causes"
    assert sample.lawyer_name == "Adv A / Adv B"


def test_ecourts_and_bulk_excel_endpoints(monkeypatch):
    from app.ecourts.storage import save_causelist_board_rows

    _setup_clean_test_db(monkeypatch)
    save_causelist_board_rows(
        "10-12-2026",
        "small_causes",
        "1^705",
        "705",
        "CIVIL",
        [
            {
                "est_code": "1^705",
                "court_no": "705",
                "court_hall": "SCCH-25",
                "judge_name": "Hon Judge",
                "list_type": "CIVIL",
                "serial_number": "1",
                "case_number": "SC/100/2026",
            }
        ],
    )

    complexes_resp = client.get("/api/ecourts/complexes")
    assert complexes_resp.status_code == 200
    complexes = complexes_resp.json()
    assert len(complexes) == 6
    assert any(c["key"] == "small_causes" for c in complexes)

    dates_resp = client.get("/api/ecourts/cached-dates")
    assert dates_resp.status_code == 200
    dates = dates_resp.json()["dates"]
    assert any(d["date"] == "2026-12-10" for d in dates)

    tpl_resp = client.get("/api/cases/bulk-template")
    assert tpl_resp.status_code == 200
    assert "spreadsheetml.sheet" in tpl_resp.headers["content-type"]
    assert len(tpl_resp.content) > 1000

    reports_resp = client.get("/api/cases/bulk-reports")
    assert reports_resp.status_code == 200
    assert "reports" in reports_resp.json()


def test_auto_source_falls_back_to_telegram(monkeypatch):
    from app.config import settings

    _setup_clean_test_db(monkeypatch)
    monkeypatch.setattr(settings, "telegram_api_id", "")
    monkeypatch.setattr(settings, "telegram_api_hash", "")
    monkeypatch.setattr(settings, "admin_password", "")

    async def _empty_ecourts(*_args, **_kwargs):
        return (
            [],
            [
                ChannelResult(
                    channel_id="ecourts_cmm",
                    channel_name="eCourts • CMM",
                    district="Bengaluru",
                    status=ChannelCollectionStatus.EMPTY,
                )
            ],
            0,
            [],
        )

    monkeypatch.setattr("app.services.causelist_service.collect_from_ecourts", _empty_ecourts)
    resp = client.post(
        "/api/causelist/fetch",
        json={"hearing_date": "2026-11-30", "source": "auto"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["records_extracted"] >= 1
    assert any("fell back to Telegram backup" in w for w in data["warnings"])


def test_frequent_lawyers_ranking_and_endpoint():
    records = [
        CauseListRecord(case_number="CC/1/2026", lawyer_name="PP / KAVITHA H N"),
        CauseListRecord(case_number="CC/2/2026", lawyer_name="PP"),
        CauseListRecord(case_number="CC/3/2026", lawyer_name="APP"),
        CauseListRecord(case_number="CC/4/2026", lawyer_name=""),
    ]
    top = build_frequent_lawyers(records, limit=8)
    assert top[0].lawyer_name == "PP"
    assert top[0].total_cases == 2
    assert {item.lawyer_name: item.total_cases for item in top} == {
        "PP": 2,
        "APP": 1,
        "KAVITHA H N": 1,
    }

    resp = client.get("/api/reports/frequent-lawyers", params={"hearing_date": "2026-11-29"})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_sync_boards_and_auto_sync_schedule(monkeypatch):
    from datetime import datetime
    from app.config import settings
    from app.ecourts.auto_sync import resolve_auto_target_date
    from app.ecourts.storage import IST

    # Verify D-1 behavior: on 09-12-2026 at 17:00 IST, target_day='tomorrow' resolves 10-12-2026
    dec_9_5pm = datetime(2026, 12, 9, 17, 0, tzinfo=IST)
    assert resolve_auto_target_date("tomorrow", now_ist=dec_9_5pm) == "10-12-2026"

    monkeypatch.setattr(settings, "admin_password", "")
    boards_resp = client.get("/api/ecourts/sync-boards", params={"date": "2026-12-09"})
    assert boards_resp.status_code == 200
    bdata = boards_resp.json()
    assert bdata["causelist_date"] == "09-12-2026"
    assert len(bdata["by_complex"]) == 6

    auto_resp = client.get("/api/ecourts/auto-sync")
    assert auto_resp.status_code == 200
    adata = auto_resp.json()
    assert adata["run_time_ist"] == "17:00"
    assert adata["target_day"] == "tomorrow"
    assert adata["enabled"] is True
    assert adata["auto_retry_enabled"] is True
    assert adata["retry_delay_minutes"] == 30


def test_delayed_auto_retry_and_single_board_reset(monkeypatch):
    import asyncio
    from datetime import datetime, timedelta
    from app.ecourts.auto_sync import execute_pending_auto_retry, should_run_auto_retry
    from app.ecourts.storage import (
        IST,
        get_auto_sync_config,
        get_sync_board_progress,
        mark_sync_board,
        reset_single_sync_board,
        seed_sync_boards,
        update_auto_sync_run_state,
    )

    _setup_clean_test_db(monkeypatch)

    seed_sync_boards(
        "10-12-2026",
        "small_causes",
        [
            ("1^705", "705", "SCCH-25", "CIVIL"),
            ("1^706", "706", "SCCH-26", "CIVIL"),
        ],
    )
    mark_sync_board(
        "10-12-2026", "small_causes", "1^705", "705", "CIVIL",
        status="failed", error="InvalidRequestError",
    )
    mark_sync_board(
        "10-12-2026", "small_causes", "1^706", "706", "CIVIL",
        status="failed", error="TimeoutError",
    )

    # Single-board reset only resets 705, leaving 706 failed
    changed = reset_single_sync_board(
        "10-12-2026", "small_causes", "1^705", "705", "CIVIL"
    )
    assert changed == 1
    prog = get_sync_board_progress("10-12-2026", "small_causes")
    assert prog["pending"] == 1
    assert prog["failed"] == 1

    # When 0 errors remain, delayed retry skips cleanly without re-scraping
    mark_sync_board(
        "10-12-2026", "small_causes", "1^705", "705", "CIVIL",
        status="done", row_count=5,
    )
    mark_sync_board(
        "10-12-2026", "small_causes", "1^706", "706", "CIVIL",
        status="done", row_count=3,
    )
    due_past = (datetime.now(IST) - timedelta(minutes=1)).isoformat(timespec="seconds")
    update_auto_sync_run_state(
        pending_retry_at=due_past,
        pending_retry_target_date="10-12-2026",
    )
    cfg = get_auto_sync_config()
    assert should_run_auto_retry(cfg) is True

    res = asyncio.run(execute_pending_auto_retry(cfg))
    assert res["status"] == "skipped"
    assert res["reason"] == "no_errors"
    cfg_after = get_auto_sync_config()
    assert cfg_after["pending_retry_at"] is None


def test_bulk_enrich_accepts_case_num_column_alias(tmp_path, monkeypatch):
    import asyncio
    from datetime import datetime
    import io
    import pandas as pd
    from app.ecourts.bulk_case_service import enrich_cases_from_excel
    from app.ecourts.storage import IST, upsert_case_record

    _setup_clean_test_db(monkeypatch)
    export_dir = tmp_path / "exports"

    # Pre-seed cache in PostgreSQL so test needs zero live network calls
    upsert_case_record(
        "small_causes:CC:123:2025",
        "small_causes",
        {
            "case_number": "C.C./123/2025",
            "case_type": "CC",
            "case_number_raw": "123",
            "registration_year": "2025",
            "cnr_number": "KABG010001232025",
            "court_name": "Small Causes Court",
            "petitioner_name": "Alpha",
            "respondent_name": "Beta",
            "last_retrieved_at": datetime.now(IST).isoformat(timespec="seconds"),
            "retrieval_status": "Retrieved",
        },
    )

    df = pd.DataFrame([{"type": "CC", "case_num": 123, "year": 2025}])
    buf = io.BytesIO()
    df.to_excel(buf, index=False)

    res = asyncio.run(
        enrich_cases_from_excel(
            buf.getvalue(),
            complex_key="small_causes",
            max_cache_age_hours=24.0,
            export_dir=export_dir,
        )
    )
    assert res["total_rows"] == 1
    assert res["retrieved_count"] == 1
    assert res["rows"][0]["cnr_number"] == "KABG010001232025"


def test_protected_routes_logout_and_fail_closed_production():
    orig_env = settings.app_env
    orig_password = settings.admin_password
    try:
        settings.app_env = "development"
        settings.admin_password = "StrongTestPassword!99"

        # Protected endpoints reject unauthenticated callers
        assert client.get("/api/channels").status_code == 401
        assert client.get("/api/cases/cached").status_code == 401

        login_res = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "StrongTestPassword!99"},
        )
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/channels", headers=headers).status_code == 200
        assert client.get("/api/cases/cached", headers=headers).status_code == 200

        # Logout revokes the issued token immediately
        logout_res = client.post("/api/admin/auth/logout", headers=headers)
        assert logout_res.status_code == 200
        assert client.get("/api/channels", headers=headers).status_code == 401
        status_after = client.get("/api/admin/auth/status", headers=headers).json()
        assert status_after["authenticated"] is False

        # Production fails closed when ADMIN_PASSWORD is missing
        settings.app_env = "production"
        settings.admin_password = ""
        prod_login = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "anything"},
        )
        assert prod_login.status_code == 503
        assert client.get("/api/channels").status_code in (401, 503)
    finally:
        settings.app_env = orig_env
        settings.admin_password = orig_password


def test_input_validation_job_id_and_bulk_row_limit():
    import io
    import pandas as pd

    orig_env = settings.app_env
    orig_password = settings.admin_password
    orig_max_rows = settings.max_bulk_rows
    try:
        settings.app_env = "development"
        settings.admin_password = ""
        settings.max_bulk_rows = 2

        assert client.get("/api/cases/bulk-enrich/bad!id").status_code == 400
        assert client.get("/api/cases/bulk-enrich/bad!id/download").status_code == 400
        assert client.get("/api/causelist/fetch/status/bad!id").status_code == 400

        df = pd.DataFrame(
            [
                {"type": "CC", "case_num": 1, "year": 2025},
                {"type": "CC", "case_num": 2, "year": 2025},
                {"type": "CC", "case_num": 3, "year": 2025},
            ]
        )
        buf = io.BytesIO()
        df.to_excel(buf, index=False)

        res = client.post(
            "/api/cases/bulk-enrich",
            files={
                "file": (
                    "too_many.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert res.status_code == 400
        assert "maximum allowed 2 rows" in res.json()["detail"]
    finally:
        settings.app_env = orig_env
        settings.admin_password = orig_password
        settings.max_bulk_rows = orig_max_rows


def test_login_lockout_ignores_spoofed_xff_and_enforces_global_cap():
    from datetime import datetime, timezone
    from sqlalchemy import delete
    from app.db import get_session
    from app.orm_models import AuditLogModel

    orig_env = settings.app_env
    orig_password = settings.admin_password
    orig_trust = settings.trust_proxy_headers
    orig_attempts = settings.admin_max_login_attempts
    started_at = datetime.now(timezone.utc)
    try:
        settings.app_env = "development"
        settings.admin_password = "StrongTestPassword!99"
        settings.trust_proxy_headers = False
        settings.admin_max_login_attempts = 3

        # Rotating X-Forwarded-For must be ignored when trust_proxy_headers is False
        r1 = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "wrong-1"},
            headers={"X-Forwarded-For": "198.51.100.1"},
        )
        r2 = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "wrong-2"},
            headers={"X-Forwarded-For": "198.51.100.2"},
        )
        r3 = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "wrong-3"},
            headers={"X-Forwarded-For": "198.51.100.3"},
        )
        r4 = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "wrong-4"},
            headers={"X-Forwarded-For": "198.51.100.4"},
        )
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r3.status_code == 429
        assert r4.status_code == 429

        # Even with trusted proxy headers enabled, rotating IPs hit the global failure cap
        settings.trust_proxy_headers = True
        settings.admin_max_login_attempts = 2
        statuses = []
        for idx in range(10):
            resp = client.post(
                "/api/admin/auth/login",
                json={"username": settings.admin_username, "password": "wrong-ip"},
                headers={"X-Forwarded-For": f"203.0.113.{idx + 10}"},
            )
            statuses.append(resp.status_code)
        assert 429 in statuses
    finally:
        settings.app_env = orig_env
        settings.admin_password = orig_password
        settings.trust_proxy_headers = orig_trust
        settings.admin_max_login_attempts = orig_attempts
        with get_session() as session:
            session.execute(
                delete(AuditLogModel).where(AuditLogModel.created_at >= started_at)
            )
            session.commit()


def test_traffic_analytics_tracking_and_admin_summary():
    from datetime import datetime, timezone
    from sqlalchemy import delete
    from app.db import get_session
    from app.orm_models import PageViewModel

    orig_env = settings.app_env
    orig_password = settings.admin_password
    started_at = datetime.now(timezone.utc)
    try:
        settings.app_env = "development"
        settings.admin_password = "StrongTestPassword!99"

        # Ignores bots and /admin paths
        bot_res = client.post(
            "/api/analytics/visit",
            json={"path": "/"},
            headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"},
        )
        assert bot_res.status_code == 200
        assert bot_res.json()["recorded"] is False

        admin_res = client.post(
            "/api/analytics/visit",
            json={"path": "/admin"},
            headers={"User-Agent": "Mozilla/5.0 Chrome/120.0"},
        )
        assert admin_res.status_code == 200
        assert admin_res.json()["recorded"] is False

        # Records real public page views
        v1 = client.post(
            "/api/analytics/visit",
            json={"path": "/", "referrer": "https://www.google.com/search?q=easycourts"},
            headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile"},
        )
        v2 = client.post(
            "/api/analytics/visit",
            json={"path": "/excel-filler"},
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/122.0"},
        )
        assert v1.status_code == 200 and v1.json()["recorded"] is True
        assert v2.status_code == 200 and v2.json()["recorded"] is True

        # Traffic summary endpoint is admin-protected
        assert client.get("/api/admin/analytics/traffic").status_code == 401

        login_res = client.post(
            "/api/admin/auth/login",
            json={"username": settings.admin_username, "password": "StrongTestPassword!99"},
        )
        token = login_res.json()["access_token"]
        stats_res = client.get(
            "/api/admin/analytics/traffic?days=7",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert stats_res.status_code == 200
        payload = stats_res.json()
        assert payload["today_views"] >= 2
        assert payload["today_unique_visitors"] >= 1
        paths = {p["path"] for p in payload["top_pages"]}
        assert "/" in paths and "/excel-filler" in paths
        referrers = {r["referrer"] for r in payload["top_referrers"]}
        assert "www.google.com" in referrers or "direct" in referrers
    finally:
        settings.app_env = orig_env
        settings.admin_password = orig_password
        with get_session() as session:
            session.execute(
                delete(PageViewModel).where(PageViewModel.created_at >= started_at)
            )
            session.commit()


def test_push_to_live_script_syncs_and_prunes(tmp_path, monkeypatch):
    import pytest
    from datetime import datetime, timedelta
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from app.orm_models import (
        Base,
        CauseListRecordModel,
        DailyCollectionModel,
        IngestionRunModel,
    )
    from app.services.live_push_service import (
        _IST,
        normalize_pg_url,
        parse_target_date,
        push_dates_to_live,
    )

    with pytest.raises(ValueError, match="Direct TCP"):
        normalize_pg_url("prisma+postgres://accelerate.prisma-data.net/?api_key=abc")
    assert normalize_pg_url("postgres://u:p@db.prisma.io:5432/postgres") == (
        "postgresql+psycopg://u:p@db.prisma.io:5432/postgres"
    )
    assert parse_target_date("12-12-2026") == "2026-12-12"

    db = _setup_clean_test_db(monkeypatch)
    target_engine = db.get_engine()

    # Build an isolated local source DB containing a fresh date + an already-present stale live date
    today_str = datetime.now(_IST).date().strftime("%Y-%m-%d")
    stale_str = (datetime.now(_IST).date() - timedelta(days=10)).strftime("%Y-%m-%d")

    with Session(target_engine) as dst:
        dst.add(DailyCollectionModel(hearing_date=stale_str, is_complete=1))
        dst.add(
            CauseListRecordModel(
                hearing_date=stale_str,
                record_fingerprint="stale-fp-1",
                district="Bengaluru",
                case_number="OLD/1/2026",
            )
        )
        dst.commit()

    src_engine = create_engine(f"sqlite:///{tmp_path / 'local_src.db'}", future=True)
    try:
        Base.metadata.create_all(bind=src_engine)
        with Session(src_engine) as src:
            src.add(
                DailyCollectionModel(
                    hearing_date=today_str,
                    is_complete=1,
                    total_channels_checked=6,
                    successful_channels=6,
                )
            )
            src.add(
                IngestionRunModel(
                    hearing_date=today_str,
                    channel_id="ecourts_cmm",
                    channel_name="eCourts • CMM",
                    district="Bengaluru",
                    status="success",
                    records_extracted=1,
                )
            )
            src.add(
                CauseListRecordModel(
                    hearing_date=today_str,
                    record_fingerprint="fresh-fp-1",
                    district="Bengaluru",
                    court_name="CMM Court Complex, Bangalore",
                    court_hall="ACJM-1",
                    case_number="CC/777/2026",
                    petitioner="State",
                    respondent="Accused",
                    lawyer_name="PP",
                )
            )
            src.commit()

        summary = push_dates_to_live(src_engine, target_engine, [today_str], keep_days=4)
        assert summary["pushed"] == [{"hearing_date": today_str, "records": 1}]
        assert stale_str in summary["pruned_dates"]

        # Re-pushing same date replaces idempotently without duplicates
        summary2 = push_dates_to_live(src_engine, target_engine, [today_str], keep_days=4)
        assert summary2["pushed"] == [{"hearing_date": today_str, "records": 1}]
        assert summary2["live_dates_remaining"] == [{"hearing_date": today_str, "count": 1}]

        with Session(target_engine) as dst:
            stale_rows = dst.execute(
                select(CauseListRecordModel).where(CauseListRecordModel.hearing_date == stale_str)
            ).scalars().all()
            assert stale_rows == []
    finally:
        src_engine.dispose()


def test_admin_live_push_endpoints(monkeypatch):
    from app.config import settings

    _setup_clean_test_db(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "admin_password", "StrongTestPassword!99")
    monkeypatch.setattr(settings, "live_database_url", "")

    assert client.get("/api/admin/live-push/status").status_code == 401
    assert client.post("/api/admin/live-push", json={"hearing_date": "2026-12-11"}).status_code == 401

    login_res = client.post(
        "/api/admin/auth/login",
        json={"username": settings.admin_username, "password": "StrongTestPassword!99"},
    )
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    status_res = client.get("/api/admin/live-push/status", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json() == {"configured": False, "is_production": False}

    missing_res = client.post(
        "/api/admin/live-push",
        json={"hearing_date": "2026-12-11"},
        headers=headers,
    )
    assert missing_res.status_code == 400
    assert "LIVE_DATABASE_URL" in missing_res.json()["detail"]

    monkeypatch.setattr(settings, "app_env", "production")
    prod_res = client.post(
        "/api/admin/live-push",
        json={"hearing_date": "2026-12-11"},
        headers=headers,
    )
    assert prod_res.status_code == 400
    assert "local Admin Console" in prod_res.json()["detail"]


def test_scraper_concurrency_cap_and_polite_delay_defaults(monkeypatch):
    import asyncio
    from app.ecourts import solver

    monkeypatch.delenv("ECOURTS_MAX_CONCURRENT_BOARDS", raising=False)
    monkeypatch.delenv("MAX_CONCURRENT_BOARDS", raising=False)
    assert solver.get_max_concurrent_boards() == 1

    monkeypatch.setenv("ECOURTS_MAX_CONCURRENT_BOARDS", "2")
    assert solver.get_max_concurrent_boards() == 2

    monkeypatch.setenv("ECOURTS_MAX_CONCURRENT_BOARDS", "10")
    assert solver.get_max_concurrent_boards() == 2

    monkeypatch.setenv("ECOURTS_MAX_CONCURRENT_BOARDS", "0")
    assert solver.get_max_concurrent_boards() == 1

    monkeypatch.delenv("REQUEST_MIN_DELAY_SEC", raising=False)
    monkeypatch.delenv("REQUEST_MAX_DELAY_SEC", raising=False)
    monkeypatch.delenv("ECOURTS_MIN_DELAY", raising=False)
    monkeypatch.delenv("ECOURTS_MAX_DELAY", raising=False)

    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(solver.asyncio, "sleep", fake_sleep)
    asyncio.run(solver.polite_delay())
    assert len(slept) == 1
    assert 1.5 <= slept[0] <= 3.5


def test_auto_sync_skips_sundays_and_second_saturdays(monkeypatch):
    from datetime import datetime
    from app.ecourts import auto_sync
    from app.ecourts.storage import IST

    monkeypatch.setattr(auto_sync, "has_causelist_data_for_date", lambda _date: False)

    # Dec 2026: Dec 5 = 1st Sat, Dec 12 = 2nd Sat, Dec 13 = Sun, Dec 14 = Mon
    assert auto_sync.is_court_holiday("05-12-2026") == (False, None)
    assert auto_sync.is_court_holiday("12-12-2026") == (True, "Second Saturday (Court Holiday)")
    assert auto_sync.is_court_holiday("13-12-2026") == (True, "Sunday (Court Holiday)")
    assert auto_sync.is_court_holiday("14-12-2026") == (False, None)
    assert auto_sync.is_court_holiday("19-12-2026") == (False, None)
    assert auto_sync.is_court_holiday("20-12-2026") == (True, "Sunday (Court Holiday)")
    assert auto_sync.is_court_holiday("21-12-2026") == (False, None)

    cfg = {
        "enabled": True,
        "run_time_ist": "17:00",
        "target_day": "tomorrow",
        "run_date": None,
        "last_run_date_ist": None,
    }

    # Friday Dec 11 at 17:05 -> target tomorrow is 2nd Saturday Dec 12 -> skip
    fri_dec11 = datetime(2026, 12, 11, 17, 5, tzinfo=IST)
    assert auto_sync.should_run_auto_sync(cfg, now_ist=fri_dec11) is False

    # Saturday Dec 12 at 17:05 -> target tomorrow is Sunday Dec 13 -> skip
    sat_dec12 = datetime(2026, 12, 12, 17, 5, tzinfo=IST)
    assert auto_sync.should_run_auto_sync(cfg, now_ist=sat_dec12) is False

    # Sunday Dec 13 at 17:05 -> target tomorrow is Monday Dec 14 -> run
    sun_dec13 = datetime(2026, 12, 13, 17, 5, tzinfo=IST)
    assert auto_sync.should_run_auto_sync(cfg, now_ist=sun_dec13) is True

    # compute_next_run_at from Friday Dec 11 17:05 skips Fri(->2nd Sat) and Sat(->Sun) and lands on Sun Dec 13 17:00
    assert auto_sync.compute_next_run_at(cfg, now_ist=fri_dec11) == "2026-12-13T17:00:00+05:30"


def test_manual_auto_sync_moves_sunday_target_to_next_working_date(monkeypatch):
    from datetime import datetime
    from app.ecourts import auto_sync
    from app.ecourts import cause_list_service
    from app.ecourts.storage import IST

    monkeypatch.setattr(
        auto_sync,
        "get_auto_sync_config",
        lambda **_kwargs: {
            "target_day": "custom",
            "target_date": "20-12-2026",
            "complex_key": "all",
        },
    )
    monkeypatch.setattr(
        auto_sync,
        "resolve_next_missing_target_date",
        lambda _date, **_kwargs: ("21-12-2026", []),
    )
    monkeypatch.setattr(
        cause_list_service,
        "register_causelist_sync_job",
        lambda job_id, target_date, complex_key: {
            "job_id": job_id,
            "target_date": target_date,
            "complex_key": complex_key,
        },
    )
    monkeypatch.setattr(auto_sync, "update_auto_sync_run_state", lambda **_kwargs: {})

    job, _ = auto_sync.prepare_auto_sync_job(
        scheduled=False,
        now_ist=datetime(2026, 12, 19, 17, 0, tzinfo=IST),
    )
    assert job["target_date"] == "21-12-2026"


def test_auto_sync_two_sessions_and_db_lookahead(monkeypatch):
    from datetime import datetime
    from app.ecourts import auto_sync
    from app.ecourts.storage import IST

    # Mock DB presence: 14-12-2026 (Mon) already in DB, 15-12-2026 (Tue) missing
    monkeypatch.setattr(
        auto_sync,
        "has_causelist_data_for_date",
        lambda d: d == "14-12-2026",
    )

    resolved, skipped = auto_sync.resolve_next_missing_target_date("13-12-2026", max_working_days=3)
    assert resolved == "15-12-2026"
    assert any("13-12-2026" in s and "Sunday" in s for s in skipped)
    assert any("14-12-2026" in s and "already in DB" in s for s in skipped)

    # If all 3 working days already exist in DB, return None and skip auto-sync
    monkeypatch.setattr(auto_sync, "has_causelist_data_for_date", lambda d: True)
    resolved_none, _ = auto_sync.resolve_next_missing_target_date("14-12-2026", max_working_days=3)
    assert resolved_none is None

    cfg = {
        "enabled": True,
        "run_time_ist": "11:00,17:00",
        "target_day": "tomorrow",
        "run_date": None,
        "last_run_date_ist": None,
    }
    sun_morning = datetime(2026, 12, 13, 11, 5, tzinfo=IST)
    assert auto_sync.should_run_auto_sync(cfg, now_ist=sun_morning) is False  # skipped because DB has all 3 days

    monkeypatch.setattr(auto_sync, "has_causelist_data_for_date", lambda d: False)
    assert auto_sync.should_run_auto_sync(cfg, now_ist=sun_morning) is True

    # After 11:00 session runs, 11:30 shouldn't re-run, but 17:05 should run evening session
    cfg["last_run_date_ist"] = "2026-12-13@11:00"
    assert auto_sync.should_run_auto_sync(cfg, now_ist=datetime(2026, 12, 13, 11, 30, tzinfo=IST)) is False
    assert auto_sync.should_run_auto_sync(cfg, now_ist=datetime(2026, 12, 13, 17, 5, tzinfo=IST)) is True
