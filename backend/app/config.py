from pathlib import Path
from typing import List
import os
from dotenv import load_dotenv
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings(BaseModel):
    app_env: str = os.getenv("APP_ENV", "development").lower()
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

    telegram_api_id: str = os.getenv("TELEGRAM_API_ID", "")
    telegram_api_hash: str = os.getenv("TELEGRAM_API_HASH", "")
    telegram_phone: str = os.getenv("TELEGRAM_PHONE", "")
    telegram_session_name: str = os.getenv("TELEGRAM_SESSION_NAME", "karnataka_causelist")

    frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    cors_origins_raw: str = os.getenv("CORS_ORIGINS", "")

    telegram_channels_raw: str = os.getenv("TELEGRAM_CHANNELS", "")
    enable_demo_data: bool = os.getenv("ENABLE_DEMO_DATA", "true").lower() in ("1", "true", "yes")
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/causelist"
    )
    live_database_url: str = os.getenv("LIVE_DATABASE_URL", "")

    admin_username: str = os.getenv("ADMIN_USERNAME", "admin")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "")
    auth_secret: str = os.getenv("AUTH_SECRET", "")
    admin_max_login_attempts: int = max(1, int(os.getenv("ADMIN_MAX_LOGIN_ATTEMPTS", "5")))
    admin_login_lockout_seconds: int = max(30, int(os.getenv("ADMIN_LOGIN_LOCKOUT_SECONDS", "900")))
    trust_proxy_headers: bool = os.getenv("TRUST_PROXY_HEADERS", "false").lower() in ("1", "true", "yes")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "25"))
    max_bulk_rows: int = max(1, int(os.getenv("MAX_BULK_ROWS", "500")))

    auto_fetch_enabled: bool = os.getenv("AUTO_FETCH_ENABLED", "false").lower() in ("1", "true", "yes")
    auto_fetch_hour: int = int(os.getenv("AUTO_FETCH_HOUR", "8"))
    auto_fetch_minute: int = int(os.getenv("AUTO_FETCH_MINUTE", "0"))
    enable_background_schedulers: bool = os.getenv(
        "ENABLE_BACKGROUND_SCHEDULERS",
        "false" if os.getenv("RENDER") else "true",
    ).lower() in ("1", "true", "yes")

    temp_dir: Path = BASE_DIR / "tmp"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def admin_auth_enabled(self) -> bool:
        return bool(self.admin_password.strip())

    @property
    def cors_origins(self) -> List[str]:
        origins = [self.frontend_url.strip()]
        if not self.is_production:
            origins.extend(["http://localhost:5173", "http://127.0.0.1:5173"])
        if self.cors_origins_raw.strip():
            origins.extend(o.strip() for o in self.cors_origins_raw.split(",") if o.strip())
        # Preserve order while deduplicating
        return list(dict.fromkeys(o for o in origins if o))

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_api_id.strip() and self.telegram_api_hash.strip())

    @property
    def configured_channels(self) -> List[str]:
        if not self.telegram_channels_raw.strip():
            return []
        return [c.strip() for c in self.telegram_channels_raw.split(",") if c.strip()]

    @property
    def resolved_database_url(self) -> str:
        raw = self.database_url.strip()
        if not raw:
            raise ValueError("DATABASE_URL must be configured with a PostgreSQL connection string.")
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://"):]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://"):]
        if raw.startswith("postgresql+"):
            return raw
        raise ValueError(f"Unsupported DATABASE_URL scheme (PostgreSQL required): {raw}")


settings = Settings()
settings.temp_dir.mkdir(parents=True, exist_ok=True)
