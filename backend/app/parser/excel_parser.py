from pathlib import Path
from typing import Dict, List
import pandas as pd
from app.models import CauseListRecord, SourceReference
from app.parser.normalizer import (
    clean_whitespace,
    detect_court_hall,
    detect_hearing_date,
    normalize_district,
    normalize_name,
)

COLUMN_ALIASES: Dict[str, List[str]] = {
    "hearing_date": ["hearing date", "date", "list date", "causelist date"],
    "district": ["district", "dist"],
    "court_name": ["court name", "court"],
    "court_hall": ["court hall", "hall", "court room", "cr no", "scch", "cch"],
    "judge_name": ["judge", "judge name", "presiding officer"],
    "case_number": ["case number", "case no", "case_no", "case"],
    "petitioner": ["petitioner", "appellant", "plaintiff", "complainant", "party a"],
    "respondent": ["respondent", "defendant", "accused", "party b"],
    "lawyer_name": ["lawyer", "lawyer name", "advocate", "advocate name", "counsel"],
    "case_stage": ["stage", "case stage", "purpose", "status"],
}


def _resolve_columns(columns: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for col in columns:
        col_norm = clean_whitespace(str(col)).lower().replace("_", " ")
        for target_field, aliases in COLUMN_ALIASES.items():
            if col_norm in aliases and target_field not in mapping:
                mapping[target_field] = col
                break
    return mapping


def parse_excel_causelist(
    file_path: Path,
    hearing_date: str,
    telegram_channel: str,
    source_message_id: str,
    default_district: str = "",
    default_court_name: str = "",
) -> List[CauseListRecord]:
    """Parse Excel (.xlsx/.xls) or CSV cause list files into normalized records."""
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(file_path, dtype=str).fillna("")
    else:
        df = pd.read_excel(file_path, dtype=str).fillna("")

    if df.empty:
        return []

    col_map = _resolve_columns(list(df.columns))
    records: List[CauseListRecord] = []

    for _, row in df.iterrows():
        def val(field: str) -> str:
            col = col_map.get(field)
            return clean_whitespace(str(row[col])) if col else ""

        case_number = val("case_number").upper()
        petitioner = val("petitioner")
        respondent = val("respondent")
        lawyer_name = normalize_name(val("lawyer_name"))

        if not case_number and not petitioner and not lawyer_name:
            continue

        row_date = detect_hearing_date(val("hearing_date")) or hearing_date
        court_hall = detect_court_hall(val("court_hall")) or val("court_hall").upper()
        court_name = val("court_name") or default_court_name
        district = normalize_district(val("district"), fallback=default_district)

        needs_verification = not case_number or (not court_hall and not court_name)
        reasons = []
        if not case_number:
            reasons.append("Missing case number")
        if not court_hall and not court_name:
            reasons.append("Missing court hall / court name")

        records.append(
            CauseListRecord(
                hearing_date=row_date,
                district=district,
                court_name=court_name,
                court_hall=court_hall,
                judge_name=normalize_name(val("judge_name")),
                case_number=case_number,
                petitioner=petitioner,
                respondent=respondent,
                lawyer_name=lawyer_name,
                case_stage=val("case_stage").upper(),
                telegram_channel=telegram_channel,
                source_message_id=source_message_id,
                source_references=[
                    SourceReference(
                        telegram_channel=telegram_channel,
                        source_message_id=source_message_id,
                        file_name=file_path.name,
                    )
                ],
                needs_verification=needs_verification,
                verification_reason="; ".join(reasons),
            )
        )

    return records

