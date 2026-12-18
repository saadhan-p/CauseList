import base64
from pathlib import Path
import re
from typing import List, Optional, Tuple
import pymupdf
from app.models import ProcessMemoItem

INK_COLOR = (0.05, 0.05, 0.06)
A4_WIDTH = 595.0
A4_HEIGHT = 842.0
LEFT_MARGIN = 56.0
RIGHT_MARGIN = 539.0
PAGE_CENTER_X = A4_WIDTH / 2.0

# Ordered font pairs (regular, bold) using full-height lining numerals.
# Note: Georgia is intentionally excluded because it uses old-style lowercase numerals.
_FONT_PAIR_CANDIDATES: List[Tuple[str, str]] = [
    (
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    ),
    (
        "/System/Library/Fonts/Supplemental/STIXTwoText.ttf",
        "/System/Library/Fonts/Supplemental/STIXTwoText.ttf",
    ),
]

_RUPEE_FONT_CANDIDATES: List[str] = [
    "/System/Library/Fonts/Supplemental/STIXTwoText.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/SFNS.ttf",
]


def _resolve_unicode_font_pair() -> Optional[Tuple[str, str]]:
    """Return paths to (regular, bold) TTF fonts with uniform lining numerals."""
    for reg_path, bold_path in _FONT_PAIR_CANDIDATES:
        if Path(reg_path).exists() and Path(bold_path).exists():
            return (reg_path, bold_path)
    return None


def _resolve_rupee_font() -> Optional[str]:
    """Return a TTF font path that contains the Rupee sign '₹' (U+20B9)."""
    for candidate in _RUPEE_FONT_CANDIDATES:
        if not Path(candidate).exists():
            continue
        try:
            if pymupdf.Font(fontfile=candidate).has_glyph(ord("₹")):
                return candidate
        except Exception:
            continue
    return None


def parse_case_parts(case_number: str) -> Tuple[str, str, str]:
    """Extract (prefix, number, year) from strings like 'C/13271/2025' or 'CC 17315/2024'."""
    cleaned = (case_number or "").strip()
    if not cleaned:
        return ("CC", "", "")

    m = re.match(r"^([A-Za-z.\s-]+?)[/\s]+(\d+)[/\s-]+(\d{2,4})$", cleaned)
    if m:
        prefix = re.sub(r"\s+", "", m.group(1)).upper()
        if prefix in ("C", "CC", "C.C", "C.C."):
            prefix = "CC"
        return (prefix, m.group(2), m.group(3))

    m2 = re.match(r"^(\d+)[/\s-]+(\d{2,4})$", cleaned)
    if m2:
        return ("CC", m2.group(1), m2.group(2))

    return ("", cleaned, "")


def extract_hall_number(court_hall: str) -> str:
    """Extract numeric/short hall suffix from 'SCCH12', 'SCCH-11', etc."""
    cleaned = (court_hall or "").strip().upper()
    m = re.search(r"SCCH[\s.\-]*0*(\d+[A-Z]?)", cleaned)
    if m:
        return m.group(1)
    m2 = re.search(r"(\d+)$", cleaned)
    if m2:
        return m2.group(1).lstrip("0") or m2.group(1)
    return cleaned


def normalize_process_fee(raw_fee: Optional[str]) -> str:
    """Normalize process fee to '₹2' or '₹3' (default '₹2')."""
    cleaned = (raw_fee or "").strip()
    if not cleaned:
        return "₹2"
    if "3" in cleaned:
        return "₹3"
    if "2" in cleaned:
        return "₹2"
    return cleaned if cleaned.startswith("₹") else f"₹{cleaned}"


def _format_court_hall_label(court_hall_number: str) -> str:
    raw = (court_hall_number or "").strip().upper()
    if not raw:
        return "SCCH-____"
    for prefix in ("SCCH", "ACJM"):
        if raw.startswith(prefix):
            suffix = raw[len(prefix):].lstrip(" .-")
            return f"{prefix}-{suffix}" if suffix else f"{prefix}-____"
    return f"SCCH-{raw}"


