from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app
from app.models import CauseListRecord, SourceReference
from app.parser.excel_parser import parse_excel_causelist
from app.parser.normalizer import deduplicate_records, detect_court_hall, detect_hearing_date, parse_text_causelist

client = TestClient(app)


def test_health_and_districts():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    districts = client.get("/api/districts")
    assert districts.status_code == 200
    assert "Bengaluru" in districts.json()
    assert "Mysuru" in districts.json()


def test_normalizer_and_dedup():
    assert detect_court_hall("Hon'ble Court Hall No: SCCH-13") == "SCCH-13"
    assert detect_court_hall("Court Hall 4") == "CH-4"
    assert detect_hearing_date("Cause List for 28 November 2026") == "2026-11-28"
    assert detect_hearing_date("Date: 28/11/2026") == "2026-11-28"

    raw = """
    District: Bangalore
    Court: Chief Judge Court of Small Causes
    Court Hall: SCCH-13
    Case No: SC/123/2026
    Petitioner: Alpha Corp
    Respondent: Beta Ltd
    Advocate: Adv. Ramesh Rao
    Stage: Hearing
    """
    recs = parse_text_causelist(raw, "2026-11-28", "chan_a", "101")
    assert len(recs) == 1
    assert recs[0].district == "Bengaluru"
    assert recs[0].court_hall == "SCCH-13"
    assert recs[0].lawyer_name == "Ramesh Rao"

    dup = CauseListRecord(
        hearing_date="2026-11-28",
        district="Bengaluru",
        court_name="Chief Judge Court of Small Causes",
        court_hall="SCCH-13",
        case_number="SC/123/2026",
        telegram_channel="chan_b",
        source_message_id="202",
        source_references=[SourceReference(telegram_channel="chan_b", source_message_id="202")],
    )
    merged = deduplicate_records([recs[0], dup])
    assert len(merged) == 1
    assert len(merged[0].source_references) == 2


def test_csv_parser(tmp_path: Path):
    csv_file = tmp_path / "list.csv"
    csv_file.write_text(
        "Case Number,Court Hall,District,Petitioner,Respondent,Advocate,Stage\n"
        "OS/45/2026,CCH-12,Bengaluru,Ravi,Kiran,Suresh Kumar,Evidence\n",
        encoding="utf-8",
    )
    recs = parse_excel_causelist(csv_file, "2026-11-28", "chan_csv", "501")
    assert len(recs) == 1
    assert recs[0].case_number == "OS/45/2026"
    assert recs[0].court_hall == "CCH-12"


