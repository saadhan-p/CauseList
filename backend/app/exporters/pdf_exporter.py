import io
from typing import List, Optional
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from app.models import CauseListRecord


def export_records_to_pdf(
    records: List[CauseListRecord],
    hearing_date: str,
    filter_summary: Optional[str] = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24,
    )
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"Karnataka Judiciary Cause List — {hearing_date}", styles["Title"]),
    ]
    if filter_summary:
        elements.append(Paragraph(f"Filters: {filter_summary}", styles["Normal"]))
    elements.append(Paragraph(f"Total Cases: {len(records)}", styles["Normal"]))
    elements.append(Spacer(1, 12))

    table_data = [[
        "Case No.",
        "Court Hall",
        "District / Court",
        "Petitioner vs Respondent",
        "Advocate",
        "Stage",
        "Source",
    ]]

    cell_style = styles["BodyText"]
    cell_style.fontSize = 8
    cell_style.leading = 10

    for rec in records:
        parties = f"{rec.petitioner} vs {rec.respondent}".strip(" vs")
        court_info = f"{rec.district}\n{rec.court_name}".strip()
        table_data.append([
            Paragraph(rec.case_number or "-", cell_style),
            Paragraph(rec.court_hall or "-", cell_style),
            Paragraph(court_info or "-", cell_style),
            Paragraph(parties or "-", cell_style),
            Paragraph(rec.lawyer_name or "-", cell_style),
            Paragraph(rec.case_stage or "-", cell_style),
            Paragraph(f"{rec.telegram_channel} (#{rec.source_message_id})", cell_style),
        ])

    col_widths = [95, 70, 145, 195, 110, 75, 100]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ALIGN", (0, 0), (-1, 0), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()

