import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from bs4 import BeautifulSoup
from app.models import CauseListRecord, SourceReference

KARNATAKA_DISTRICTS = [
    "Bagalkot", "Ballari", "Belagavi", "Bengaluru", "Bengaluru Rural",
    "Bengaluru Urban", "Bidar", "Chamarajanagar", "Chikkaballapur",
    "Chikkamagaluru", "Chitradurga", "Dakshina Kannada", "Davanagere",
    "Dharwad", "Gadag", "Hassan", "Haveri", "Kalaburagi", "Kodagu",
    "Kolar", "Koppal", "Mandya", "Mysuru", "Raichur", "Ramanagara",
    "Shivamogga", "Tumakuru", "Udupi", "Uttara Kannada", "Vijayanagara",
    "Vijayapura", "Yadgir",
]

DISTRICT_ALIASES: Dict[str, str] = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "mysore": "Mysuru",
    "belgaum": "Belagavi",
    "gulbarga": "Kalaburagi",
    "bellary": "Ballari",
    "bijapur": "Vijayapura",
    "shimoga": "Shivamogga",
    "tumkur": "Tumakuru",
    "chikmagalur": "Chikkamagaluru",
    "mangalore": "Dakshina Kannada",
    "mangaluru": "Dakshina Kannada",
    "hubli": "Dharwad",
    "hubballi": "Dharwad",
    "karwar": "Uttara Kannada",
    "madikeri": "Kodagu",
}

SPECIFIC_HALL_PATTERN = re.compile(r"\b(?:SCCH-?\d+|CCH-?\d+|CH-?\d+)\b", re.IGNORECASE)
COURT_HALL_PATTERN = re.compile(
    r"\b(?:COURT\s+HALL\s*(?:NO\.?)?\s*[:\-]?\s*[A-Z0-9\-]+|CR\.?\s*NO\.?\s*\d+)\b",
    re.IGNORECASE,
)

CASE_NUMBER_PATTERN = re.compile(
    r"\b([A-Z]{1,6}(?:\s*\([A-Z]+\))?\s*[/\-]\s*\d{1,6}\s*[/\-]\s*\d{2,4}|"
    r"(?:O\.?S\.?|R\.?F\.?A\.?|R\.?S\.?A\.?|W\.?P\.?|C\.?C\.?|M\.?V\.?C\.?|CRL\.?P\.?|CR\.?P\.?|M\.?C\.?|S\.?C\.?)\s*(?:NO\.?)?\s*\.?\s*\d{1,6}\s*/\s*\d{2,4})\b",
    re.IGNORECASE,
)


def clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def normalize_name(name: str) -> str:
    cleaned = clean_whitespace(name)
    if not cleaned:
        return ""
    cleaned = re.sub(r"^(?:Adv\.?|Advocate|Sri\.?|Smt\.?)\s+", "", cleaned, flags=re.IGNORECASE)
    parts = cleaned.split(" ")
    normalized_parts = []
    for part in parts:
        if len(part) <= 2 and part.replace(".", "").isalpha():
            normalized_parts.append(part.upper())
        elif part.isupper() and len(part) > 3:
            normalized_parts.append(part.title())
        else:
            normalized_parts.append(part[0].upper() + part[1:] if len(part) > 1 else part.upper())
    return " ".join(normalized_parts)


def normalize_district(text: str, fallback: str = "") -> str:
    cleaned = clean_whitespace(text)
    if not cleaned:
        return fallback
    lowered = cleaned.lower()
    for alias, canonical in DISTRICT_ALIASES.items():
        if alias in lowered:
            return canonical
    for district in KARNATAKA_DISTRICTS:
        if district.lower() in lowered:
            return district
    return fallback if len(cleaned) > 50 else cleaned