def _wrap_lines(text: str, font_obj: pymupdf.Font, fontsize: float, max_width: float) -> List[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    words = cleaned.split(" ")
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if font_obj.text_length(candidate, fontsize=fontsize) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = word
        else:
            # Break overly long single token
            chunk = ""
            for ch in word:
                if font_obj.text_length(chunk + ch, fontsize=fontsize) <= max_width:
                    chunk += ch
                else:
                    if chunk:
                        lines.append(chunk)
                    chunk = ch
            current = chunk
    if current:
        lines.append(current)
    return lines


def _draw_rupee_vector(page: pymupdf.Page, x: float, baseline_y: float, fontsize: float, bold: bool = False) -> float:
    """Fallback vector Rupee symbol '₹' when no Unicode TTF font is available."""
    h = fontsize * 0.68
    w = fontsize * 0.48
    top_y = baseline_y - h
    mid_y = top_y + h * 0.28
    curve_bottom_y = top_y + h * 0.56
    stroke = max(0.85, fontsize * (0.095 if bold else 0.072))

    page.draw_line((x, top_y), (x + w, top_y), color=INK_COLOR, width=stroke)
    page.draw_line((x, mid_y), (x + w, mid_y), color=INK_COLOR, width=stroke)
    # Top-to-middle loop + diagonal leg using clean polyline
    r_x = x + w * 0.68
    mid_x = x + w * 0.14
    pts = [
        pymupdf.Point(x + w * 0.12, top_y),
        pymupdf.Point(x + w * 0.52, top_y),
        pymupdf.Point(r_x, top_y + h * 0.14),
        pymupdf.Point(r_x, curve_bottom_y - h * 0.12),
        pymupdf.Point(x + w * 0.45, curve_bottom_y),
        pymupdf.Point(mid_x, curve_bottom_y),
        pymupdf.Point(x + w * 0.78, baseline_y),
    ]
    page.draw_polyline(pts, color=INK_COLOR, width=stroke)
    return w + fontsize * 0.08


class _TextCanvas:
    """Wrapper ensuring consistent typography and clean Rupee glyph fallback."""

    def __init__(
        self,
        page: pymupdf.Page,
        font_pair: Optional[Tuple[str, str]],
        rupee_font_path: Optional[str],
    ):
        self.page = page
        if font_pair:
            reg_path, bold_path = font_pair
            self.reg_name = "memo_reg"
            self.bold_name = "memo_bold"
            page.insert_font(fontname=self.reg_name, fontfile=reg_path)
            page.insert_font(fontname=self.bold_name, fontfile=bold_path)
            self.reg_font = pymupdf.Font(fontfile=reg_path)
            self.bold_font = pymupdf.Font(fontfile=bold_path)
            self.supports_unicode_punct = True
        else:
            self.reg_name = "times"
            self.bold_name = "tibo"
            self.reg_font = pymupdf.Font("times")
            self.bold_font = pymupdf.Font("tibo")
            self.supports_unicode_punct = False

        self.reg_has_rupee = bool(self.reg_font.has_glyph(ord("₹")))
        self.bold_has_rupee = bool(self.bold_font.has_glyph(ord("₹")))
        self.rupee_fontname: Optional[str] = None
        self.rupee_font: Optional[pymupdf.Font] = None
        if not (self.reg_has_rupee and self.bold_has_rupee) and rupee_font_path:
            self.rupee_fontname = "memo_rupee"
            page.insert_font(fontname=self.rupee_fontname, fontfile=rupee_font_path)
            self.rupee_font = pymupdf.Font(fontfile=rupee_font_path)

    def font(self, bold: bool = False) -> pymupdf.Font:
        return self.bold_font if bold else self.reg_font

    def fontname(self, bold: bool = False) -> str:
        return self.bold_name if bold else self.reg_name

    def _font_has_rupee(self, bold: bool) -> bool:
        return self.bold_has_rupee if bold else self.reg_has_rupee

    def normalize_chars(self, text: str) -> str:
        if self.supports_unicode_punct:
            return text
        return text.replace("’", "'").replace("–", "-")

    def _rupee_width(self, fontsize: float, bold: bool) -> float:
        if self._font_has_rupee(bold):
            return self.font(bold).text_length("₹", fontsize=fontsize)
        if self.rupee_font is not None:
            return self.rupee_font.text_length("₹", fontsize=fontsize)
        return fontsize * 0.56

    def text_width(self, text: str, fontsize: float, bold: bool = False) -> float:
        safe = self.normalize_chars(text)
        f = self.font(bold)
        if self._font_has_rupee(bold) or "₹" not in safe:
            return f.text_length(safe, fontsize=fontsize)
        parts = safe.split("₹")
        rupee_w = self._rupee_width(fontsize, bold)
        return sum(f.text_length(p, fontsize=fontsize) for p in parts) + rupee_w * (len(parts) - 1)

    def draw_text(
        self,
        x: float,
        y: float,
        text: str,
        fontsize: float,
        bold: bool = False,
        underline: bool = False,
    ) -> float:
        safe = self.normalize_chars(text)
        fname = self.fontname(bold)
        fobj = self.font(bold)
        cur_x = x
        if self._font_has_rupee(bold) or "₹" not in safe:
            self.page.insert_text(
                (cur_x, y),
                safe,
                fontsize=fontsize,
                fontname=fname,
                color=INK_COLOR,
            )
            cur_x += fobj.text_length(safe, fontsize=fontsize)
        else:
            chunks = safe.split("₹")
            for idx, chunk in enumerate(chunks):
                if chunk:
                    self.page.insert_text(
                        (cur_x, y),
                        chunk,
                        fontsize=fontsize,
                        fontname=fname,
                        color=INK_COLOR,
                    )
                    cur_x += fobj.text_length(chunk, fontsize=fontsize)
                if idx < len(chunks) - 1:
                    if self.rupee_font is not None and self.rupee_fontname:
                        self.page.insert_text(
                            (cur_x, y),
                            "₹",
                            fontsize=fontsize,
                            fontname=self.rupee_fontname,
                            color=INK_COLOR,
                        )
                        cur_x += self.rupee_font.text_length("₹", fontsize=fontsize)
                    else:
                        cur_x += _draw_rupee_vector(self.page, cur_x, y, fontsize, bold=bold)

        if underline and cur_x > x:
            ul_y = y + 2.2
            self.page.draw_line((x, ul_y), (cur_x, ul_y), color=INK_COLOR, width=0.85)
        return cur_x - x

    def draw_centered(
        self,
        center_x: float,
        y: float,
        text: str,
        fontsize: float,
        bold: bool = False,
        underline: bool = False,
    ) -> None:
        w = self.text_width(text, fontsize=fontsize, bold=bold)
        self.draw_text(center_x - w / 2.0, y, text, fontsize=fontsize, bold=bold, underline=underline)

    def draw_justified_tokens(
        self,
        x_start: float,
        x_end: float,
        y: float,
        tokens: List[Tuple[str, bool, bool]],
        fontsize: float,
    ) -> None:
        """Draw space-separated styled tokens justified cleanly from x_start to x_end."""
        if not tokens:
            return
        if len(tokens) == 1:
            txt, b, ul = tokens[0]
            self.draw_text(x_start, y, txt, fontsize=fontsize, bold=b, underline=ul)
            return
        widths = [self.text_width(txt, fontsize=fontsize, bold=b) for txt, b, _ in tokens]
        total_words_w = sum(widths)
        target_w = x_end - x_start
        gap = max(self.text_width(" ", fontsize=fontsize), (target_w - total_words_w) / (len(tokens) - 1))
        cx = x_start
        for idx, ((txt, b, ul), w) in enumerate(zip(tokens, widths)):
            if idx == len(tokens) - 1:
                cx = x_end - w
            self.draw_text(cx, y, txt, fontsize=fontsize, bold=b, underline=ul)
            cx += w + gap


def _render_process_memo_page(
    page: pymupdf.Page,
    item: ProcessMemoItem,
    font_pair: Optional[Tuple[str, str]],
    rupee_font_path: Optional[str],
) -> None:
    canvas = _TextCanvas(page, font_pair, rupee_font_path)

    # 1. Court Title (single unified font & size so SCCH number matches surrounding text cleanly)
    hall_label = _format_court_hall_label(item.court_hall_number)
    header_text = f"IN THE COURT OF THE HON’BLE {hall_label} AT BANGALORE"
    header_size = 12.0
    max_header_w = RIGHT_MARGIN - LEFT_MARGIN
    while header_size > 9.5 and canvas.text_width(header_text, header_size, bold=True) > max_header_w:
        header_size -= 0.4
    canvas.draw_centered(PAGE_CENTER_X, 82.0, header_text, fontsize=header_size, bold=True)

    # 2. Case Number Line
    prefix = (item.case_prefix or "CC").strip().upper() or "CC"
    case_num = (item.case_number_part or "").strip() or "______"
    case_year = (item.case_year or "").strip() or "____"
    case_line = f"{prefix}   {case_num}   /   {case_year}"
    canvas.draw_centered(PAGE_CENTER_X, 120.0, case_line, fontsize=11.5, bold=True)

    # 3. Two-column Cause Title + 'Vs.'
    left_x = LEFT_MARGIN
    right_x = 334.0
    col_width = 205.0
    cause_y = 156.0
    line_gap = 17.0

    # Left party role labels
    canvas.draw_text(left_x, cause_y, "Plaintiff/s, Petitioner/s", fontsize=10.5)
    dx = canvas.draw_text(left_x, cause_y + line_gap, "Appellant/s, ", fontsize=10.5)
    canvas.draw_text(left_x + dx, cause_y + line_gap, "Complainant", fontsize=10.5, underline=True)
    dx2 = canvas.draw_text(left_x, cause_y + line_gap * 2, "Decree – Holder/s", fontsize=10.5, underline=True)
    canvas.draw_text(left_x + dx2, cause_y + line_gap * 2, "/Caveator", fontsize=10.5)

    # Center 'Vs.'
    canvas.draw_centered(PAGE_CENTER_X, cause_y + line_gap, "Vs.", fontsize=11.5, bold=True)

    # Right party role labels
    canvas.draw_text(right_x, cause_y, "Defendant/s, Respondent/s", fontsize=10.5)
    rx = canvas.draw_text(right_x, cause_y + line_gap, "Opponent/s, ", fontsize=10.5)
    rx2 = canvas.draw_text(right_x + rx, cause_y + line_gap, "Accused", fontsize=10.5, underline=True)
    canvas.draw_text(right_x + rx + rx2, cause_y + line_gap, ",", fontsize=10.5)
    canvas.draw_text(right_x, cause_y + line_gap * 2, "Judgement – Debtor/s", fontsize=10.5, underline=True)

    # Party names underneath (wrapped neatly with dynamic sizing)
    party_start_y = cause_y + line_gap * 2 + 24.0
    pet_text = (item.petitioner or "").strip()
    resp_text = (item.respondent or "").strip()

    pet_lines = _wrap_lines(pet_text, canvas.font(bold=True), 10.5, col_width)
    pet_size = 10.5 if len(pet_lines) <= 3 else 9.5
    if pet_size != 10.5:
        pet_lines = _wrap_lines(pet_text, canvas.font(bold=True), pet_size, col_width)

    resp_lines = _wrap_lines(resp_text, canvas.font(bold=True), 10.5, col_width)
    resp_size = 10.5 if len(resp_lines) <= 3 else 9.5
    if resp_size != 10.5:
        resp_lines = _wrap_lines(resp_text, canvas.font(bold=True), resp_size, col_width)

    for idx, ln in enumerate(pet_lines):
        canvas.draw_text(left_x, party_start_y + idx * 15.0, ln, fontsize=pet_size, bold=True)
    for idx, ln in enumerate(resp_lines):
        canvas.draw_text(right_x, party_start_y + idx * 15.0, ln, fontsize=resp_size, bold=True)

    max_party_lines = max(len(pet_lines), len(resp_lines), 1)
    parties_bottom_y = party_start_y + (max_party_lines - 1) * 15.0

    # 4. 'PROCESS MEMO' Heading
    memo_title_y = max(278.0, parties_bottom_y + 34.0)
    canvas.draw_centered(PAGE_CENTER_X, memo_title_y, "PROCESS MEMO", fontsize=12.5, bold=True, underline=True)

    # 5. Body Paragraph (full-justified from LEFT_MARGIN to RIGHT_MARGIN)
    body_y = memo_title_y + 32.0
    body_step = 21.5
    body_size = 11.0
    proc_type = (item.process_type or "SUMMONS").strip().upper()
    proc_fee = normalize_process_fee(item.process_fee)

    # Line 1: Please Issue to ISSUE SUMMONS / NBW to the following party / parties by hand
    l1_tokens: List[Tuple[str, bool, bool]] = []
    for word in "Please Issue to ISSUE SUMMONS / NBW to the following party / parties by hand".split(" "):
        if word == "SUMMONS":
            l1_tokens.append((word, proc_type == "SUMMONS", proc_type == "SUMMONS"))
        elif word == "NBW":
            l1_tokens.append((word, proc_type == "NBW", proc_type == "NBW"))
        else:
            l1_tokens.append((word, False, False))
    canvas.draw_justified_tokens(LEFT_MARGIN, RIGHT_MARGIN, body_y, l1_tokens, fontsize=body_size)

    # Line 2: Keep 'P S/Proclamation' paired while justifying clauses edge-to-edge
    l2_words = [
        "/Electronic",
        "Mode/EMAIL/WhatsApp/",
        "&",
        "SPAD",
        "/Through",
        "Jurisdictional",
        "P S/Proclamation",
    ]
    canvas.draw_justified_tokens(
        LEFT_MARGIN,
        RIGHT_MARGIN,
        body_y + body_step,
        [(w, False, False) for w in l2_words],
        fontsize=body_size,
    )

    # Line 3: Process ____₹2____ as calculated below is paid here (spans LEFT_MARGIN..RIGHT_MARGIN)
    line3_y = body_y + body_step * 2
    l3_prefix = "Process"
    l3_suffix = "as calculated below is paid here"
    l3_prefix_w = canvas.text_width(l3_prefix, body_size)
    l3_suffix_w = canvas.text_width(l3_suffix, body_size)
    canvas.draw_text(LEFT_MARGIN, line3_y, l3_prefix, fontsize=body_size)
    suffix_x = RIGHT_MARGIN - l3_suffix_w
    canvas.draw_text(suffix_x, line3_y, l3_suffix, fontsize=body_size)
    blank_x1 = LEFT_MARGIN + l3_prefix_w + 8.0
    blank_x2 = suffix_x - 8.0
    page.draw_line((blank_x1, line3_y + 2.5), (blank_x2, line3_y + 2.5), color=INK_COLOR, width=0.8)
    canvas.draw_centered((blank_x1 + blank_x2) / 2.0, line3_y, proc_fee, fontsize=body_size + 0.3, bold=True)

    # Lines 4-5 (justified) and Line 6 (left-aligned terminal line of justified paragraph)
    l4_tokens = [
        (w, False, False)
        for w in "with Copy/Copies of the plaint, Memo of appeal, petition, Application and Copy/Copies".split(" ")
    ]
    canvas.draw_justified_tokens(LEFT_MARGIN, RIGHT_MARGIN, body_y + body_step * 3, l4_tokens, fontsize=body_size)

    l5_tokens = [
        (w, False, False)
        for w in "of the Affidavit / Memo of facts, exhibits is / are, Cover/s and acknowledgement is /".split(" ")
    ]
    canvas.draw_justified_tokens(LEFT_MARGIN, RIGHT_MARGIN, body_y + body_step * 4, l5_tokens, fontsize=body_size)

    canvas.draw_text(
        LEFT_MARGIN,
        body_y + body_step * 5,
        "are produced there with /",
        fontsize=body_size,
    )

    # 6. Structured Key-Value Details
    details_y = body_y + body_step * 5 + 36.0
    row_step = 26.0
    dash_x = 204.0
    val_x = 228.0
    val_max_w = RIGHT_MARGIN - val_x

    # Row 1: Rank of the party
    canvas.draw_text(LEFT_MARGIN, details_y, "Rank of the party", fontsize=10.5)
    canvas.draw_text(dash_x, details_y, "-", fontsize=10.5)
    canvas.draw_text(val_x, details_y, "Accused", fontsize=10.5)

    # Row 2: Name of Party witness
    w_y = details_y + row_step
    canvas.draw_text(LEFT_MARGIN, w_y, "Name of Party witness", fontsize=10.5)
    canvas.draw_text(dash_x, w_y, "-", fontsize=10.5)
    witness_text = (item.party_witness or "").strip()
    witness_lines = _wrap_lines(witness_text, canvas.font(bold=False), 10.5, val_max_w)
    for idx, ln in enumerate(witness_lines):
        canvas.draw_text(val_x, w_y + idx * 15.0, ln, fontsize=10.5)
    extra_witness_offset = max(0, len(witness_lines) - 1) * 15.0

    # Row 3: Address for Service
    addr_y = w_y + row_step + extra_witness_offset
    canvas.draw_text(LEFT_MARGIN, addr_y, "Address for Service", fontsize=10.5)
    canvas.draw_text(dash_x, addr_y, "-", fontsize=10.5)
    canvas.draw_text(val_x, addr_y, "As per the Cause title", fontsize=10.5)

    # Row 4: Calculation process fee
    fee_y = addr_y + row_step + 4.0
    canvas.draw_text(LEFT_MARGIN, fee_y, "Calculation process fee", fontsize=10.5)
    canvas.draw_text(dash_x, fee_y, "-", fontsize=10.5)
    canvas.draw_text(val_x, fee_y, proc_fee, fontsize=10.5, bold=True)

    # 7. Footer: Date on left, blank signature area + 'Advocate for Complainant' on right
    footer_y = max(fee_y + 92.0, 728.0)
    footer_y = min(footer_y, A4_HEIGHT - 64.0)

    memo_date = (item.memo_date or "").strip()
    dx_lbl = canvas.draw_text(LEFT_MARGIN, footer_y, "Date:", fontsize=10.5, bold=True)
    if memo_date:
        canvas.draw_text(LEFT_MARGIN + dx_lbl + 10.0, footer_y, memo_date, fontsize=10.5, bold=True)

    adv_label = "Advocate for Complainant"
    adv_w = canvas.text_width(adv_label, fontsize=11.0, bold=False)
    canvas.draw_text(RIGHT_MARGIN - adv_w, footer_y, adv_label, fontsize=11.0, bold=False)


def generate_process_memo_pdf(items: List[ProcessMemoItem]) -> bytes:
    """Generate a clean, vector-text Process Memo PDF from scratch (one page per case)."""
    out_doc = pymupdf.open()
    font_pair = _resolve_unicode_font_pair()
    rupee_font_path = _resolve_rupee_font()

    try:
        for item in items:
            page = out_doc.new_page(width=A4_WIDTH, height=A4_HEIGHT)
            _render_process_memo_page(page, item, font_pair, rupee_font_path)
        return out_doc.tobytes(deflate=True)
    finally:
        out_doc.close()


def render_process_memo_preview_images(
    items: List[ProcessMemoItem],
    dpi: int = 144,
    max_pages: int = 15,
) -> Tuple[int, List[str]]:
    """Render Process Memo pages as base64 PNG data URLs so previews work on all mobile and desktop browsers."""
    total_pages = len(items)
    subset = items[:max_pages]
    if not subset:
        return (0, [])
    pdf_bytes = generate_process_memo_pdf(subset)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        data_urls: List[str] = []
        for page in doc:
            png_bytes = page.get_pixmap(dpi=dpi).tobytes("png")
            b64 = base64.b64encode(png_bytes).decode("ascii")
            data_urls.append(f"data:image/png;base64,{b64}")
        return (total_pages, data_urls)
    finally:
        doc.close()
