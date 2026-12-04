import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import shutil
from typing import Callable, List, Optional, Tuple
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import httpx
from app.config import settings
from app.models import (
    CauseListRecord,
    ChannelCollectionStatus,
    ChannelConfig,
    ChannelResult,
)
from app.parser.excel_parser import parse_excel_causelist
from app.parser.image_parser import extract_text_from_image
from app.parser.normalizer import (
    detect_court_hall,
    detect_hearing_date,
    normalize_district,
    parse_html_causelist,
    parse_text_causelist,
)
from app.parser.pdf_parser import parse_pdf_causelist
from app.telegram.client import create_telegram_client

EXCEL_EXTS = {".xlsx", ".xls", ".csv"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"}
_TELEGRAM_LOCK = asyncio.Lock()

IGNORED_BUTTON_KEYWORDS = (
    "video tutorial",
    "join e-committee",
    "join judiciary",
    "virtual justice",
    "notifications",
    "video conference",
)


def _is_court_button(text: str) -> bool:
    cleaned = (text or "").strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    if any(k in lowered for k in IGNORED_BUTTON_KEYWORDS):
        return False
    return bool(re.search(r"(?:scch|cch|ch|court|hall|bench|judge|\d+)", lowered))


async def _fetch_and_parse_button_url(
    http: httpx.AsyncClient,
    url: str,
    btn_text: str,
    run_tmp: Path,
    ch: ChannelConfig,
    ch_district: str,
    msg_id: str,
    hearing_date: str,
) -> Tuple[List[CauseListRecord], int, List[str]]:
    """Fetch a cause-list URL from an inline button and parse PDF, Excel, or HTML."""
    warnings: List[str] = []
    court_hall = detect_court_hall(btn_text) or btn_text.strip().upper()

    last_exc: Exception | None = None
    resp = None
    for attempt in range(2):
        try:
            resp = await http.get(url)
            resp.raise_for_status()
            break
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(0.5)
    if resp is None:
        raise last_exc or RuntimeError("Failed to download URL")

    ct = (resp.headers.get("content-type") or "").lower()
    is_pdf = "pdf" in ct or resp.content[:4] == b"%PDF"

    if is_pdf:
        safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", btn_text)[:24]
        pdf_path = run_tmp / f"{ch.id}_{msg_id}_{safe_name}.pdf"
        pdf_path.write_bytes(resp.content)
        recs, pdf_warns = parse_pdf_causelist(
            file_path=pdf_path,
            hearing_date=hearing_date,
            telegram_channel=ch.name,
            source_message_id=msg_id,
            default_district=ch_district,
            default_court_name=ch.court_name,
            default_court_hall=court_hall,
        )
        return recs, 1, pdf_warns

    if "spreadsheet" in ct or "excel" in ct or "csv" in ct:
        ext = ".csv" if "csv" in ct else ".xlsx"
        safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", btn_text)[:24]
        xl_path = run_tmp / f"{ch.id}_{msg_id}_{safe_name}{ext}"
        xl_path.write_bytes(resp.content)
        recs = parse_excel_causelist(
            file_path=xl_path,
            hearing_date=hearing_date,
            telegram_channel=ch.name,
            source_message_id=msg_id,
            default_district=ch_district,
            default_court_name=ch.court_name,
        )
        return recs, 1, warnings

    # HTML response: check for embedded PDF iframe/link first, else parse HTML tables/text
    html_text = resp.text
    soup = BeautifulSoup(html_text, "lxml")
    pdf_links: List[str] = []
    for tag in soup.find_all(["iframe", "embed", "a"]):
        src = tag.get("src") or tag.get("href") or ""
        if ".pdf" in src.lower():
            pdf_links.append(urljoin(str(resp.url), src))

    if pdf_links:
        all_pdf_recs: List[CauseListRecord] = []
        docs = 0
        for p_url in pdf_links[:3]:
            p_resp = await http.get(p_url)
            if p_resp.status_code == 200 and (p_resp.content[:4] == b"%PDF" or "pdf" in (p_resp.headers.get("content-type") or "").lower()):
                safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", btn_text)[:24]
                pdf_path = run_tmp / f"{ch.id}_{msg_id}_{safe_name}_{docs}.pdf"
                pdf_path.write_bytes(p_resp.content)
                docs += 1
                recs, pdf_warns = parse_pdf_causelist(
                    file_path=pdf_path,
                    hearing_date=hearing_date,
                    telegram_channel=ch.name,
                    source_message_id=msg_id,
                    default_district=ch_district,
                    default_court_name=ch.court_name,
                    default_court_hall=court_hall,
                )
                all_pdf_recs.extend(recs)
                warnings.extend(pdf_warns)
        if all_pdf_recs:
            return all_pdf_recs, docs, warnings

    recs = parse_html_causelist(
        html_text=html_text,
        hearing_date=hearing_date,
        telegram_channel=ch.name,
        source_message_id=msg_id,
        default_district=ch_district,
        default_court_name=ch.court_name,
        default_court_hall=court_hall,
        file_name=f"{btn_text}.html",
    )
    if not recs:
        lower_html = html_text.lower()
        is_genuinely_empty = any(
            k in lower_html for k in ("no cause list", "no cases", "holiday", "nil list", "not sitting")
        )
        if not is_genuinely_empty:
            warnings.append(
                f"{ch.name} msg #{msg_id} '{btn_text}' returned 0 parsed cases (unrecognized layout or empty response) [url: {url}]"
            )
    return recs, 1, warnings


def _is_message_relevant(msg_text: str, msg_date: datetime, target_date: str, file_name: str = "") -> bool:
    """Check if a message or its attachment matches the target hearing date."""
    combined = f"{msg_text or ''}\n{file_name or ''}"
    detected = detect_hearing_date(combined)
    if detected:
        return detected == target_date

    # If no explicit date in text/filename, accept messages posted on target_date or the evening before
    target_dt = datetime.strptime(target_date, "%Y-%m-%d").date()
    post_date = msg_date.astimezone(timezone.utc).date()
    return post_date in (target_dt, target_dt - timedelta(days=1))


ProgressCallback = Callable[[int, str, str, int, int, int], None]


async def collect_from_channels(
    hearing_date: str,
    channels: List[ChannelConfig],
    delay_seconds: float = 1.0,
    progress_cb: Optional[ProgressCallback] = None,
) -> Tuple[List[CauseListRecord], List[ChannelResult], int, List[str]]:
    """
    Sequentially collect cause lists for hearing_date from configured Telegram channels.
    Returns (records, channel_results, total_documents_downloaded, warnings).
    """
    all_records: List[CauseListRecord] = []
    channel_results: List[ChannelResult] = []
    warnings: List[str] = []
    total_docs = 0

    def _emit(pct: int, stage: str, detail: str, done: int = 0, total: int = 0, recs: int = 0) -> None:
        if progress_cb is not None:
            progress_cb(pct, stage, detail, done, total, recs)

    if not channels:
        return all_records, channel_results, total_docs, ["No Telegram channels are configured."]

    _emit(12, "Connecting to Telegram", "Opening authenticated MTProto session...", 0, len(channels), 0)
    async with _TELEGRAM_LOCK:
        client = await create_telegram_client()
        run_tmp = settings.temp_dir / f"run_{hearing_date}_{datetime.now().strftime('%H%M%S%f')}"
        run_tmp.mkdir(parents=True, exist_ok=True)

        target_dt = datetime.strptime(hearing_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        offset_date = target_dt + timedelta(days=2)
        min_date = target_dt - timedelta(days=3)

        try:
            for idx, ch in enumerate(channels):
                if idx > 0:
                    await asyncio.sleep(delay_seconds)

                docs_for_ch = 0
                msgs_scanned = 0
                ch_records: List[CauseListRecord] = []
                ch_district = ch.district or normalize_district(f"{ch.name} {ch.username_or_link}", fallback="")
                ch_base_pct = 18 + int((idx / max(len(channels), 1)) * 65)
                ch_span_pct = max(10, int(65 / max(len(channels), 1)))
                _emit(
                    ch_base_pct,
                    f"Scanning channel ({idx + 1}/{len(channels)})",
                    f"Reading messages from {ch.name}...",
                    idx,
                    len(channels),
                    len(all_records),
                )

                try:
                    entity = await client.get_entity(ch.username_or_link)
                    async for message in client.iter_messages(entity, offset_date=offset_date, limit=200):
                        if message.date < min_date:
                            break
                        msgs_scanned += 1
                        msg_id = str(message.id)
                        msg_text = message.message or ""
                        file_name = getattr(getattr(message, "file", None), "name", None) or ""

                        if not _is_message_relevant(msg_text, message.date, hearing_date, file_name):
                            continue

                        if message.media and getattr(message, "file", None):
                            downloaded_path_str = await message.download_media(file=str(run_tmp / f"{ch.id}_{msg_id}"))
                            if downloaded_path_str:
                                docs_for_ch += 1
                                total_docs += 1
                                file_path = Path(downloaded_path_str)
                                ext = file_path.suffix.lower()

                                if ext == ".pdf":
                                    recs, pdf_warns = parse_pdf_causelist(
                                        file_path=file_path,
                                        hearing_date=hearing_date,
                                        telegram_channel=ch.name,
                                        source_message_id=msg_id,
                                        default_district=ch_district,
                                        default_court_name=ch.court_name,
                                    )
                                    ch_records.extend(recs)
                                    warnings.extend(pdf_warns)
                                elif ext in EXCEL_EXTS:
                                    recs = parse_excel_causelist(
                                        file_path=file_path,
                                        hearing_date=hearing_date,
                                        telegram_channel=ch.name,
                                        source_message_id=msg_id,
                                        default_district=ch_district,
                                        default_court_name=ch.court_name,
                                    )
                                    ch_records.extend(recs)
                                elif ext in IMAGE_EXTS:
                                    try:
                                        ocr_text, _ = extract_text_from_image(file_path.read_bytes())
                                        recs = parse_text_causelist(
                                            raw_text=ocr_text,
                                            hearing_date=hearing_date,
                                            telegram_channel=ch.name,
                                            source_message_id=msg_id,
                                            default_district=ch_district,
                                            default_court_name=ch.court_name,
                                            file_name=file_path.name,
                                        )
                                        ch_records.extend(recs)
                                    except RuntimeError as exc:
                                        warnings.append(f"{ch.name} msg #{msg_id}: {exc}")
                                else:
                                    warnings.append(f"{ch.name} msg #{msg_id}: Unsupported attachment type '{ext}'")
                        elif msg_text.strip():
                            recs = parse_text_causelist(
                                raw_text=msg_text,
                                hearing_date=hearing_date,
                                telegram_channel=ch.name,
                                source_message_id=msg_id,
                                default_district=ch_district,
                                default_court_name=ch.court_name,
                            )
                            ch_records.extend(recs)

                        # Follow inline keyboard court-hall buttons concurrently (e.g. SCCH01..SCCH26)
                        if message.reply_markup and getattr(message.reply_markup, "rows", None):
                            button_targets: List[Tuple[str, str]] = []
                            for r_idx, row in enumerate(message.reply_markup.rows):
                                for c_idx, btn in enumerate(row.buttons):
                                    btn_text = getattr(btn, "text", "") or ""
                                    if not _is_court_button(btn_text):
                                        continue
                                    btn_url = getattr(btn, "url", None)
                                    if not btn_url:
                                        try:
                                            await asyncio.sleep(0.25)
                                            cb_res = await message.click(r_idx, c_idx)
                                            btn_url = cb_res if isinstance(cb_res, str) else getattr(cb_res, "url", None)
                                        except Exception as exc:
                                            warnings.append(f"{ch.name} msg #{msg_id} button '{btn_text}': {exc}")
                                            continue
                                    if btn_url:
                                        button_targets.append((btn_text, btn_url))

                            if button_targets:
                                total_btns = len(button_targets)
                                done_btns = 0
                                live_recs = len(all_records) + len(ch_records)
                                _emit(
                                    ch_base_pct + 4,
                                    f"Downloading court halls ({ch.name})",
                                    f"Queued {total_btns} court-hall lists...",
                                    0,
                                    total_btns,
                                    live_recs,
                                )
                                sem = asyncio.Semaphore(5)
                                async with httpx.AsyncClient(
                                    follow_redirects=True,
                                    timeout=45.0,
                                    headers={
                                        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                                    },
                                ) as http:
                                    async def _run_btn(b_text: str, b_url: str):
                                        nonlocal done_btns, live_recs
                                        async with sem:
                                            res = await _fetch_and_parse_button_url(
                                                http=http,
                                                url=b_url,
                                                btn_text=b_text,
                                                run_tmp=run_tmp,
                                                ch=ch,
                                                ch_district=ch_district,
                                                msg_id=msg_id,
                                                hearing_date=hearing_date,
                                            )
                                            done_btns += 1
                                            live_recs += len(res[0])
                                            pct = ch_base_pct + 4 + int((done_btns / total_btns) * max(5, ch_span_pct - 4))
                                            _emit(
                                                min(pct, 85),
                                                "Fetching & parsing court halls",
                                                f"Parsed {b_text} ({done_btns}/{total_btns})",
                                                done_btns,
                                                total_btns,
                                                live_recs,
                                            )
                                            return res

                                    results = await asyncio.gather(
                                        *[_run_btn(bt, bu) for bt, bu in button_targets],
                                        return_exceptions=True,
                                    )
                                    for (bt, bu), res in zip(button_targets, results):
                                        if isinstance(res, Exception):
                                            done_btns += 1
                                            err_msg = str(res).strip() or type(res).__name__
                                            warnings.append(
                                                f"{ch.name} msg #{msg_id} '{bt}' could not load ({err_msg}) [url: {bu}]"
                                            )
                                        else:
                                            b_recs, b_docs, b_warns = res
                                            ch_records.extend(b_recs)
                                            docs_for_ch += b_docs
                                            total_docs += b_docs
                                            warnings.extend(b_warns)

                    status = ChannelCollectionStatus.SUCCESS if ch_records else ChannelCollectionStatus.EMPTY
                    channel_results.append(
                        ChannelResult(
                            channel_id=ch.id,
                            channel_name=ch.name,
                            district=ch.district,
                            status=status,
                            messages_scanned=msgs_scanned,
                            documents_downloaded=docs_for_ch,
                            records_extracted=len(ch_records),
                        )
                    )
                    all_records.extend(ch_records)

                except Exception as exc:
                    channel_results.append(
                        ChannelResult(
                            channel_id=ch.id,
                            channel_name=ch.name,
                            district=ch.district,
                            status=ChannelCollectionStatus.FAILED,
                            messages_scanned=msgs_scanned,
                            documents_downloaded=docs_for_ch,
                            records_extracted=0,
                            error=str(exc),
                        )
                    )
                    warnings.append(f"Channel '{ch.name}' failed: {exc}")
        finally:
            await client.disconnect()
            shutil.rmtree(run_tmp, ignore_errors=True)

    return all_records, channel_results, total_docs, warnings

