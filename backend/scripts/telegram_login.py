"""Interactive helper to authenticate and create the Telethon .session file."""
import asyncio
from telethon import TelegramClient
from app.config import BASE_DIR, settings


async def main() -> None:
    if not settings.telegram_configured:
        raise SystemExit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in backend/.env first.")

    session_path = str(BASE_DIR / settings.telegram_session_name)
    client = TelegramClient(session_path, int(settings.telegram_api_id), settings.telegram_api_hash)
    await client.start(phone=settings.telegram_phone or None)
    me = await client.get_me()
    print(f"Authenticated as: {me.first_name} (@{me.username})")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

