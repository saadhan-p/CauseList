# EasyCourts Production Deployment Guide

## 1. Required Production Environment Variables (`backend/.env` & host shell)

Before deploying `EasyCourts`, export `POSTGRES_PASSWORD` for Docker Compose and set these critical production values in `backend/.env`:

```env
APP_ENV=production
LOG_LEVEL=INFO

# PostgreSQL connection (must match POSTGRES_PASSWORD in Docker Compose env)
DATABASE_URL=postgresql://causelist:STRONG_PASSWORD@postgres:5432/causelist

# Protect /admin, DB viewer, channel edits, and fetch/upload triggers
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your-strong-admin-password
AUTH_SECRET=random-64-char-signing-secret
ADMIN_MAX_LOGIN_ATTEMPTS=5
ADMIN_LOGIN_LOCKOUT_SECONDS=900
TRUST_PROXY_HEADERS=true

# Bulk Excel limits
MAX_UPLOAD_MB=25
MAX_BULK_ROWS=500
WEB_CONCURRENCY=1

# Allowed public domain(s)
FRONTEND_URL=https://easycourts.yourdomain.com
CORS_ORIGINS=https://easycourts.yourdomain.com

# Telegram MTProto credentials & channels (backup feed)
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE=+919876543210
TELEGRAM_SESSION_NAME=sessions/karnataka_causelist
TELEGRAM_CHANNELS=https://t.me/bengalurusmallcausescourts
ENABLE_DEMO_DATA=false

# Optional: automated daily Telegram backup collection (IST)
AUTO_FETCH_ENABLED=true
AUTO_FETCH_HOUR=8
AUTO_FETCH_MINUTE=0
```

> **Tip:** Copy your existing authenticated `backend/karnataka_causelist.session` file into the persistent `telegram_sessions` volume (or set `TELEGRAM_SESSION_NAME=sessions/karnataka_causelist`) so Telethon does not need an interactive OTP prompt inside the container.

---

## 2. Deploy with Docker Compose

```bash
# Build and start PostgreSQL + FastAPI backend (runs alembic upgrade head automatically) + Nginx frontend
docker compose up -d --build

# Check container status and health
docker compose ps
docker compose logs -f backend
```

Access EasyCourts:
- **Public Cause List & Bulk Excel**: `http://your-server-ip/`
- **Admin Operations**: `http://your-server-ip/admin` (sign in with `ADMIN_USERNAME` and `ADMIN_PASSWORD`)
- **Health Check**: `http://your-server-ip/health`

---

## 3. PostgreSQL Backup & Restore

### Daily Backup
```bash
docker compose exec -T postgres pg_dump -U causelist -Fc causelist > backup_$(date +%Y%m%d).dump
```

### Restore from Backup
```bash
cat backup_20261204.dump | docker compose exec -T postgres pg_restore -U causelist -d causelist --clean --if-exists
```

---

## 4. Running Without Docker (Bare-Metal / VPS + Systemd)

1. Run database migrations:
   ```bash
   cd backend && ./venv/bin/alembic upgrade head
   ```
2. Start backend with a single worker (`--workers 1` is required so live in-memory sync/bulk job status and the IST auto-sync scheduler stay consistent; all database state lives in a single PostgreSQL database):
   ```bash
   cd backend && ./venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
   ```
3. Build static frontend and serve `frontend/dist/` via Nginx using `frontend/nginx.conf`.

---

## 5. Free Cloud Deployment (Prisma Postgres + Hugging Face Spaces + Vercel)

This split deployment runs completely free with **16 GB RAM** on the backend (avoiding Render Free's 512 MB OOM limits):

1. **Create Prisma Postgres Database (Direct TCP URL)**:
   - Create a Prisma Postgres database and copy the **Direct TCP connection string** (`postgres://...` or `postgresql://...` with `?sslmode=require`), **not** a `prisma+postgres://` Accelerate URL.

2. **Deploy `backend/` on Hugging Face Spaces (Docker SDK — Free 16 GB RAM)**:
   - Create a new **Space** at `https://huggingface.co/new-space`:
     - **SDK**: `Docker` (Blank template)
     - **Hardware**: `CPU basic · 2 vCPU · 16 GB` (Free)
     - **Visibility**: `Public` (required so browser requests from Vercel can reach `/api/*`; admin operations remain protected by `ADMIN_PASSWORD`)
   - Push or upload the contents of `backend/` (including `Dockerfile`, `requirements.txt`, `alembic.ini`, `alembic/`, `app/`, `scripts/`, and `README.md` which already contains `app_port: 8000` in its YAML header). Never upload `.env`, `venv/`, `tmp/`, or `ecourts_data/`.
   - Open **Space Settings → Variables and secrets** and set:
     - **Secrets**: `DATABASE_URL`, `ADMIN_PASSWORD`, `AUTH_SECRET` (plus optional `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_PHONE`)
     - **Variables**: `APP_ENV=production`, `ADMIN_USERNAME=admin`, `TRUST_PROXY_HEADERS=true`, `WEB_CONCURRENCY=1`, `ENABLE_DEMO_DATA=false`, `MAX_UPLOAD_MB=25`, `MAX_BULK_ROWS=500`, `FRONTEND_URL=https://<your-vercel-app>.vercel.app`, `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
   - Once built, verify `https://<your-hf-username>-<space-name>.hf.space/health` returns `{"status":"ok","db_connected":true,...}`.
   - *(Optional keep-awake ping)*: Free Hugging Face Spaces sleep after **48 hours** of zero traffic. Set a free daily `GET` check on `https://<your-hf-username>-<space-name>.hf.space/health` at **4:55 PM IST** via `cron-job.org` so the 5:00 PM IST auto-sync always runs.

3. **Deploy `frontend/` on Vercel (Free)**:
   - Import the repo on Vercel with **Root Directory** = `frontend` (`frontend/vercel.json` handles SPA routing and security headers automatically).
   - Add **Environment Variable**:
     `VITE_API_BASE_URL=https://<your-hf-username>-<space-name>.hf.space` (no trailing slash).
   - Deploy, then confirm `FRONTEND_URL` and `CORS_ORIGINS` on Hugging Face match your live Vercel URL (`https://...vercel.app`).

---

## 6. Daily Local Scrape → Push to Live Prisma Postgres (Avoid Cloud Limits)

If your cloud backend is on a free plan (e.g. Render Free 512 MB RAM + Prisma Postgres 500 MB storage), scrape locally on your Mac and push only the clean finished day to live Prisma Postgres:

1. Add `LIVE_DATABASE_URL="postgres://..."` (your Prisma Postgres Direct TCP URL) inside `backend/.env`.
2. Run **1 command** whenever you want to scrape and publish a day (defaults to `tomorrow` in IST):
   ```bash
   cd backend
   ./scripts/run_daily_sync.sh
   # or pick a specific date:
   ./scripts/run_daily_sync.sh today
   ./scripts/run_daily_sync.sh 2026-12-12
   ```
3. Already scraped locally in the UI and just want to push today + tomorrow to live Prisma without re-scraping?
   ```bash
   cd backend && ./venv/bin/python scripts/push_to_live.py
   ```
   By default `--keep-days 4` trims dates older than 4 days in the live cloud DB while leaving your local Mac PostgreSQL history untouched.
