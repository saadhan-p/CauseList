"""Inspect the latest 10 messages of a Telegram channel to check date/file formats."""
import asyncio
import sys
import httpx
from app.telegram.client import create_telegram_client


async def main(channel: str) -> None:
    client = await create_telegram_client()
    try:
        entity = await client.get_entity(channel)
        print(f"Channel: {getattr(entity, 'title', channel)}")
        print("-" * 60)
        async for msg in client.iter_messages(entity, limit=2):
            file_name = getattr(getattr(msg, "file", None), "name", None)
            mime = getattr(getattr(msg, "file", None), "mime_type", None)
            text_preview = (msg.message or "").replace("\n", " ")[:120]
            print(
                f"ID={msg.id} | date={msg.date.isoformat()} | file={file_name} ({mime}) | text={text_preview!r}"
            )
            print("  media:", repr(msg.media))
            if msg.reply_markup and getattr(msg.reply_markup, "rows", None):
                for row in msg.reply_markup.rows:
                    for btn in row.buttons:
                        print(f"    button ({type(btn).__name__}): text={getattr(btn, 'text', None)!r} | url={getattr(btn, 'url', None)!r} | data={getattr(btn, 'data', None)!r}")
                # Test clicking the first SCCH button if present
                for row in msg.reply_markup.rows:
                    for btn in row.buttons:
                        if getattr(btn, "text", "").startswith("SCCH"):
                            print(f"  -> Testing click on {btn.text!r}...")
                            try:
                                res = await msg.click(text=btn.text)
                                print("  -> Click result:", repr(res))
                                url = res if isinstance(res, str) else getattr(res, "url", None)
                                if url:
                                    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as http:
                                        r = await http.get(url)
                                        ct = r.headers.get("content-type", "")
                                        print(f"  -> HTTP {r.status_code} | content-type={ct} | len={len(r.content)}")
                                        print("  -> Body preview:", r.text[:800])
                            except Exception as exc:
                                print("  -> Click error:", repr(exc))
                            break
                    else:
                        continue
                    break
    finally:
        await client.disconnect()


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "https://t.me/bengalurusmallcausescourts"
    asyncio.run(main(target))