def test_fetch_search_reports_and_exports(monkeypatch, tmp_path: Path):
    import os
    from sqlalchemy import text
    from app import db
    from app.config import settings
    from app.ecourts import storage
    from app.orm_models import Base
    from app.orm_models import (
        CauseListRecordModel,
        DailyCollectionModel,
        EcourtsCauselistEntryModel,
        EcourtsSyncBoardModel,
    )
    from app.services.causelist_service import causelist_service
    from app.telegram.channel_registry import channel_registry

    test_db_url = os.getenv(
        "TEST_DATABASE_URL",
        "postgresql://saadhan@localhost:5432/causelist_test",
    )
    monkeypatch.setattr(settings, "database_url", test_db_url)
    monkeypatch.setattr(settings, "telegram_api_id", "")
    monkeypatch.setattr(settings, "telegram_api_hash", "")
    monkeypatch.setattr(settings, "admin_password", "")
    monkeypatch.setattr(storage, "CAUSELIST_DIR", tmp_path)
    causelist_service._cache.clear()
    channel_registry._seeded_urls.clear()

    db.init_db()
    with db.get_engine().begin() as conn:
        for tbl in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"TRUNCATE TABLE {tbl.name} RESTART IDENTITY CASCADE"))

    sunday_fetch = client.post(
        "/api/causelist/fetch",
        json={"hearing_date": "2026-12-20"},
    )
    assert sunday_fetch.status_code == 422
    assert "Sunday (Court Holiday)" in sunday_fetch.json()["detail"]

    sunday_start = client.post(
        "/api/causelist/fetch/start",
        json={"hearing_date": "2026-12-20"},
    )
    assert sunday_start.status_code == 422
    sunday_import = client.post(
        "/api/ecourts/import-cached",
        json={"hearing_date": "2026-12-20"},
    )
    assert sunday_import.status_code == 422
    sunday_retry = client.post(
        "/api/ecourts/retry-failed",
        json={"hearing_date": "2026-12-20"},
    )
    assert sunday_retry.status_code == 422

    fetch_resp = client.post("/api/causelist/fetch", json={"hearing_date": "2026-11-28"})
    assert fetch_resp.status_code == 200
    data = fetch_resp.json()
    assert data["records_extracted"] >= 1
    assert data["empty_channels"] >= 1

    search_resp = client.get("/api/causelist/search", params={"hearing_date": "2026-11-28", "lawyer_name": "Suresh"})
    assert search_resp.status_code == 200
    assert len(search_resp.json()) >= 1

    hall_resp = client.get("/api/causelist/search", params={"hearing_date": "2026-11-28", "court_hall": "SCCH13"})
    assert hall_resp.status_code == 200
    assert len(hall_resp.json()) >= 1

    summary_resp = client.get("/api/causelist/summary", params={"hearing_date": "2026-11-28"})
    assert summary_resp.status_code == 200
    assert summary_resp.json()["total_records"] == data["records_extracted"]

    lawyers_resp = client.get("/api/reports/lawyers", params={"hearing_date": "2026-11-28"})
    assert lawyers_resp.status_code == 200
    assert len(lawyers_resp.json()) >= 1

    halls_resp = client.get("/api/reports/court-halls", params={"hearing_date": "2026-11-28"})
    assert halls_resp.status_code == 200
    assert len(halls_resp.json()) >= 1

    pdf_resp = client.post("/api/export/pdf", json={"hearing_date": "2026-11-28"})
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"

    xlsx_resp = client.post("/api/export/excel", json={"hearing_date": "2026-11-28"})
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp.headers["content-type"]

    # Verify idempotent upsert preserves record IDs across re-fetches
    first_ids = [
        r["id"]
        for r in client.get("/api/admin/db/table", params={"table_name": "causelist_records", "page_size": 50}).json()["rows"]
    ]
    second_fetch = client.post("/api/causelist/fetch", json={"hearing_date": "2026-11-28"})
    assert second_fetch.status_code == 200
    second_ids = [
        r["id"]
        for r in client.get("/api/admin/db/table", params={"table_name": "causelist_records", "page_size": 50}).json()["rows"]
    ]
    assert first_ids == second_ids

    # Verify DB-persisted channels + audit logs + DB maintenance
    add_ch = client.post(
        "/api/channels",
        json={"name": "Test District Channel", "username_or_link": "@test_district_ka", "district": "Mysuru"},
    )
    assert add_ch.status_code == 200
    ch_id = add_ch.json()["id"]
    assert any(c["id"] == ch_id for c in client.get("/api/channels").json())

    stats_resp = client.get("/api/admin/db/stats")
    assert stats_resp.status_code == 200
    assert stats_resp.json()["dialect"] == "postgresql"
    assert any(t["name"] == "channels" and t["row_count"] >= 1 for t in stats_resp.json()["tables"])

    compact_resp = client.post("/api/admin/db/compact")
    assert compact_resp.status_code == 200

    audit_resp = client.get("/api/admin/audit-logs")
    assert audit_resp.status_code == 200
    assert len(audit_resp.json()) >= 2

    del_ch = client.delete(f"/api/channels/{ch_id}")
    assert del_ch.status_code == 200

    # Verify delete single day and purge old days
    client.post("/api/causelist/fetch", json={"hearing_date": "2020-01-01"})
    client.post("/api/causelist/fetch", json={"hearing_date": "2020-01-02"})
    assert "2020-01-01" in client.get("/api/causelist/dates").json()
    assert "2020-01-02" in client.get("/api/causelist/dates").json()

    del_day = client.delete("/api/admin/days/2020-01-01")
    assert del_day.status_code == 200
    assert del_day.json()["deleted_records"] >= 1
    assert "2020-01-01" not in client.get("/api/causelist/dates").json()

    hearing_date = "2026-12-20"
    ecourts_date = "20-12-2026"
    with db.get_session() as session:
        session.add(DailyCollectionModel(hearing_date=hearing_date))
        session.add(
            CauseListRecordModel(
                hearing_date=hearing_date,
                record_fingerprint="sunday-delete-test",
            )
        )
        session.add(
            EcourtsCauselistEntryModel(
                causelist_date=ecourts_date,
                complex_key="cmm",
                synced_at="test",
            )
        )
        session.add(
            EcourtsSyncBoardModel(
                causelist_date=ecourts_date,
                complex_key="cmm",
                est_code="",
                court_no="1",
                list_type="CRIMINAL",
                status="done",
                updated_at="test",
            )
        )

    snapshot_dir = tmp_path / ecourts_date
    snapshot_dir.mkdir()
    (snapshot_dir / "cmm.json").write_text("[]", encoding="utf-8")
    del_sunday = client.delete(f"/api/admin/days/{hearing_date}")
    assert del_sunday.status_code == 200
    assert del_sunday.json()["deleted_records"] == 1
    assert del_sunday.json()["deleted_ecourts_records"] == 1
    assert del_sunday.json()["deleted_sync_boards"] == 1
    assert del_sunday.json()["deleted_snapshots"] == 1
    assert not snapshot_dir.exists()

    purge_resp = client.post("/api/admin/days/purge", params={"keep_days": 3})
    assert purge_resp.status_code == 200
    assert "2020-01-02" in purge_resp.json()["deleted_dates"]
    assert "2020-01-02" not in client.get("/api/causelist/dates").json()

    # Verify background fetch job start & status polling
    start_resp = client.post("/api/causelist/fetch/start", json={"hearing_date": "2026-11-28"})
    assert start_resp.status_code == 200
    job_id = start_resp.json()["job_id"]
    import time
    job_status = None
    for _ in range(40):
        st = client.get(f"/api/causelist/fetch/status/{job_id}")
        assert st.status_code == 200
        job_status = st.json()
        if job_status["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)
    assert job_status is not None
    assert job_status["status"] == "completed"
    assert job_status["percent"] == 100
    assert job_status["result"]["records_extracted"] >= 1

    # Verify security headers & DB health probe
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["db_connected"] is True
    assert health_resp.headers.get("x-content-type-options") == "nosniff"
    assert health_resp.headers.get("x-frame-options") == "DENY"

    # Verify admin authentication when ADMIN_USERNAME / ADMIN_PASSWORD are configured
    monkeypatch.setattr(settings, "admin_username", "courtadmin")
    monkeypatch.setattr(settings, "admin_password", "super-secret-pass")
    monkeypatch.setattr(settings, "auth_secret", "super-secret-signing-key")
    auth_status_data = client.get("/api/admin/auth/status").json()
    assert auth_status_data["auth_required"] is True
    assert auth_status_data["authenticated"] is False
    assert auth_status_data["locked"] is False
    assert client.get("/api/admin/db/stats").status_code == 401
    assert client.post("/api/causelist/fetch", json={"hearing_date": "2026-11-28"}).status_code == 401
    # Public search stays accessible without admin token
    assert client.get("/api/causelist/search", params={"hearing_date": "2026-11-28"}).status_code == 200

    bad_user_login = client.post(
        "/api/admin/auth/login", json={"username": "wronguser", "password": "super-secret-pass"}
    )
    assert bad_user_login.status_code == 401

    bad_login = client.post(
        "/api/admin/auth/login", json={"username": "courtadmin", "password": "wrong"}
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/admin/auth/login", json={"username": "courtadmin", "password": "super-secret-pass"}
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    assert client.get(
        "/api/admin/db/stats", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 200

    # Verify wrong-password lockout limit blocks brute-force retries with HTTP 429
    monkeypatch.setattr(settings, "admin_max_login_attempts", 2)
    monkeypatch.setattr(settings, "admin_login_lockout_seconds", 120)
    r1 = client.post("/api/admin/auth/login", json={"username": "courtadmin", "password": "wrong1"})
    assert r1.status_code == 401
    r2 = client.post("/api/admin/auth/login", json={"username": "courtadmin", "password": "wrong2"})
    assert r2.status_code == 429
    assert int(r2.headers.get("retry-after", "0")) > 0
    blocked = client.post("/api/admin/auth/login", json={"username": "courtadmin", "password": "super-secret-pass"})
    assert blocked.status_code == 429
    locked_status = client.get("/api/admin/auth/status").json()
    assert locked_status["locked"] is True
    assert locked_status["remaining_attempts"] == 0

    # Verify Process Memo PDF generation (multi-page)
    memo_resp = client.post(
        "/api/export/process-memo",
        json={
            "lawyer_name": "Rajendra Prasad N C",
            "hearing_date": "2026-12-05",
            "items": [
                {
                    "court_hall_number": "11",
                    "case_prefix": "CC",
                    "case_number_part": "17315",
                    "case_year": "2024",
                    "petitioner": "International Asset Reconstruction Company Pvt Ltd.",
                    "respondent": "P. Kannan",
                    "process_type": "NBW",
                    "process_fee": "₹2",
                    "party_witness": "",
                    "memo_date": "04/12/2026",
                },
                {
                    "court_hall_number": "12",
                    "case_prefix": "CC",
                    "case_number_part": "13271",
                    "case_year": "2025",
                    "petitioner": "Alpha Corp",
                    "respondent": "Beta Ltd",
                    "process_type": "SUMMONS",
                    "process_fee": "₹3",
                    "party_witness": "Beta Ltd",
                    "memo_date": "04/12/2026",
                },
            ],
        },
    )
    assert memo_resp.status_code == 200
    assert memo_resp.headers["content-type"] == "application/pdf"
    import pymupdf
    memo_doc = pymupdf.open(stream=memo_resp.content, filetype="pdf")
    assert len(memo_doc) == 2
    p1_text = memo_doc[0].get_text().replace("\xa0", " ").replace("\xad", "-")
    p2_text = memo_doc[1].get_text().replace("\xa0", " ").replace("\xad", "-")
    assert len(memo_doc[0].get_images()) == 0
    assert len(memo_doc[1].get_images()) == 0
    assert "SCCH-11" in p1_text
    assert "& ACJM" not in p1_text
    assert "₹2" in p1_text
    assert "Advocate for Complainant" in p1_text
    assert "Raj" not in p1_text
    assert "SCCH-12" in p2_text
    assert "₹3" in p2_text

    acjm_resp = client.post(
        "/api/export/process-memo",
        json={
            "hearing_date": "2026-12-05",
            "items": [
                {
                    "court_hall_number": "ACJM-26",
                    "case_prefix": "CC",
                    "case_number_part": "13271",
                    "case_year": "2025",
                }
            ],
        },
    )
    assert acjm_resp.status_code == 200
    acjm_doc = pymupdf.open(stream=acjm_resp.content, filetype="pdf")
    acjm_text = acjm_doc[0].get_text().replace("\xa0", " ").replace("\xad", "-")
    assert "ACJM-26" in acjm_text
    assert "SCCH-" not in acjm_text

    preview_resp = client.post(
        "/api/export/process-memo/preview",
        json={
            "lawyer_name": "Rajendra Prasad N C",
            "hearing_date": "2026-12-05",
            "items": [
                {
                    "court_hall_number": "12",
                    "case_prefix": "CC",
                    "case_number_part": "13271",
                    "case_year": "2025",
                    "petitioner": "Alpha Corp",
                    "respondent": "Beta Ltd",
                    "process_type": "NBW",
                    "process_fee": "₹2",
                    "party_witness": "",
                    "memo_date": "05/12/2026",
                }
            ],
        },
    )
    assert preview_resp.status_code == 200
    preview_data = preview_resp.json()
    assert preview_data["total_pages"] == 1
    assert preview_data["rendered_pages"] == 1
    assert preview_data["preview_pages"][0].startswith("data:image/png;base64,")
