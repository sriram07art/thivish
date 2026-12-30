"""
Students Blueprint: Add, list/search, view profile, edit, and cascade delete.

Routes:
    GET       /students                  -> List students with ID/name search
    GET/POST  /students/new              -> Register a new student (auto STU-1001+ code)
    GET       /students/<id>             -> Full student profile page
    GET       /students/<id>/json        -> JSON endpoint used by the View modal
    GET/POST  /students/<id>/edit        -> Update an existing student record
    POST      /students/<id>/delete      -> Delete student (cascades enrollments/attendance/marks)
"""

import sqlite3
from datetime import date
from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from blueprints.auth import login_required
from db import get_db
from utils.validators import validate_student_form

students_bp = Blueprint("students", __name__, url_prefix="/students")


def _escape_like(term):
    """Escape SQLite LIKE wildcards so search text is always matched literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _get_student_or_404(db, student_id):
    """Fetch a single student row by primary key or abort with HTTP 404."""
    student = db.execute(
        """
        SELECT student_id, student_code, name, date_of_birth, gender,
               email, phone, address, registration_date
        FROM students
        WHERE student_id = ?
        """,
        (student_id,),
    ).fetchone()
    if student is None:
        abort(404, description="The requested student record was not found.")
    return student


@students_bp.route("", methods=["GET"])
@login_required
def list_students():
    """List students filtered optionally by Student ID, student_code, or partial name."""
    db = get_db()
    query = (request.args.get("q") or "").strip()

    if query:
        like_pattern = f"%{_escape_like(query)}%"
        students = db.execute(
            """
            SELECT student_id, student_code, name, email, phone, registration_date
            FROM students
            WHERE student_code LIKE ? ESCAPE '\\'
               OR name LIKE ? ESCAPE '\\'
               OR CAST(student_id AS TEXT) = ?
            ORDER BY student_id ASC
            """,
            (like_pattern, like_pattern, query),
        ).fetchall()
    else:
        students = db.execute(
            """
            SELECT student_id, student_code, name, email, phone, registration_date
            FROM students
            ORDER BY student_id ASC
            """
        ).fetchall()

    return render_template(
        "students/list.html",
        active_page="students",
        students=students,
        search_query=query,
    )


@students_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_student():
    """Display and process the new student registration form."""
    db = get_db()
    today_iso = date.today().isoformat()
    form_values = {
        "name": "",
        "email": "",
        "phone": "",
        "date_of_birth": "",
        "gender": "",
        "address": "",
        "registration_date": today_iso,
    }
    errors = {}

    if request.method == "POST":
        cleaned, errors = validate_student_form(request.form, db=db)
        form_values = {
            "name": request.form.get("name", ""),
            "email": request.form.get("email", ""),
            "phone": request.form.get("phone", ""),
            "date_of_birth": request.form.get("date_of_birth", ""),
            "gender": request.form.get("gender", ""),
            "address": request.form.get("address", ""),
            "registration_date": request.form.get("registration_date", ""),
        }

        if not errors:
            try:
                cursor = db.execute(
                    """
                    INSERT INTO students
                        (name, date_of_birth, gender, email, phone, address, registration_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cleaned["name"],
                        cleaned["date_of_birth"],
                        cleaned["gender"],
                        cleaned["email"],
                        cleaned["phone"],
                        cleaned["address"],
                        cleaned["registration_date"],
                    ),
                )
                new_id = cursor.lastrowid
                student_code = f"STU-{1000 + new_id}"
                db.execute(
                    "UPDATE students SET student_code = ? WHERE student_id = ?",
                    (student_code, new_id),
                )
                db.commit()
                flash(
                    f"Student {cleaned['name']} ({student_code}) registered successfully.",
                    "success",
                )
                return redirect(url_for("students.list_students"))
            except sqlite3.IntegrityError:
                db.rollback()
                errors["email"] = "This email address is already registered."

        return (
            render_template(
                "students/form.html",
                active_page="students",
                mode="create",
                form_values=form_values,
                errors=errors,
                today_iso=today_iso,
            ),
            400,
        )

    return render_template(
        "students/form.html",
        active_page="students",
        mode="create",
        form_values=form_values,
        errors=errors,
        today_iso=today_iso,
    )


