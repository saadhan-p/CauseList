from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.routes.admin import router as admin_router
from app.routes.causelist import router as causelist_router
from app.routes.channels import router as channels_router
from app.routes.reports import router as reports_router

app = FastAPI(
    title="Karnataka Judiciary Cause List API",
    description="Aggregates and searches Karnataka court cause lists from configured Telegram channels.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(channels_router)
app.include_router(causelist_router)
app.include_router(reports_router)
app.include_router(admin_router)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "telegram_configured": settings.telegram_configured,
        "demo_mode_enabled": settings.enable_demo_data,
    }

