# Karnataka Judiciary Cause List

Aggregates, normalizes, deduplicates, stores, and searches Karnataka court cause lists published on configured Telegram channels.

## Features

- **Multi-format Telegram Collection (`backend/app/telegram/collector.py`)**:
  - Public and private Telegram channels via **Telethon** (MTProto).
  - Supports direct **PDF**, **Excel/CSV**, **Image (OCR)**, and **Text/HTML** posts.
  - Automatically clicks **inline keyboard court-hall buttons** (e.g. `SCCH01`–`SCCH26`) and fetches linked `judiciary.karnataka.gov.in` cause-list pages/PDFs.
  - Distinguishes **with records**, **genuinely empty**, **failed**, and **unconfigured** channels so incomplete daily lists are never silently shown as complete.
- **Parsing, Normalization & Deduplication (`backend/app/parser/`)**:
  - Extracts hearing date, district, court name, court hall, judge name, case number, petitioner, respondent, advocate name, and stage.
  - Deduplicates reposted cases across channels while preserving all `telegram_channel` and `source_message_id` references.
- **PostgreSQL Persistence & Alembic Migrations (`backend/app/db.py`, `backend/app/orm_models.py`)**:
  - Persists configured channels, daily collections, per-channel ingestion runs, fingerprinted case records, and audit logs in PostgreSQL via SQLAlchemy 2.x and Alembic.
- **Search, Reports & Exports**:
  - Filter by **Hearing Date**, **Lawyer / Advocate** (dot/space-insensitive), **Court Hall** (`SCCH12`, `SCCH-12`, `SCCH01`, etc.), **District**, **Court Name**, and free-text query.
  - Column sorting in the UI and `sort_by` / `sort_order` in the API.
  - **Lawyer-wise** and **Court-Hall-wise** reports.
  - **PDF** (ReportLab) and **Excel** (openpyxl) exports of complete or filtered results.

## Project Structure

```text
CauseList/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── orm_models.py
│   │   ├── models.py
│   │   ├── telegram/
│   │   │   ├── client.py
│   │   │   ├── channel_registry.py
│   │   │   └── collector.py
│   │   ├── parser/
│   │   │   ├── normalizer.py
│   │   │   ├── pdf_parser.py
│   │   │   ├── excel_parser.py
│   │   │   └── image_parser.py
│   │   ├── services/
│   │   │   ├── causelist_service.py
│   │   │   ├── search_service.py
│   │   │   ├── report_service.py
│   │   │   └── demo_data.py
│   │   ├── exporters/
│   │   │   ├── pdf_exporter.py
│   │   │   └── excel_exporter.py
│   │   └── routes/
│   │       ├── admin.py
│   │       ├── channels.py
│   │       ├── causelist.py
│   │       └── reports.py
│   ├── alembic/
│   ├── alembic.ini
│   ├── scripts/
│   │   ├── telegram_login.py
│   │   └── inspect_channel.py
│   ├── tests/
│   │   └── test_api_and_parsers.py
│   ├── requirements.txt
│   ├── .env.example
│   └── .env
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── types/
│   │   └── App.tsx
│   └── package.json
├── .gitignore
└── README.md
```

## Quick Start

### 1. Backend Setup

```bash
cd backend
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Configure `backend/.env` (see `backend/.env.example`):

```env
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE=+919876543210
TELEGRAM_SESSION_NAME=karnataka_causelist
FRONTEND_URL=http://localhost:5173
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/causelist
TELEGRAM_CHANNELS=@channel1,https://t.me/bengalurusmallcausescourts
ENABLE_DEMO_DATA=false
```

Run PostgreSQL migrations:

```bash
./venv/bin/alembic upgrade head
```

Complete the one-time Telethon OTP login:

```bash
./venv/bin/python -m scripts.telegram_login
```

Start the API server:

```bash
./venv/bin/uvicorn app.main:app --reload --port 8000
```

API documentation: http://localhost:8000/docs

### 2. Frontend Setup

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## Useful Commands

- **Inspect a Telegram channel's latest posts & buttons**:
  ```bash
  cd backend
  ./venv/bin/python -m scripts.inspect_channel https://t.me/bengalurusmallcausescourts
  ```
- **Run backend tests**:
  
  ```bash
  cd backend
  ./venv/bin/python -m pytest -v
  ```
- **Typecheck & build frontend**:
  
  ```bash
  cd frontend
  npx tsc --noEmit && npm run build
  ```

## Key API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Backend and Telegram configuration status |
| `GET` | `/api/channels` | List configured Telegram channels |
| `POST` | `/api/channels` | Add a Telegram channel |
| `DELETE` | `/api/channels/{channel_id}` | Remove a Telegram channel |
| `GET` | `/api/districts` | List Karnataka districts |
| `POST` | `/api/causelist/fetch` | Fetch and persist cause lists for a date |
| `POST` | `/api/causelist/upload` | Manually upload PDF, Excel, CSV, or image |
| `GET` | `/api/causelist/dates` | List dates saved in PostgreSQL DB |
| `GET` | `/api/causelist/collection` | Load saved collection for a date |
| `GET` | `/api/causelist/search` | Filter and sort cases |
| `GET` | `/api/causelist/summary` | Daily totals and channel status |
| `GET` | `/api/reports/lawyers` | Lawyer-wise grouped report |
| `GET` | `/api/reports/court-halls` | Court-hall-wise grouped report |
| `POST` | `/api/export/pdf` | Export complete or filtered PDF |
| `POST` | `/api/export/excel` | Export complete or filtered Excel |
