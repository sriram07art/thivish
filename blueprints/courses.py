"""
Courses & Enrollments Blueprint.

Routes:
    GET   /courses                                -> Course catalog, add/edit modals, assign panel, active enrollments
    POST  /courses/add                            -> Create a new course (unique course_code)
    POST  /courses/<id>/edit                      -> Update course code, name, or duration
    POST  /courses/<id>/delete                    -> Delete course (blocked if attendance or marks exist)
    POST  /courses/enroll                         -> Assign one or more courses to a student (blocks duplicates)
    POST  /courses/enrollments/<id>/delete        -> Remove a student's enrollment
"""

import sqlite3
from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from blueprints.auth import login_required
from db import get_db
from utils.validators import validate_course_form

courses_bp = Blueprint("courses", __name__, url_prefix="/courses")


def _load_courses_context(db):
    """Fetch courses, students, and active enrollments for rendering courses/list.html."""
    courses = db.execute(
        """
        SELECT
            c.course_id,
            c.course_code,
            c.course_name,
            c.duration,
            COUNT(DISTINCT e.enrollment_id) AS enrolled_count,
            COUNT(DISTINCT a.attendance_id) AS attendance_count,
            COUNT(DISTINCT m.mark_id) AS marks_count
        FROM courses c
        LEFT JOIN enrollments e ON e.course_id = c.course_id
        LEFT JOIN attendance a ON a.enrollment_id = e.enrollment_id
        LEFT JOIN marks m ON m.enrollment_id = e.enrollment_id
        GROUP BY c.course_id
        ORDER BY c.course_code ASC
        """
    ).fetchall()

    students = db.execute(
        """
        SELECT student_id, student_code, name
        FROM students
        ORDER BY student_id ASC
        """
    ).fetchall()

    enrollments = db.execute(
        """
        SELECT
            e.enrollment_id,
            e.enrolled_at,
            s.student_id,
            s.student_code,
            s.name AS student_name,
            c.course_id,
            c.course_code,
            c.course_name
        FROM enrollments e
        JOIN students s ON s.student_id = e.student_id
        JOIN courses c ON c.course_id = e.course_id
        ORDER BY s.student_id ASC, c.course_code ASC
        """
    ).fetchall()

    return courses, students, enrollments


@courses_bp.route("", methods=["GET"])
@login_required
def list_courses():
    """Render the Courses & Enrollments management page."""
    db = get_db()
    courses, students, enrollments = _load_courses_context(db)
    return render_template(
        "courses/list.html",
        active_page="courses",
        courses=courses,
        students=students,
        enrollments=enrollments,
        error_alert=None,
    )


@courses_bp.route("/add", methods=["POST"])
@login_required
def add_course():
    """Add a new course after checking uniqueness and required fields."""
    db = get_db()
    cleaned, errors = validate_course_form(request.form, db=db)

    if errors:
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=" ".join(errors.values()),
            ),
            400,
        )

    try:
        db.execute(
            "INSERT INTO courses (course_code, course_name, duration) VALUES (?, ?, ?)",
            (cleaned["course_code"], cleaned["course_name"], cleaned["duration"]),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=f"Course code '{cleaned['course_code']}' already exists.",
            ),
            400,
        )

    flash(f"Course {cleaned['course_code']} — {cleaned['course_name']} added.", "success")
    return redirect(url_for("courses.list_courses"))


@courses_bp.route("/<int:course_id>/edit", methods=["POST"])
@login_required
def edit_course(course_id):
    """Update an existing course's code, name, or duration."""
    db = get_db()
    course = db.execute("SELECT course_id FROM courses WHERE course_id = ?", (course_id,)).fetchone()
    if course is None:
        abort(404, description="The requested course was not found.")

    cleaned, errors = validate_course_form(request.form, existing_course_id=course_id, db=db)
    if errors:
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=" ".join(errors.values()),
            ),
            400,
        )

    try:
        db.execute(
            """
            UPDATE courses
            SET course_code = ?, course_name = ?, duration = ?
            WHERE course_id = ?
            """,
            (cleaned["course_code"], cleaned["course_name"], cleaned["duration"], course_id),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=f"Course code '{cleaned['course_code']}' already exists.",
            ),
            400,
        )

    flash(f"Course {cleaned['course_code']} updated successfully.", "success")
    return redirect(url_for("courses.list_courses"))


