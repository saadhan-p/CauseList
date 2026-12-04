# Production Deployment Guide

## 1. Required Production Environment Variables (`backend/.env`)

Before deploying, set these critical production values in `backend/.env`:

```env
APP_ENV=production
LOG_LEVEL=INFO

# PostgreSQL connection
DATABASE_URL=postgresql://causelist:STRONG_PASSWORD@postgres:5432/causelist

# Protect /admin, DB viewer, channel edits, and fetch/upload triggers
ADMIN_PASSWORD=your-strong-admin-password
AUTH_SECRET=random-64-char-signing-secret

# Allowed public domain(s)
FRONTEND_URL=https://causelist.yourdomain.com
CORS_ORIGINS=https://causelist.yourdomain.com

# Telegram MTProto credentials & channels
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE=+919876543210
TELEGRAM_SESSION_NAME=sessions/karnataka_causelist
TELEGRAM_CHANNELS=https://t.me/bengalurusmallcausescourts
ENABLE_DEMO_DATA=false

# Optional: automated daily 8:00 AM IST collection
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

Access the application:
- **Public Cause List**: `http://your-server-ip/`
- **Admin Operations**: `http://your-server-ip/admin` (sign in with `ADMIN_PASSWORD`)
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
2. Start backend with multiple workers:
   ```bash
   cd backend && ./venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
   ```
3. Build static frontend and serve `frontend/dist/` via Nginx using `frontend/nginx.conf`.