def detect_court_hall(text: str) -> str:
    if not text:
        return ""
    specific = SPECIFIC_HALL_PATTERN.search(text)
    if specific:
        return clean_whitespace(specific.group(0)).upper()
    match = COURT_HALL_PATTERN.search(text)
    if not match:
        return ""
    val = clean_whitespace(match.group(0)).upper()
    val = re.sub(r"COURT\s+HALL\s*(?:NO\.?)?\s*[:\-]?\s*", "CH-", val)
    return val


def detect_hearing_date(text: str) -> Optional[str]:
    if not text:
        return None
    patterns = [
        (r"\b(\d{4}-\d{2}-\d{2})\b", "%Y-%m-%d"),
        (r"\b(\d{2}/\d{2}/\d{4})\b", "%d/%m/%Y"),
        (r"\b(\d{2}-\d{2}-\d{4})\b", "%d-%m-%Y"),
        (r"\b(\d{1,2}\s+[A-Za-z]+\s+\d{4})\b", "%d %B %Y"),
        (r"\b(\d{1,2}\s+[A-Za-z]{3}\s+\d{4})\b", "%d %b %Y"),
    ]
    for pattern, fmt in patterns:
        match = re.search(pattern, text)
        if match:
            raw = match.group(1)
            try:
                return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return None


def strip_html(raw_text: str) -> str:
    if "<" in raw_text and ">" in raw_text:
        soup = BeautifulSoup(raw_text, "lxml")
        return soup.get_text("\n")
    return raw_text


def _extract_labeled_value(block: str, labels: List[str]) -> str:
    for label in labels:
        pattern = re.compile(rf"(?:^|\n|\|)\s*{label}\s*[:\-]\s*(.+?)(?=\n|\||$)", re.IGNORECASE)
        match = pattern.search(block)
        if match:
            return clean_whitespace(match.group(1))
    return ""


def parse_text_causelist(
    raw_text: str,
    hearing_date: str,
    telegram_channel: str,
    source_message_id: str,
    default_district: str = "",
    default_court_name: str = "",
    default_court_hall: str = "",
    file_name: Optional[str] = None,
) -> List[CauseListRecord]:
    """Parse structured or semi-structured cause list text into normalized records."""
    text = strip_html(raw_text or "")
    if not text.strip():
        return []

    detected_date = detect_hearing_date(text) or hearing_date
    global_hall = detect_court_hall(text) or default_court_hall
    global_district = normalize_district(text, fallback=default_district)
    global_court = _extract_labeled_value(text, ["Court", "Court Name"]) or default_court_name
    global_judge = normalize_name(_extract_labeled_value(text, ["Judge", "Presiding Officer", "Hon'ble Judge"]))

    records: List[CauseListRecord] = []
    # Split into candidate blocks by blank lines or numbered items
    blocks = re.split(r"\n\s*\n|(?=\n\s*\d+[\.\)]\s+)", text)

    for block in blocks:
        block_clean = block.strip()
        if not block_clean:
            continue

        case_match = CASE_NUMBER_PATTERN.search(block_clean)
        labeled_case = _extract_labeled_value(block_clean, ["Case No", "Case Number", "Case"])
        case_number = clean_whitespace(labeled_case or (case_match.group(1) if case_match else ""))

        petitioner = _extract_labeled_value(block_clean, ["Petitioner", "Appellant", "Plaintiff", "Complainant"])
        respondent = _extract_labeled_value(block_clean, ["Respondent", "Defendant", "Accused"])
        lawyer = normalize_name(
            _extract_labeled_value(block_clean, ["Advocate", "Lawyer", "Counsel", "Adv"])
        )
        stage = clean_whitespace(_extract_labeled_value(block_clean, ["Stage", "Purpose", "Status"])).upper()
        hall = detect_court_hall(block_clean) or global_hall
        judge = normalize_name(_extract_labeled_value(block_clean, ["Judge", "Presiding Officer"])) or global_judge
        court_name = _extract_labeled_value(block_clean, ["Court", "Court Name"]) or global_court
        district = normalize_district(block_clean, fallback=global_district)

        # Fallback: parse "Party A vs Party B" if petitioner/respondent missing
        if not petitioner and not respondent:
            vs_match = re.search(r"([A-Za-z0-9\.\s,&]+?)\s+(?:vs\.?|v/s|versus)\s+([A-Za-z0-9\.\s,&]+)", block_clean, re.IGNORECASE)
            if vs_match:
                petitioner = clean_whitespace(vs_match.group(1))
                respondent = clean_whitespace(vs_match.group(2))

        # Only emit a record if we found at least a case number or party/lawyer info
        if not case_number and not (petitioner or respondent or lawyer):
            continue

        needs_verification = False
        reasons: List[str] = []
        if not case_number:
            needs_verification = True
            reasons.append("Missing case number")
        if not hall and not court_name:
            needs_verification = True
            reasons.append("Missing court hall / court name")

        ref = SourceReference(
            telegram_channel=telegram_channel,
            source_message_id=source_message_id,
            file_name=file_name,
        )
        records.append(
            CauseListRecord(
                hearing_date=detected_date,
                district=district,
                court_name=court_name,
                court_hall=hall,
                judge_name=judge,
                case_number=case_number.upper() if case_number else "",
                petitioner=petitioner,
                respondent=respondent,
                lawyer_name=lawyer,
                case_stage=stage,
                telegram_channel=telegram_channel,
                source_message_id=source_message_id,
                source_references=[ref],
                needs_verification=needs_verification,
                verification_reason="; ".join(reasons),
            )
        )

    return records


