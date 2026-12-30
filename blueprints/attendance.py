"""
Attendance Blueprint: Mark daily Present/Absent, edit saved dates, view history & %.

Routes:
    GET   /attendance -> Filter by course & date, mark status, view history & percentage
    POST  /attendance -> Validate date (no future dates) and upsert Present/Absent entries
"""

from datetime import date
from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from blueprints.auth import login_required
from db import get_db
from utils.validators import VALID_ATTENDANCE_STATUSES, validate_attendance_date

attendance_bp = Blueprint("attendance", __name__, url_prefix="/attendance")


def _load_attendance_context(db, selected_course_id, selected_date):
    """Fetch courses, enrolled students with percentages, and date history."""
    courses = db.execute(
        "SELECT course_id, course_code, course_name FROM courses ORDER BY course_code ASC"
    ).fetchall()

    selected_course = None
    if courses:
        if selected_course_id is not None:
            selected_course = next(
                (c for c in courses if c["course_id"] == selected_course_id),
                None,
            )
        if selected_course is None:
            selected_course = courses[0]

    enrolled_rows = []
    history_rows = []

    if selected_course is not None:
        raw_rows = db.execute(
            """
            SELECT
                e.enrollment_id,
                s.student_id,
                s.student_code,
                s.name,
                day_att.status AS selected_status,
                COUNT(all_att.attendance_id) AS recorded_days,
                COALESCE(SUM(CASE WHEN all_att.status = 'Present' THEN 1 ELSE 0 END), 0) AS present_days
            FROM enrollments e
            JOIN students s ON s.student_id = e.student_id
            LEFT JOIN attendance day_att
                ON day_att.enrollment_id = e.enrollment_id AND day_att.date = ?
            LEFT JOIN attendance all_att
                ON all_att.enrollment_id = e.enrollment_id
            WHERE e.course_id = ?
            GROUP BY e.enrollment_id
            ORDER BY s.student_id ASC
            """,
            (selected_date, selected_course["course_id"]),
        ).fetchall()

        for row in raw_rows:
            recorded = row["recorded_days"]
            present = row["present_days"]
            percentage = round((present / recorded) * 100, 1) if recorded > 0 else None
            enrolled_rows.append(
                {
                    "enrollment_id": row["enrollment_id"],
                    "student_id": row["student_id"],
                    "student_code": row["student_code"],
                    "name": row["name"],
                    "selected_status": row["selected_status"],
                    "recorded_days": recorded,
                    "present_days": present,
                    "percentage": percentage,
                }
            )

        history_rows = db.execute(
            """
            SELECT
                a.date,
                COUNT(*) AS total_marked,
                SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_count,
                SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent_count
            FROM attendance a
            JOIN enrollments e ON e.enrollment_id = a.enrollment_id
            WHERE e.course_id = ?
            GROUP BY a.date
            ORDER BY a.date DESC
            LIMIT 20
            """,
            (selected_course["course_id"],),
        ).fetchall()

    return courses, selected_course, enrolled_rows, history_rows