@students_bp.route("/<int:student_id>", methods=["GET"])
@login_required
def view_student(student_id):
    """Display full details and enrolled courses for a single student."""
    db = get_db()
    student = _get_student_or_404(db, student_id)
    enrolled_courses = db.execute(
        """
        SELECT c.course_id, c.course_code, c.course_name, c.duration, e.enrolled_at
        FROM enrollments e
        JOIN courses c ON c.course_id = e.course_id
        WHERE e.student_id = ?
        ORDER BY c.course_code ASC
        """,
        (student_id,),
    ).fetchall()

    return render_template(
        "students/detail.html",
        active_page="students",
        student=student,
        enrolled_courses=enrolled_courses,
    )


@students_bp.route("/<int:student_id>/json", methods=["GET"])
@login_required
def view_student_json(student_id):
    """Return a JSON payload of student details for the View Profile modal."""
    db = get_db()
    student = _get_student_or_404(db, student_id)
    courses = db.execute(
        """
        SELECT c.course_code, c.course_name
        FROM enrollments e
        JOIN courses c ON c.course_id = e.course_id
        WHERE e.student_id = ?
        ORDER BY c.course_code ASC
        """,
        (student_id,),
    ).fetchall()

    return jsonify(
        {
            "student_id": student["student_id"],
            "student_code": student["student_code"],
            "name": student["name"],
            "email": student["email"],
            "phone": student["phone"] or "Not provided",
            "date_of_birth": student["date_of_birth"] or "Not provided",
            "gender": student["gender"] or "Not specified",
            "address": student["address"] or "Not provided",
            "registration_date": student["registration_date"],
            "courses": [f"{row['course_code']} — {row['course_name']}" for row in courses],
        }
    )


@students_bp.route("/<int:student_id>/edit", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    """Edit and update an existing student record."""
    db = get_db()
    student = _get_student_or_404(db, student_id)
    today_iso = date.today().isoformat()
    form_values = {
        "name": student["name"],
        "email": student["email"],
        "phone": student["phone"] or "",
        "date_of_birth": student["date_of_birth"] or "",
        "gender": student["gender"] or "",
        "address": student["address"] or "",
        "registration_date": student["registration_date"],
    }
    errors = {}

    if request.method == "POST":
        cleaned, errors = validate_student_form(
            request.form,
            existing_student_id=student_id,
            db=db,
        )
        form_values = {
            "name": request.form.get("name", ""),
            "email": request.form.get("email", ""),
            "phone": request.form.get("phone", ""),
            "date_of_birth": request.form.get("date_of_birth", ""),
            "gender": request.form.get("gender", ""),
            "address": request.form.get("address", ""),
            "registration_date": request.form.get("registration_date", ""),
        }

        if not errors:
            try:
                db.execute(
                    """
                    UPDATE students
                    SET name = ?, date_of_birth = ?, gender = ?,
                        email = ?, phone = ?, address = ?, registration_date = ?
                    WHERE student_id = ?
                    """,
                    (
                        cleaned["name"],
                        cleaned["date_of_birth"],
                        cleaned["gender"],
                        cleaned["email"],
                        cleaned["phone"],
                        cleaned["address"],
                        cleaned["registration_date"],
                        student_id,
                    ),
                )
                db.commit()
                flash("Student record updated successfully.", "success")
                return redirect(url_for("students.list_students"))
            except sqlite3.IntegrityError:
                db.rollback()
                errors["email"] = "This email address is already registered."

        return (
            render_template(
                "students/form.html",
                active_page="students",
                mode="edit",
                student=student,
                form_values=form_values,
                errors=errors,
                today_iso=today_iso,
            ),
            400,
        )

    return render_template(
        "students/form.html",
        active_page="students",
        mode="edit",
        student=student,
        form_values=form_values,
        errors=errors,
        today_iso=today_iso,
    )


@students_bp.route("/<int:student_id>/delete", methods=["POST"])
@login_required
def delete_student(student_id):
    """Delete a student record (cascading enrollments, attendance, and marks)."""
    db = get_db()
    student = _get_student_or_404(db, student_id)
    db.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
    db.commit()
    flash(
        f"Student record {student['name']} ({student['student_code']}) deleted.",
        "success",
    )
    return redirect(url_for("students.list_students"))