@courses_bp.route("/<int:course_id>/delete", methods=["POST"])
@login_required
def delete_course(course_id):
    """
    Delete a course only if no attendance or marks records exist for it.

    Enforced both here and by the SQLite BEFORE DELETE trigger.
    """
    db = get_db()
    course = db.execute(
        "SELECT course_id, course_code, course_name FROM courses WHERE course_id = ?",
        (course_id,),
    ).fetchone()
    if course is None:
        abort(404, description="The requested course was not found.")

    counts = db.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM attendance a
             JOIN enrollments e ON e.enrollment_id = a.enrollment_id
             WHERE e.course_id = ?) AS att_cnt,
            (SELECT COUNT(*) FROM marks m
             JOIN enrollments e ON e.enrollment_id = m.enrollment_id
             WHERE e.course_id = ?) AS marks_cnt
        """,
        (course_id, course_id),
    ).fetchone()

    if counts["att_cnt"] > 0 or counts["marks_cnt"] > 0:
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=f"Cannot delete {course['course_code']}: remove existing attendance and marks records first.",
            ),
            400,
        )

    try:
        db.execute("DELETE FROM courses WHERE course_id = ?", (course_id,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=f"Cannot delete {course['course_code']}: remove existing attendance and marks records first.",
            ),
            400,
        )

    flash(f"Course {course['course_code']} deleted successfully.", "success")
    return redirect(url_for("courses.list_courses"))


@courses_bp.route("/enroll", methods=["POST"])
@login_required
def enroll_student():
    """Assign one or more courses to a student while blocking duplicate enrollments."""
    db = get_db()
    raw_student_id = (request.form.get("student_id") or "").strip()
    raw_course_ids = [cid.strip() for cid in request.form.getlist("course_id") if cid.strip()]

    if not raw_student_id.isdigit() or not raw_course_ids or any(not c.isdigit() for c in raw_course_ids):
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert="Please select both a valid student and at least one course.",
            ),
            400,
        )

    student_id = int(raw_student_id)
    course_ids = list(dict.fromkeys(int(c) for c in raw_course_ids))

    student = db.execute(
        "SELECT student_id, student_code, name FROM students WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if student is None:
        abort(404, description="Selected student does not exist.")

    added_codes = []
    skipped_codes = []

    for cid in course_ids:
        course = db.execute(
            "SELECT course_id, course_code FROM courses WHERE course_id = ?",
            (cid,),
        ).fetchone()
        if course is None:
            abort(404, description="Selected course does not exist.")

        exists = db.execute(
            "SELECT enrollment_id FROM enrollments WHERE student_id = ? AND course_id = ?",
            (student_id, cid),
        ).fetchone()
        if exists:
            skipped_codes.append(course["course_code"])
        else:
            db.execute(
                "INSERT INTO enrollments (student_id, course_id) VALUES (?, ?)",
                (student_id, cid),
            )
            added_codes.append(course["course_code"])

    if not added_codes and skipped_codes:
        db.rollback()
        courses, students, enrollments = _load_courses_context(db)
        return (
            render_template(
                "courses/list.html",
                active_page="courses",
                courses=courses,
                students=students,
                enrollments=enrollments,
                error_alert=(
                    f"{student['student_code']} ({student['name']}) is already enrolled in "
                    + ", ".join(skipped_codes)
                    + ". Duplicate enrollments are not permitted."
                ),
            ),
            400,
        )

    db.commit()
    msg = f"Enrolled {student['name']} ({student['student_code']}) in {', '.join(added_codes)}."
    if skipped_codes:
        msg += f" Skipped existing enrollment(s): {', '.join(skipped_codes)}."
    flash(msg, "success")
    return redirect(url_for("courses.list_courses"))


@courses_bp.route("/enrollments/<int:enrollment_id>/delete", methods=["POST"])
@login_required
def remove_enrollment(enrollment_id):
    """Remove a specific student-course enrollment."""
    db = get_db()
    row = db.execute(
        """
        SELECT e.enrollment_id, s.student_code, c.course_code
        FROM enrollments e
        JOIN students s ON s.student_id = e.student_id
        JOIN courses c ON c.course_id = e.course_id
        WHERE e.enrollment_id = ?
        """,
        (enrollment_id,),
    ).fetchone()
    if row is None:
        abort(404, description="The requested enrollment was not found.")

    db.execute("DELETE FROM enrollments WHERE enrollment_id = ?", (enrollment_id,))
    db.commit()
    flash(
        f"Removed enrollment for {row['student_code']} in {row['course_code']}.",
        "success",
    )
    return redirect(url_for("courses.list_courses"))
