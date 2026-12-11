import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime
import logging
from zoneinfo import ZoneInfo
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from app.config import settings
from app.db import check_db_health, get_engine, init_db
from app.ecourts.routes import router as ecourts_router
from app.ecourts.storage import init_db as init_ecourts_db
from app.routes.admin import router as admin_router
from app.routes.analytics import router as analytics_router
from app.routes.causelist import router as causelist_router
from app.routes.channels import router as channels_router
from app.routes.reports import router as reports_router
from app.services.causelist_service import causelist_service

logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("causelist.api")

_IST = ZoneInfo("Asia/Kolkata")


async def _daily_auto_fetch_loop() -> None:
    """Optional background daily fetch at configured IST hour/minute."""
    last_run_date = ""
    logger.info(
        "Daily auto-fetch scheduler enabled for %02d:%02d IST",
        settings.auto_fetch_hour,
        settings.auto_fetch_minute,
    )
    while True:
        try:
            now_ist = datetime.now(_IST)
            today_str = now_ist.strftime("%Y-%m-%d")
            if (
                now_ist.hour == settings.auto_fetch_hour
                and now_ist.minute == settings.auto_fetch_minute
                and last_run_date != today_str
            ):
                last_run_date = today_str
                logger.info("Running scheduled auto-fetch for %s", today_str)
                await causelist_service.fetch_for_date(hearing_date=today_str)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Scheduled auto-fetch failed")
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    init_ecourts_db()
    if settings.is_production and not settings.admin_auth_enabled:
        logger.warning(
            "APP_ENV=production is set without ADMIN_PASSWORD — admin endpoints are unprotected!"
        )
    scheduler_task: asyncio.Task | None = None
    ecourts_sync_task: asyncio.Task | None = None
    if settings.enable_background_schedulers:
        if settings.auto_fetch_enabled:
            scheduler_task = asyncio.create_task(_daily_auto_fetch_loop())
        from app.ecourts.auto_sync import auto_sync_scheduler_loop

        ecourts_sync_task = asyncio.create_task(auto_sync_scheduler_loop())
    try:
        yield
    finally:
        for task in (scheduler_task, ecourts_sync_task):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task


app = FastAPI(
    title="EasyCourts API",
    description="Aggregates, scrapes, and searches Bengaluru & Karnataka court cause lists and case statuses.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith("/api/admin/"):
        response.headers.setdefault("Cache-Control", "no-store")
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    detail = "Internal server error" if settings.is_production else f"Internal server error: {exc}"
    return JSONResponse(status_code=500, content={"detail": detail})


app.include_router(channels_router)
app.include_router(causelist_router)
app.include_router(reports_router)
app.include_router(admin_router)
app.include_router(ecourts_router)
app.include_router(analytics_router)


@app.get("/health")
def health_check():
    db_ok = check_db_health()
    payload = {
        "status": "ok" if db_ok else "degraded",
        "env": settings.app_env,
        "db_dialect": get_engine().dialect.name,
        "db_connected": db_ok,
        "admin_auth_enabled": settings.admin_auth_enabled,
        "telegram_configured": settings.telegram_configured,
        "demo_mode_enabled": settings.enable_demo_data,
    }
    if not db_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload
