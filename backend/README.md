---
title: EasyCourts API
emoji: 🏛️
colorFrom: red
colorTo: slate
sdk: docker
app_port: 8000
pinned: false
---

# EasyCourts Backend API

FastAPI backend for **EasyCourts** (Karnataka Judiciary cause list aggregator, Bengaluru eCourts scraper, Process Memo PDF engine, Bulk Excel case lookup, and traffic analytics).

## Hugging Face Spaces Configuration

When deploying this `backend/` folder to a **Docker** Space on Hugging Face:
- Set visibility to **Public** so browser clients on Vercel can call `/api/*`.
- Admin operations remain protected via `ADMIN_PASSWORD` + brute-force lockout (`require_admin`).
- Add these **Secrets & Variables** under **Space Settings → Variables and secrets**:
  - `APP_ENV=production`
  - `DATABASE_URL` (Direct TCP `postgres://...` or `postgresql://...` connection string with `?sslmode=require`)
  - `ADMIN_USERNAME=admin`
  - `ADMIN_PASSWORD=<strong-password>`
  - `AUTH_SECRET=<long-random-hex-secret>`
  - `FRONTEND_URL=https://<your-vercel-app>.vercel.app`
  - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
  - `TRUST_PROXY_HEADERS=true`
  - `WEB_CONCURRENCY=1`
  - `ENABLE_DEMO_DATA=false`
