from pathlib import Path
from typing import List, Optional, Tuple
import fitz  # PyMuPDF
from app.models import CauseListRecord
from app.parser.image_parser import extract_text_from_image
from app.parser.normalizer import parse_text_causelist


def parse_pdf_causelist(
    file_path: Path,
    hearing_date: str,
    telegram_channel: str,
    source_message_id: str,
    default_district: str = "",
    default_court_name: str = "",
    default_court_hall: str = "",
) -> Tuple[List[CauseListRecord], List[str]]:
    """
    Extract text from PDF using PyMuPDF, falling back to OCR for scanned pages.
    Returns (records, warnings).
    """
    warnings: List[str] = []
    collected_text: List[str] = []

    with fitz.open(file_path) as doc:
        for page_idx, page in enumerate(doc):
            page_text = page.get_text("text") or ""
            if len(page_text.strip()) >= 30:
                collected_text.append(page_text)
                continue

            # Scanned page fallback
            pix = page.get_pixmap(dpi=200)
            img_bytes = pix.tobytes("png")
            try:
                ocr_text, _ = extract_text_from_image(img_bytes)
                if ocr_text.strip():
                    collected_text.append(ocr_text)
                else:
                    warnings.append(f"{file_path.name} page {page_idx + 1}: OCR returned empty text")
            except RuntimeError as exc:
                warnings.append(f"{file_path.name} page {page_idx + 1}: {exc}")

    full_text = "\n\n".join(collected_text)
    records = parse_text_causelist(
        raw_text=full_text,
        hearing_date=hearing_date,
        telegram_channel=telegram_channel,
        source_message_id=source_message_id,
        default_district=default_district,
        default_court_name=default_court_name,
        default_court_hall=default_court_hall,
        file_name=file_path.name,
    )
    return records, warnings

