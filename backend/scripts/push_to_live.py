"""Scrape cause lists locally (optional) and push clean daily rosters to the live PostgreSQL DB.

Usage examples:
  # Push already-fetched today & tomorrow dates to LIVE_DATABASE_URL (set in backend/.env):
  ./venv/bin/python scripts/push_to_live.py

  # Scrape tomorrow's (or today's) cause list locally, then push it to live Prisma Postgres:
  ./venv/bin/python scripts/push_to_live.py --scrape --date tomorrow

  # Push a specific date and keep only the last 4 days in live Prisma:
  ./venv/bin/python scripts/push_to_live.py --date 2026-12-11 --keep-days 4
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv
from sqlalchemy import create_engine

from app.config import settings
from app.db import get_engine, init_db
from app.services.live_push_service import (
    _IST,
    normalize_pg_url,
    parse_target_date,
    push_dates_to_live,
    resolve_local_dates_to_push,
)

load_dotenv(BACKEND_DIR / ".env")


async def _scrape_locally(dates: list[str], *, complex_key: str, full_scan: bool) -> None:
    from app.services.causelist_service import causelist_service

    init_db()
    for target_date in dates:
        print(f"[local-scrape] Fetching Bengaluru eCourts + backup for {target_date} ...")
        res = await causelist_service.fetch_for_date(
            hearing_date=target_date,
            use_demo_if_unconfigured=False,
            source="ecourts",
            complex_key=complex_key,
            full_scan=full_scan,
            resume=True,
        )
        print(
            f"[local-scrape] Done {target_date}: {res.records_extracted} cases across {res.documents_downloaded} boards"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape locally (optional) and push clean daily cause list data directly to live PostgreSQL."
    )
    parser.add_argument(
        "--date",
        action="append",
        dest="dates",
        default=[],
        help="Date to scrape/push (today, tomorrow, YYYY-MM-DD, or DD-MM-YYYY). Repeat for multiple.",
    )
    parser.add_argument(
        "--all-local",
        action="store_true",
        help="Push all saved dates currently in your local PostgreSQL DB.",
    )
    parser.add_argument(
        "--scrape",
        action="store_true",
        help="Run local eCourts scraper first before pushing to live DB.",
    )
    parser.add_argument(
        "--complex",
        default="all",
        help="Court complex scope when --scrape is set (default: all).",
    )
    parser.add_argument(
        "--full-scan",
        action="store_true",
        help="Probe all court benches instead of active boards when --scrape is set.",
    )
    parser.add_argument(
        "--keep-days",
        type=int,
        default=4,
        help="Delete live dates older than N days to save cloud DB space (default: 4, 0 disables).",
    )
    parser.add_argument(
        "--live-url",
        default="",
        help="Live Prisma/PostgreSQL URL (defaults to LIVE_DATABASE_URL env var in backend/.env).",
    )
    args = parser.parse_args()

    live_url_raw = args.live_url or settings.live_database_url or os.getenv("LIVE_DATABASE_URL", "")
    target_url = normalize_pg_url(live_url_raw)
    source_url = settings.resolved_database_url
    if target_url == source_url:
        raise ValueError("LIVE_DATABASE_URL matches local DATABASE_URL; refusing to sync DB to itself.")

    init_db()
    source_engine = get_engine()

    if args.scrape:
        if args.dates:
            scrape_dates = [parse_target_date(d) for d in args.dates]
        else:
            now_ist = datetime.now(_IST)
            default_day = "tomorrow" if now_ist.hour >= 16 else "today"
            scrape_dates = [parse_target_date(default_day)]
        asyncio.run(
            _scrape_locally(scrape_dates, complex_key=args.complex, full_scan=args.full_scan)
        )
        dates_to_push = scrape_dates
    else:
        dates_to_push = resolve_local_dates_to_push(
            source_engine, args.dates, all_local=args.all_local
        )

    if not dates_to_push:
        print("No local dates found to push. Fetch a date locally or pass --scrape.")
        return

    print(f"[push-to-live] Pushing {dates_to_push} -> live PostgreSQL (keep_days={args.keep_days}) ...")
    target_engine = create_engine(target_url, pool_pre_ping=True, future=True)
    try:
        summary = push_dates_to_live(
            source_engine,
            target_engine,
            dates_to_push,
            keep_days=max(0, args.keep_days),
        )
    finally:
        target_engine.dispose()

    print("[push-to-live] Completed:", summary)


if __name__ == "__main__":
    main()