def deduplicate_records(records: List[CauseListRecord]) -> List[CauseListRecord]:
    """Deduplicate cause list records while preserving all source channel/message references."""
    deduped: Dict[Tuple[str, str, str], CauseListRecord] = {}
    passthrough: List[CauseListRecord] = []

    for rec in records:
        if not rec.case_number:
            passthrough.append(rec)
            continue

        key = (
            rec.hearing_date,
            re.sub(r"\s+", "", rec.case_number.upper()),
            (rec.court_hall or rec.court_name).upper(),
        )
        if key not in deduped:
            deduped[key] = rec
            continue

        existing = deduped[key]
        existing_refs = {(r.telegram_channel, r.source_message_id) for r in existing.source_references}
        for ref in rec.source_references:
            if (ref.telegram_channel, ref.source_message_id) not in existing_refs:
                existing.source_references.append(ref)
                existing_refs.add((ref.telegram_channel, ref.source_message_id))

        # Fill empty fields from duplicate if available
        for field in ("district", "court_name", "court_hall", "judge_name", "petitioner", "respondent", "lawyer_name", "case_stage"):
            if not getattr(existing, field) and getattr(rec, field):
                setattr(existing, field, getattr(rec, field))

    return list(deduped.values()) + passthrough


def parse_html_causelist(
    html_text: str,
    hearing_date: str,
    telegram_channel: str,
    source_message_id: str,
    default_district: str = "",
    default_court_name: str = "",
    default_court_hall: str = "",
    file_name: Optional[str] = None,
) -> List[CauseListRecord]:
    """Parse HTML cause list tables (e.g. Karnataka Judiciary dj_causelist.php) with text fallback."""
    soup = BeautifulSoup(html_text or "", "lxml")
    full_text = soup.get_text("\n")
    detected_date = detect_hearing_date(full_text) or hearing_date
    global_district = normalize_district(full_text, fallback=default_district)
    global_hall = detect_court_hall(full_text) or default_court_hall
    global_court = _extract_labeled_value(full_text, ["Court", "Court Name"]) or default_court_name
    if not global_court:
        court_m = re.search(r"^(.*?COURT[^\n]*)", full_text, re.IGNORECASE | re.MULTILINE)
        if court_m:
            global_court = clean_whitespace(court_m.group(1))
    global_judge = normalize_name(_extract_labeled_value(full_text, ["Judge", "Presiding Officer", "Hon'ble Judge"]))
    if not global_judge:
        judge_m = re.search(r"In the Court of\s+(.+?)(?=\s+SCCH|\s+CCH|\s+CH|\n|$)", full_text, re.IGNORECASE)
        if judge_m:
            global_judge = normalize_name(judge_m.group(1))

    records: List[CauseListRecord] = []
    current_stage = ""

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue

        header_cells = [clean_whitespace(c.get_text(" ")).lower() for c in rows[0].find_all(["th", "td"])]
        if not header_cells:
            continue

        def find_col(keywords: List[str]) -> Optional[int]:
            for idx, h in enumerate(header_cells):
                if any(k in h for k in keywords):
                    return idx
            return None

        case_idx = find_col(["case no", "case number", "case"])
        party_idx = find_col(["parties", "petitioner", "party", "cause title"])
        resp_idx = find_col(["respondent", "defendant", "accused"])
        adv_idx = find_col(["advocate", "lawyer", "counsel"])
        stage_idx = find_col(["stage", "purpose", "status", "rem"])

        if case_idx is None and party_idx is None and adv_idx is None:
            continue

        for tr in rows[1:]:
            cells = [clean_whitespace(c.get_text(" ")) for c in tr.find_all(["td", "th"])]
            if not cells:
                continue
            if len(cells) == 1:
                section_text = cells[0].strip()
                if section_text and len(section_text) <= 45 and not CASE_NUMBER_PATTERN.search(section_text):
                    current_stage = section_text.upper()
                continue
            if len(cells) < 2:
                continue

            raw_case = cells[case_idx] if case_idx is not None and case_idx < len(cells) else ""
            case_match = CASE_NUMBER_PATTERN.search(raw_case) or CASE_NUMBER_PATTERN.search(" ".join(cells))
            case_number = clean_whitespace(case_match.group(1) if case_match else raw_case).upper()

            raw_party = cells[party_idx] if party_idx is not None and party_idx < len(cells) else ""
            petitioner = raw_party
            respondent = cells[resp_idx] if resp_idx is not None and resp_idx < len(cells) else ""
            if not respondent and raw_party:
                vs_m = re.search(r"(.+?)\s+(?:vs\.?|v/s|versus)\s+(.+)", raw_party, re.IGNORECASE)
                if vs_m:
                    petitioner = clean_whitespace(vs_m.group(1))
                    respondent = clean_whitespace(vs_m.group(2))

            lawyer = normalize_name(cells[adv_idx] if adv_idx is not None and adv_idx < len(cells) else "")
            stage = (cells[stage_idx] if stage_idx is not None and stage_idx < len(cells) else "").upper() or current_stage

            if not case_number and not petitioner and not lawyer:
                continue

            records.append(
                CauseListRecord(
                    hearing_date=detected_date,
                    district=global_district,
                    court_name=global_court,
                    court_hall=global_hall,
                    judge_name=global_judge,
                    case_number=case_number,
                    petitioner=petitioner,
                    respondent=respondent,
                    lawyer_name=lawyer,
                    case_stage=stage,
                    telegram_channel=telegram_channel,
                    source_message_id=source_message_id,
                    source_references=[
                        SourceReference(
                            telegram_channel=telegram_channel,
                            source_message_id=source_message_id,
                            file_name=file_name,
                        )
                    ],
                    needs_verification=not bool(case_number),
                    verification_reason="" if case_number else "Missing case number",
                )
            )

    if records:
        return records

    return parse_text_causelist(
        raw_text=full_text,
        hearing_date=hearing_date,
        telegram_channel=telegram_channel,
        source_message_id=source_message_id,
        default_district=default_district,
        default_court_name=default_court_name,
        default_court_hall=default_court_hall,
        file_name=file_name,
    )

