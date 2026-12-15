"""Auto-push helper to sync local scraped cause lists and enriched cases to Azure Cloud API."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def _load_env_fallback() -> None:
    """Load CLOUD_API_URL and INGEST_API_KEY from backend/.env if not in os.environ."""
    if os.getenv("CLOUD_API_URL") and os.getenv("INGEST_API_KEY"):
        return
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key in {"CLOUD_API_URL", "INGEST_API_KEY"} and not os.getenv(key):
                os.environ[key] = val
    except OSError:
        pass


def _get_cloud_config() -> tuple[str, str] | None:
    _load_env_fallback()
    base_url = os.getenv("CLOUD_API_URL", "").strip().rstrip("/")
    api_key = os.getenv("INGEST_API_KEY", "").strip()
    if not base_url or not api_key:
        logger.debug("Cloud auto-push skipped: CLOUD_API_URL or INGEST_API_KEY not configured")
        return None
    return base_url, api_key


def push_causelist_rows(rows: list[dict[str, Any]], chunk_size: int = 400) -> dict[str, Any]:
    """Push cause list rows to Azure in chunks, replacing scope on the first chunk."""
    if not rows:
        return {"pushed": 0, "skipped": True}
    cfg = _get_cloud_config()
    if not cfg:
        return {"pushed": 0, "skipped": True}

    base_url, api_key = cfg
    endpoint = f"{base_url}/api/admin/ingest"
    headers = {"X-Ingest-Key": api_key, "Content-Type": "application/json"}
    total_pushed = 0

    try:
        with httpx.Client(timeout=60.0) as client:
            for idx in range(0, len(rows), chunk_size):
                chunk = rows[idx : idx + chunk_size]
                payload = {
                    "replace_causelist_scope": idx == 0,
                    "causelist_rows": chunk,
                    "case_records": [],
                }
                resp = client.post(endpoint, json=payload, headers=headers)
                resp.raise_for_status()
                total_pushed += len(chunk)
        logger.info("Cloud auto-push: pushed %d causelist rows to %s", total_pushed, base_url)
        return {"pushed": total_pushed, "skipped": False}
    except Exception as exc:
        logger.warning("Cloud auto-push failed for causelist rows: %s", exc)
        return {"pushed": total_pushed, "error": str(exc)}


def push_case_records(records: list[dict[str, Any]], chunk_size: int = 200) -> dict[str, Any]:
    """Push enriched case records to Azure in chunks."""
    if not records:
        return {"pushed": 0, "skipped": True}
    cfg = _get_cloud_config()
    if not cfg:
        return {"pushed": 0, "skipped": True}

    base_url, api_key = cfg
    endpoint = f"{base_url}/api/admin/ingest"
    headers = {"X-Ingest-Key": api_key, "Content-Type": "application/json"}
    total_pushed = 0

    try:
        with httpx.Client(timeout=60.0) as client:
            for idx in range(0, len(records), chunk_size):
                chunk = records[idx : idx + chunk_size]
                payload = {
                    "replace_causelist_scope": False,
                    "causelist_rows": [],
                    "case_records": chunk,
                }
                resp = client.post(endpoint, json=payload, headers=headers)
                resp.raise_for_status()
                total_pushed += len(chunk)
        logger.info("Cloud auto-push: pushed %d case records to %s", total_pushed, base_url)
        return {"pushed": total_pushed, "skipped": False}
    except Exception as exc:
        logger.warning("Cloud auto-push failed for case records: %s", exc)
        return {"pushed": total_pushed, "error": str(exc)}
