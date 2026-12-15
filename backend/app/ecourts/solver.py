"""CAPTCHA solver singleton, retry backoff, and request pacing helpers for eCourts."""

from __future__ import annotations

import asyncio
import logging
import os
import random
import threading
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx
from bharat_courts.captcha.base import CaptchaSolver
from bharat_courts.captcha.ocr import OCRCaptchaSolver
from bharat_courts.captcha.onnx import ONNXCaptchaSolver
from bharat_courts.districtcourts.parser import CaptchaError, ServerError

logger = logging.getLogger(__name__)

_solver_lock = threading.Lock()
_solver_instance: CaptchaSolver | None = None
_T = TypeVar("_T")


def get_captcha_solver() -> CaptchaSolver:
    """Return a single shared OCRCaptchaSolver (ddddocr) instance per process."""
    global _solver_instance
    if _solver_instance is None:
        with _solver_lock:
            if _solver_instance is None:
                try:
                    _solver_instance = OCRCaptchaSolver()
                except ImportError:
                    logger.warning(
                        "ddddocr not installed in current environment; falling back to ONNXCaptchaSolver."
                    )
                    _solver_instance = ONNXCaptchaSolver()
    return _solver_instance


def _read_delay_env(primary: str, fallbacks: tuple[str, ...], default: float) -> float:
    for key in (primary, *fallbacks):
        raw = os.getenv(key)
        if raw is not None and raw.strip():
            try:
                return float(raw)
            except ValueError:
                continue
    return default


def get_max_concurrent_boards(default: int = 1) -> int:
    """Return court-board concurrency strictly capped between 1 and 2."""
    raw = os.getenv("ECOURTS_MAX_CONCURRENT_BOARDS", "").strip() or os.getenv("MAX_CONCURRENT_BOARDS", "").strip()
    if raw:
        try:
            value = int(raw)
        except ValueError:
            value = default
    else:
        value = default
    return max(1, min(value, 2))


async def polite_delay(min_seconds: float | None = None, max_seconds: float | None = None) -> None:
    """Sleep briefly between requests to stay gentle on services.ecourts.gov.in."""
    low = (
        float(min_seconds)
        if min_seconds is not None
        else _read_delay_env("REQUEST_MIN_DELAY_SEC", ("ECOURTS_MIN_DELAY", "ECOUTS_MIN_DELAY"), 1.5)
    )
    high = (
        float(max_seconds)
        if max_seconds is not None
        else _read_delay_env("REQUEST_MAX_DELAY_SEC", ("ECOURTS_MAX_DELAY", "ECOUTS_MAX_DELAY"), 3.5)
    )
    high = max(high, low)
    if high > 0:
        await asyncio.sleep(random.uniform(low, high))


async def call_with_retry(
    coro_factory: Callable[[], Awaitable[_T]],
    retries: int | None = None,
    base_delay: float = 2.5,
) -> _T:
    """Retry transient eCourts, HTTP, or CAPTCHA errors with linear backoff."""
    max_attempts = retries if retries is not None else int(os.getenv("MAX_RETRIES", "3"))
    max_attempts = max(max_attempts, 1)
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return await coro_factory()
        except (CaptchaError, ServerError, httpx.HTTPError) as exc:
            last_exc = exc
            logger.warning("Attempt %d/%d failed: %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                await asyncio.sleep(base_delay * attempt)
    assert last_exc is not None
    raise last_exc
