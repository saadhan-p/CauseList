from pathlib import Path
from typing import Optional
from telethon import TelegramClient
from app.config import BASE_DIR, settings


def get_session_path() -> Path:
    return BASE_DIR / f"{settings.telegram_session_name}.session"


async def create_telegram_client() -> TelegramClient:
    """Create and connect an authorized Telethon client."""
    if not settings.telegram_configured:
        raise RuntimeError(
            "Telegram API credentials are not configured. Set TELEGRAM_API_ID and TELEGRAM_API_HASH in backend/.env."
        )

    api_id = int(settings.telegram_api_id)
    session_path = str(BASE_DIR / settings.telegram_session_name)
    client = TelegramClient(session_path, api_id, settings.telegram_api_hash)
    await client.connect()

    if not await client.is_user_authorized():
        await client.disconnect()
        raise RuntimeError(
            "Telegram session is not authorized. Run the interactive session login script first to complete OTP verification."
        )
    return client

