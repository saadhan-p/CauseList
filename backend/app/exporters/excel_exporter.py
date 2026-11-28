import io
from typing import List
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from app.models import CauseListRecord

HEADERS = [
    "Hearing Date",
    "District",
    "Court Name",
    "Court Hall",
    "Judge Name",
    "Case Number",
    "Petitioner",
    "Respondent",
    "Lawyer Name",
    "Case Stage",
    "Telegram Channel",
    "Message ID",
    "Needs Verification",
]


def export_records_to_excel(records: List[CauseListRecord], hearing_date: str) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"CauseList_{hearing_date}"

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    ws.append(HEADERS)
    for col_idx in range(1, len(HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for rec in records:
        ws.append([
            rec.hearing_date,
            rec.district,
            rec.court_name,
            rec.court_hall,
            rec.judge_name,
            rec.case_number,
            rec.petitioner,
            rec.respondent,
            rec.lawyer_name,
            rec.case_stage,
            rec.telegram_channel,
            rec.source_message_id,
            "Yes" if rec.needs_verification else "No",
        ])

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 12), 42)

    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

