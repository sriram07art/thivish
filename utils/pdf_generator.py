"""
ReportLab PDF report generators for ScholarAdmin.

Generates styled PDF reports (Student Information, Attendance Summary,
and Marks & Results) into an in-memory BytesIO buffer. All dynamic text
passed into ReportLab Paragraphs is escaped with xml.sax.saxutils.escape
to prevent XML parsing failures on special characters like '&', '<', '>'.
"""

from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND_NAVY = colors.HexColor("#0F2A5F")
BRAND_BLUE = colors.HexColor("#1D4ED8")
SUBTLE_BLUE = colors.HexColor("#EAF1FF")
BORDER_BLUE = colors.HexColor("#B7C8E1")
TEXT_DARK = colors.HexColor("#0B1C30")
TEXT_MUTED = colors.HexColor("#505F76")
PASS_GREEN = colors.HexColor("#15803D")
FAIL_RED = colors.HexColor("#DC2626")


def _safe_text(value):
    """Escape XML-significant characters before passing text into ReportLab Paragraph."""
    return escape("" if value is None else str(value))


def _build_pdf_document(title, subtitle, headers, body_rows, col_widths=None, use_landscape=False):
    """Build a standardized ScholarAdmin PDF table document and return raw PDF bytes."""
    buffer = BytesIO()
    pagesize = landscape(A4) if use_landscape else A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=title,
        author="ScholarAdmin",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ScholarTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        textColor=BRAND_NAVY,
        spaceAfter=3,
    )
    subtitle_style = ParagraphStyle(
        "ScholarSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        textColor=TEXT_MUTED,
        spaceAfter=10,
    )
    header_cell_style = ParagraphStyle(
        "ScholarHeaderCell",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=colors.white,
    )
    body_cell_style = ParagraphStyle(
        "ScholarBodyCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=TEXT_DARK,
        leading=11,
    )

    elements = [
        Paragraph(_safe_text(f"ScholarAdmin — {title}"), title_style),
        Paragraph(
            _safe_text(f"{subtitle} | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"),
            subtitle_style,
        ),
        Spacer(1, 4),
    ]

    table_data = [[Paragraph(_safe_text(h), header_cell_style) for h in headers]]
    for row in body_rows:
        table_data.append([Paragraph(_safe_text(cell), body_cell_style) for cell in row])

    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLUE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SUBTLE_BLUE]),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_BLUE),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(table)

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def generate_student_report_pdf(rows, course_label="All Courses"):
    """Create Student Information PDF bytes."""
    headers = ["Student ID", "Full Name", "Email", "Phone", "Reg. Date", "Courses"]
    body = [
        [
            r["student_code"],
            r["name"],
            r["email"],
            r["phone"] or "—",
            r["registration_date"],
            r["enrolled_courses"] or "None",
        ]
        for r in rows
    ]
    return _build_pdf_document(
        title="Student Information Report",
        subtitle=f"Course Filter: {course_label} | Records: {len(rows)}",
        headers=headers,
        body_rows=body,
        col_widths=[25 * mm, 42 * mm, 55 * mm, 28 * mm, 26 * mm, 88 * mm],
        use_landscape=True,
    )


def generate_attendance_report_pdf(rows, course_label="All Courses", start_date="", end_date=""):
    """Create Attendance Summary PDF bytes."""
    period = f"{start_date or 'Start'} to {end_date or 'Today'}"
    headers = ["Student ID", "Full Name", "Course", "Present", "Recorded", "Attendance %", "Standing"]
    body = []
    for r in rows:
        pct_text = f"{r['percentage']:.1f}%" if r["percentage"] is not None else "N/A"
        body.append(
            [
                r["student_code"],
                r["name"],
                f"{r['course_code']} — {r['course_name']}",
                str(r["present_days"]),
                str(r["recorded_days"]),
                pct_text,
                r["standing"],
            ]
        )
    return _build_pdf_document(
        title="Attendance Summary Report",
        subtitle=f"Course: {course_label} | Period: {period} | Rows: {len(rows)}",
        headers=headers,
        body_rows=body,
        col_widths=[24 * mm, 40 * mm, 64 * mm, 20 * mm, 22 * mm, 26 * mm, 28 * mm],
        use_landscape=True,
    )


def generate_marks_report_pdf(rows, filter_label="All Students & Courses"):
    """Create Marks & Results PDF bytes."""
    headers = ["Student ID", "Full Name", "Course", "Subject Breakdown", "Total", "Average", "Result"]
    body = []
    for r in rows:
        avg_text = f"{r['average']:.1f}%" if r["average"] is not None else "N/A"
        total_text = f"{r['total']:.1f} / {r['max_total']}" if r["subject_count"] else "—"
        body.append(
            [
                r["student_code"],
                r["name"],
                f"{r['course_code']} — {r['course_name']}",
                r["subject_breakdown"] or "No marks entered",
                total_text,
                avg_text,
                r["overall_result"],
            ]
        )
    return _build_pdf_document(
        title="Marks & Results Report",
        subtitle=f"Filter: {filter_label} | Entries: {len(rows)}",
        headers=headers,
        body_rows=body,
        col_widths=[24 * mm, 36 * mm, 48 * mm, 76 * mm, 26 * mm, 22 * mm, 22 * mm],
        use_landscape=True,
    )
