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
    from app import db
    from app.config import settings
    from app.services.causelist_service import causelist_service
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test_causelist.db")
    monkeypatch.setattr(settings, "telegram_api_id", "")
    monkeypatch.setattr(settings, "telegram_api_hash", "")
    causelist_service._cache.clear()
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