@attendance_bp.route("", methods=["GET", "POST"])
@login_required
def index():
    """Render attendance marking table and handle Present/Absent upserts."""
    db = get_db()
    today_iso = date.today().isoformat()
    error_alert = None

    if request.method == "POST":
        raw_course_id = (request.form.get("course_id") or "").strip()
        raw_date = (request.form.get("date") or "").strip()

        course_id = int(raw_course_id) if raw_course_id.isdigit() else None
        clean_date, date_err = validate_attendance_date(raw_date)

        if date_err:
            error_alert = date_err
            courses, selected_course, enrolled_rows, history_rows = _load_attendance_context(
                db, course_id, today_iso
            )
            return (
                render_template(
                    "attendance/index.html",
                    active_page="attendance",
                    courses=courses,
                    selected_course=selected_course,
                    selected_date=raw_date or today_iso,
                    today_iso=today_iso,
                    enrolled_rows=enrolled_rows,
                    history_rows=history_rows,
                    error_alert=error_alert,
                ),
                400,
            )

        if course_id is None:
            error_alert = "Please select a valid course."
            courses, selected_course, enrolled_rows, history_rows = _load_attendance_context(
                db, None, clean_date
            )
            return (
                render_template(
                    "attendance/index.html",
                    active_page="attendance",
                    courses=courses,
                    selected_course=selected_course,
                    selected_date=clean_date,
                    today_iso=today_iso,
                    enrolled_rows=enrolled_rows,
                    history_rows=history_rows,
                    error_alert=error_alert,
                ),
                400,
            )

        course = db.execute(
            "SELECT course_id, course_code FROM courses WHERE course_id = ?",
            (course_id,),
        ).fetchone()
        if course is None:
            error_alert = "Selected course does not exist."
            courses, selected_course, enrolled_rows, history_rows = _load_attendance_context(
                db, None, clean_date
            )
            return (
                render_template(
                    "attendance/index.html",
                    active_page="attendance",
                    courses=courses,
                    selected_course=selected_course,
                    selected_date=clean_date,
                    today_iso=today_iso,
                    enrolled_rows=enrolled_rows,
                    history_rows=history_rows,
                    error_alert=error_alert,
                ),
                400,
            )

        enrollments = db.execute(
            "SELECT enrollment_id FROM enrollments WHERE course_id = ?",
            (course_id,),
        ).fetchall()
        if not enrollments:
            error_alert = "No students are enrolled in this course yet."
            courses, selected_course, enrolled_rows, history_rows = _load_attendance_context(
                db, course_id, clean_date
            )
            return (
                render_template(
                    "attendance/index.html",
                    active_page="attendance",
                    courses=courses,
                    selected_course=selected_course,
                    selected_date=clean_date,
                    today_iso=today_iso,
                    enrolled_rows=enrolled_rows,
                    history_rows=history_rows,
                    error_alert=error_alert,
                ),
                400,
            )

        saved_count = 0
        for row in enrollments:
            eid = row["enrollment_id"]
            status = (request.form.get(f"status_{eid}") or "").strip()
            if status not in VALID_ATTENDANCE_STATUSES:
                db.rollback()
                error_alert = "Please mark Present or Absent for every enrolled student."
                courses, selected_course, enrolled_rows, history_rows = _load_attendance_context(
                    db, course_id, clean_date
                )
                return (
                    render_template(
                        "attendance/index.html",
                        active_page="attendance",
                        courses=courses,
                        selected_course=selected_course,
                        selected_date=clean_date,
                        today_iso=today_iso,
                        enrolled_rows=enrolled_rows,
                        history_rows=history_rows,
                        error_alert=error_alert,
                    ),
                    400,
                )

            db.execute(
                """
                INSERT INTO attendance (enrollment_id, date, status)
                VALUES (?, ?, ?)
                ON CONFLICT(enrollment_id, date) DO UPDATE SET status = excluded.status
                """,
                (eid, clean_date, status),
            )
            saved_count += 1

        db.commit()
        flash(
            f"Attendance saved for {course['course_code']} on {clean_date} ({saved_count} student{'s' if saved_count != 1 else ''}).",
            "success",
        )
        return redirect(url_for("attendance.index", course_id=course_id, date=clean_date))

    raw_course_id = (request.args.get("course_id") or "").strip()
    selected_course_id = int(raw_course_id) if raw_course_id.isdigit() else None
    raw_date = (request.args.get("date") or "").strip()

    if raw_date:
        clean_date, date_err = validate_attendance_date(raw_date)
        if date_err:
            error_alert = date_err
            selected_date = today_iso
        else:
            selected_date = clean_date
    else:
        selected_date = today_iso

    courses, selected_course, enrolled_rows, history_rows = _load_attendance_context(
        db, selected_course_id, selected_date
    )
    return render_template(
        "attendance/index.html",
        active_page="attendance",
        courses=courses,
        selected_course=selected_course,
        selected_date=selected_date,
        today_iso=today_iso,
        enrolled_rows=enrolled_rows,
        history_rows=history_rows,
        error_alert=error_alert,
    )
