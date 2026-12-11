#!/usr/bin/env bash
set -euo pipefail

# One-command daily pipeline: scrape tomorrow's Bengaluru eCourts cause lists locally,
# push clean deduplicated records to live Prisma Postgres, and prune old cloud dates.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$BACKEND_DIR"

TARGET_ARG="${1:-tomorrow}"
exec ./venv/bin/python scripts/push_to_live.py --scrape --date "$TARGET_ARG" --keep-days 4
