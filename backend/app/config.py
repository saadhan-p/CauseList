from pathlib import Path
from typing import List
import os
from dotenv import load_dotenv
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings(BaseModel):
    telegram_api_id: str = os.getenv("TELEGRAM_API_ID", "")
    telegram_api_hash: str = os.getenv("TELEGRAM_API_HASH", "")
    telegram_phone: str = os.getenv("TELEGRAM_PHONE", "")
    telegram_session_name: str = os.getenv("TELEGRAM_SESSION_NAME", "karnataka_causelist")
    frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    telegram_channels_raw: str = os.getenv("TELEGRAM_CHANNELS", "")
    enable_demo_data: bool = os.getenv("ENABLE_DEMO_DATA", "true").lower() in ("1", "true", "yes")
    temp_dir: Path = BASE_DIR / "tmp"

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_api_id.strip() and self.telegram_api_hash.strip())

    @property
    def configured_channels(self) -> List[str]:
        if not self.telegram_channels_raw.strip():
            return []
        return [c.strip() for c in self.telegram_channels_raw.split(",") if c.strip()]


settings = Settings()
settings.temp_dir.mkdir(parents=True, exist_ok=True)

