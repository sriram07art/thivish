"""
Marks & Results Blueprint.

Routes:
    GET   /marks -> Select student and enrolled course, view/edit marks and result summary
    POST  /marks -> Validate subject names and 0-100 marks, save, and recalculate result
"""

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
from utils.validators import validate_mark_value

marks_bp = Blueprint("marks", __name__, url_prefix="/marks")


def compute_result_summary(marks_rows):
    """
    Calculate total, max_total, average, and strict Pass/Fail on the server.

    Rule: Pass requires >= 40 out of 100 in EVERY subject.
    """
    if not marks_rows:
        return {
            "total": 0,
            "max_total": 0,
            "average": None,
            "overall_result": "N/A",
            "subject_count": 0,
        }

    total = sum(float(row["marks_obtained"]) for row in marks_rows)
    count = len(marks_rows)
    max_total = count * 100
    average = round(total / count, 1)
    all_passed = all(float(row["marks_obtained"]) >= 40.0 for row in marks_rows)

    return {
        "total": round(total, 2),
        "max_total": max_total,
        "average": average,
        "overall_result": "Pass" if all_passed else "Fail",
        "subject_count": count,
    }


def _load_marks_context(db, selected_student_id=None, selected_course_id=None):
    """Load students, selected student's enrolled courses, marks rows, and summary."""
    students = db.execute(
        "SELECT student_id, student_code, name FROM students ORDER BY student_id ASC"
    ).fetchall()

    selected_student = None
    if students:
        if selected_student_id is not None:
            selected_student = next(
                (s for s in students if s["student_id"] == selected_student_id),
                None,
            )
        if selected_student is None:
            selected_student = students[0]

    enrolled_courses = []
    selected_enrollment = None
    marks_rows = []

    if selected_student is not None:
        enrolled_courses = db.execute(
            """
            SELECT e.enrollment_id, c.course_id, c.course_code, c.course_name
            FROM enrollments e
            JOIN courses c ON c.course_id = e.course_id
            WHERE e.student_id = ?
            ORDER BY c.course_code ASC
            """,
            (selected_student["student_id"],),
        ).fetchall()

        if enrolled_courses:
            if selected_course_id is not None:
                selected_enrollment = next(
                    (ec for ec in enrolled_courses if ec["course_id"] == selected_course_id),
                    None,
                )
            if selected_enrollment is None:
                selected_enrollment = enrolled_courses[0]

            marks_rows = db.execute(
                """
                SELECT mark_id, subject, marks_obtained
                FROM marks
                WHERE enrollment_id = ?
                ORDER BY mark_id ASC
                """,
                (selected_enrollment["enrollment_id"],),
            ).fetchall()

    summary = compute_result_summary(marks_rows)
    return students, selected_student, enrolled_courses, selected_enrollment, marks_rows, summary


@marks_bp.route("", methods=["GET", "POST"])
@login_required
def index():
    """Render and update subject marks for an enrolled student."""
    db = get_db()
    error_alert = None

    if request.method == "POST":
        raw_student_id = (request.form.get("student_id") or "").strip()
        raw_course_id = (request.form.get("course_id") or "").strip()
        student_id = int(raw_student_id) if raw_student_id.isdigit() else None
        course_id = int(raw_course_id) if raw_course_id.isdigit() else None

        students, selected_student, enrolled_courses, selected_enrollment, _, _ = _load_marks_context(
            db, student_id, course_id
        )

        if selected_student is None or selected_enrollment is None:
            error_alert = "Select a student who is enrolled in a course before saving marks."
            return (
                render_template(
                    "marks/index.html",
                    active_page="marks",
                    students=students,
                    selected_student=selected_student,
                    enrolled_courses=enrolled_courses,
                    selected_enrollment=selected_enrollment,
                    marks_rows=[],
                    summary=compute_result_summary([]),
                    error_alert=error_alert,
                ),
                400,
            )

        # Verify submitted student + course match the active enrollment
        if selected_enrollment["course_id"] != course_id or selected_student["student_id"] != student_id:
            error_alert = "Student is not enrolled in the selected course."
            return (
                render_template(
                    "marks/index.html",
                    active_page="marks",
                    students=students,
                    selected_student=selected_student,
                    enrolled_courses=enrolled_courses,
                    selected_enrollment=selected_enrollment,
                    marks_rows=[],
                    summary=compute_result_summary([]),
                    error_alert=error_alert,
                ),
                400,
            )

        subjects = request.form.getlist("subject[]")
        raw_marks = request.form.getlist("marks_obtained[]")

        if not subjects or len(subjects) != len(raw_marks):
            error_alert = "Please enter at least one subject and numeric marks (0 to 100)."
            return (
                render_template(
                    "marks/index.html",
                    active_page="marks",
                    students=students,
                    selected_student=selected_student,
                    enrolled_courses=enrolled_courses,
                    selected_enrollment=selected_enrollment,
                    marks_rows=[],
                    summary=compute_result_summary([]),
                    error_alert=error_alert,
                ),
                400,
            )

        cleaned_rows = []
        seen_subjects = set()
        submitted_preview_rows = []

        for raw_subj, raw_val in zip(subjects, raw_marks):
            subj = " ".join((raw_subj or "").split())
            submitted_preview_rows.append({"subject": subj, "marks_obtained": raw_val})

            if not subj:
                error_alert = "Subject name cannot be empty."
                break
            if len(subj) > 120:
                error_alert = "Subject name must be 120 characters or fewer."
                break
            if subj.lower() in seen_subjects:
                error_alert = f"Duplicate subject '{subj}' found. Each subject can only appear once per course."
                break
            seen_subjects.add(subj.lower())

            mark_val, mark_err = validate_mark_value(raw_val)
            if mark_err:
                error_alert = f"{subj}: {mark_err}"
                break

            cleaned_rows.append((selected_enrollment["enrollment_id"], subj, mark_val))

        if error_alert:
            return (
                render_template(
                    "marks/index.html",
                    active_page="marks",
                    students=students,
                    selected_student=selected_student,
                    enrolled_courses=enrolled_courses,
                    selected_enrollment=selected_enrollment,
                    marks_rows=submitted_preview_rows,
                    summary=compute_result_summary([]),
                    error_alert=error_alert,
                ),
                400,
            )

        # Atomically replace marks for this enrollment
        db.execute(
            "DELETE FROM marks WHERE enrollment_id = ?",
            (selected_enrollment["enrollment_id"],),
        )
        db.executemany(
            """
            INSERT INTO marks (enrollment_id, subject, marks_obtained)
            VALUES (?, ?, ?)
            """,
            cleaned_rows,
        )
        db.commit()

        flash(
            f"Marks updated and result recalculated for {selected_student['name']} ({selected_enrollment['course_code']}).",
            "success",
        )
        return redirect(
            url_for(
                "marks.index",
                student_id=selected_student["student_id"],
                course_id=selected_enrollment["course_id"],
            )
        )

    raw_student_id = (request.args.get("student_id") or "").strip()
    raw_course_id = (request.args.get("course_id") or "").strip()
    student_id = int(raw_student_id) if raw_student_id.isdigit() else None
    course_id = int(raw_course_id) if raw_course_id.isdigit() else None

    students, selected_student, enrolled_courses, selected_enrollment, marks_rows, summary = _load_marks_context(
        db, student_id, course_id
    )
    return render_template(
        "marks/index.html",
        active_page="marks",
        students=students,
        selected_student=selected_student,
        enrolled_courses=enrolled_courses,
        selected_enrollment=selected_enrollment,
        marks_rows=marks_rows,
        summary=summary,
        error_alert=error_alert,
    )
