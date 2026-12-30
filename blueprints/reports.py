"""
Reports & PDF Export Blueprint.

Routes:
    GET /reports          -> Filter, validate dates, and preview Student/Attendance/Marks reports
    GET /reports/download -> Validate filters and stream ReportLab PDF (only when records match)
"""

from datetime import date
from flask import (
    Blueprint,
    Response,
    render_template,
    request,
)

from blueprints.auth import login_required
from blueprints.marks import compute_result_summary
from db import get_db
from utils.pdf_generator import (
    generate_attendance_report_pdf,
    generate_marks_report_pdf,
    generate_student_report_pdf,
)
from utils.validators import validate_date_range

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _query_student_report(db, course_id=None):
    """Query student information rows optionally filtered by enrolled course."""
    if course_id:
        rows = db.execute(
            """
            SELECT
                s.student_id,
                s.student_code,
                s.name,
                s.email,
                s.phone,
                s.registration_date,
                GROUP_CONCAT(c.course_code || ' — ' || c.course_name, ', ') AS enrolled_courses
            FROM students s
            JOIN enrollments e ON e.student_id = s.student_id
            JOIN courses c ON c.course_id = e.course_id
            WHERE e.course_id = ?
            GROUP BY s.student_id
            ORDER BY s.student_id ASC
            """,
            (course_id,),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT
                s.student_id,
                s.student_code,
                s.name,
                s.email,
                s.phone,
                s.registration_date,
                GROUP_CONCAT(c.course_code || ' — ' || c.course_name, ', ') AS enrolled_courses
            FROM students s
            LEFT JOIN enrollments e ON e.student_id = s.student_id
            LEFT JOIN courses c ON c.course_id = e.course_id
            GROUP BY s.student_id
            ORDER BY s.student_id ASC
            """
        ).fetchall()
    return rows


def _query_attendance_report(db, course_id=None, start_date="", end_date=""):
    """Query attendance summary rows filtered by optional course and date range."""
    date_clauses = []
    params = []

    if start_date:
        date_clauses.append("a.date >= ?")
        params.append(start_date)
    if end_date:
        date_clauses.append("a.date <= ?")
        params.append(end_date)

    join_condition = "a.enrollment_id = e.enrollment_id"
    if date_clauses:
        join_condition += " AND " + " AND ".join(date_clauses)

    where_clause = ""
    if course_id:
        where_clause = "WHERE c.course_id = ?"
        params.append(course_id)

    raw_rows = db.execute(
        f"""
        SELECT
            s.student_code,
            s.name,
            c.course_code,
            c.course_name,
            COUNT(a.attendance_id) AS recorded_days,
            COALESCE(SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END), 0) AS present_days
        FROM enrollments e
        JOIN students s ON s.student_id = e.student_id
        JOIN courses c ON c.course_id = e.course_id
        LEFT JOIN attendance a ON {join_condition}
        {where_clause}
        GROUP BY e.enrollment_id
        ORDER BY c.course_code ASC, s.student_id ASC
        """,
        params,
    ).fetchall()

    results = []
    for row in raw_rows:
        recorded = row["recorded_days"]
        present = row["present_days"]
        pct = round((present / recorded) * 100, 1) if recorded > 0 else None
        if pct is None:
            standing = "N/A"
        elif pct >= 85:
            standing = "Good"
        elif pct >= 75:
            standing = "Eligible"
        else:
            standing = "Low"
        results.append(
            {
                "student_code": row["student_code"],
                "name": row["name"],
                "course_code": row["course_code"],
                "course_name": row["course_name"],
                "present_days": present,
                "recorded_days": recorded,
                "percentage": pct,
                "standing": standing,
            }
        )
    return results


def _query_marks_report(db, student_id=None, course_id=None):
    """Query marks summary rows filtered by optional student and/or course."""
    where_parts = []
    params = []
    if student_id:
        where_parts.append("s.student_id = ?")
        params.append(student_id)
    if course_id:
        where_parts.append("c.course_id = ?")
        params.append(course_id)

    where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
    enrollments = db.execute(
        f"""
        SELECT
            e.enrollment_id,
            s.student_code,
            s.name,
            c.course_code,
            c.course_name
        FROM enrollments e
        JOIN students s ON s.student_id = e.student_id
        JOIN courses c ON c.course_id = e.course_id
        {where_sql}
        ORDER BY s.student_id ASC, c.course_code ASC
        """,
        params,
    ).fetchall()

    results = []
    for enr in enrollments:
        marks_rows = db.execute(
            """
            SELECT subject, marks_obtained
            FROM marks
            WHERE enrollment_id = ?
            ORDER BY mark_id ASC
            """,
            (enr["enrollment_id"],),
        ).fetchall()
        summary = compute_result_summary(marks_rows)
        breakdown = ", ".join(
            f"{m['subject']}: {m['marks_obtained']:.1f}" for m in marks_rows
        )
        results.append(
            {
                "student_code": enr["student_code"],
                "name": enr["name"],
                "course_code": enr["course_code"],
                "course_name": enr["course_name"],
                "subject_breakdown": breakdown,
                "total": summary["total"],
                "max_total": summary["max_total"],
                "average": summary["average"],
                "overall_result": summary["overall_result"],
                "subject_count": summary["subject_count"],
            }
        )
    return results


def _parse_report_filters(db):
    """Extract and validate report filters from request.args."""
    report_type = (request.args.get("report_type") or "attendance").strip().lower()
    if report_type not in ("attendance", "student", "marks"):
        report_type = "attendance"

    raw_course_id = (request.args.get("course_id") or "").strip()
    raw_student_id = (request.args.get("student_id") or "").strip()
    course_id = int(raw_course_id) if raw_course_id.isdigit() else None
    student_id = int(raw_student_id) if raw_student_id.isdigit() else None

    raw_start = (request.args.get("start_date") or "").strip()
    raw_end = (request.args.get("end_date") or "").strip()
    start_date, end_date, date_error = validate_date_range(raw_start, raw_end)

    courses = db.execute(
        "SELECT course_id, course_code, course_name FROM courses ORDER BY course_code ASC"
    ).fetchall()
    students = db.execute(
        "SELECT student_id, student_code, name FROM students ORDER BY student_id ASC"
    ).fetchall()

    course_label = "All Courses"
    if course_id:
        match = next((c for c in courses if c["course_id"] == course_id), None)
        if match:
            course_label = f"{match['course_code']} — {match['course_name']}"
        else:
            course_id = None

    student_label = "All Students"
    if student_id:
        match = next((s for s in students if s["student_id"] == student_id), None)
        if match:
            student_label = f"{match['student_code']} — {match['name']}"
        else:
            student_id = None

    return {
        "report_type": report_type,
        "course_id": course_id,
        "student_id": student_id,
        "start_date": start_date if date_error is None else raw_start,
        "end_date": end_date if date_error is None else raw_end,
        "date_error": date_error,
        "courses": courses,
        "students": students,
        "course_label": course_label,
        "student_label": student_label,
    }


@reports_bp.route("", methods=["GET"])
@login_required
def index():
    """Render report filters and on-screen preview table."""
    db = get_db()
    ctx = _parse_report_filters(db)
    rows = []

    if not ctx["date_error"]:
        if ctx["report_type"] == "student":
            rows = _query_student_report(db, ctx["course_id"])
        elif ctx["report_type"] == "marks":
            rows = _query_marks_report(db, ctx["student_id"], ctx["course_id"])
        else:
            rows = _query_attendance_report(
                db, ctx["course_id"], ctx["start_date"], ctx["end_date"]
            )

    status_code = 400 if ctx["date_error"] else 200
    return (
        render_template(
            "reports/index.html",
            active_page="reports",
            rows=rows,
            error_alert=ctx["date_error"],
            today_iso=date.today().isoformat(),
            **ctx,
        ),
        status_code,
    )


@reports_bp.route("/download", methods=["GET"])
@login_required
def download_pdf():
    """Validate report filters and return a ReportLab PDF response if records match."""
    db = get_db()
    ctx = _parse_report_filters(db)

    if ctx["date_error"]:
        return (
            render_template(
                "reports/index.html",
                active_page="reports",
                rows=[],
                error_alert=ctx["date_error"],
                today_iso=date.today().isoformat(),
                **ctx,
            ),
            400,
        )

    if ctx["report_type"] == "student":
        rows = _query_student_report(db, ctx["course_id"])
        if not rows:
            return (
                render_template(
                    "reports/index.html",
                    active_page="reports",
                    rows=[],
                    error_alert="No matching student records found. No PDF file was created.",
                    today_iso=date.today().isoformat(),
                    **ctx,
                ),
                400,
            )
        pdf_bytes = generate_student_report_pdf(rows, course_label=ctx["course_label"])
        filename = "scholaradmin_students_report.pdf"

    elif ctx["report_type"] == "marks":
        rows = _query_marks_report(db, ctx["student_id"], ctx["course_id"])
        if not rows:
            return (
                render_template(
                    "reports/index.html",
                    active_page="reports",
                    rows=[],
                    error_alert="No matching marks records found. No PDF file was created.",
                    today_iso=date.today().isoformat(),
                    **ctx,
                ),
                400,
            )
        filter_label = f"{ctx['student_label']} | {ctx['course_label']}"
        pdf_bytes = generate_marks_report_pdf(rows, filter_label=filter_label)
        filename = "scholaradmin_marks_report.pdf"

    else:
        rows = _query_attendance_report(
            db, ctx["course_id"], ctx["start_date"], ctx["end_date"]
        )
        if not rows:
            return (
                render_template(
                    "reports/index.html",
                    active_page="reports",
                    rows=[],
                    error_alert="No matching attendance records found. No PDF file was created.",
                    today_iso=date.today().isoformat(),
                    **ctx,
                ),
                400,
            )
        pdf_bytes = generate_attendance_report_pdf(
            rows,
            course_label=ctx["course_label"],
            start_date=ctx["start_date"],
            end_date=ctx["end_date"],
        )
        filename = "scholaradmin_attendance_report.pdf"

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )
