"""
Dashboard Blueprint: Summary counts and recent student registrations.

Routes:
    GET /          -> Redirects to /dashboard (or /login via @login_required)
    GET /dashboard -> Displays live counts (students, courses, attendance) and 5 latest students
"""

from flask import Blueprint, redirect, render_template, url_for

from blueprints.auth import login_required
from db import get_db

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/", methods=["GET"])
@login_required
def root():
    """Redirect application root to the protected dashboard."""
    return redirect(url_for("dashboard.index"))


@dashboard_bp.route("/dashboard", methods=["GET"])
@login_required
def index():
    """Render summary KPI counts and the 5 most recently registered students."""
    db = get_db()

    counts = db.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM students) AS total_students,
            (SELECT COUNT(*) FROM courses) AS total_courses,
            (SELECT COUNT(*) FROM attendance) AS total_attendance
        """
    ).fetchone()

    recent_students = db.execute(
        """
        SELECT
            s.student_id,
            s.student_code,
            s.name,
            s.email,
            s.registration_date,
            GROUP_CONCAT(c.course_code || ' ' || c.course_name, ' | ') AS enrolled_courses
        FROM students s
        LEFT JOIN enrollments e ON e.student_id = s.student_id
        LEFT JOIN courses c ON c.course_id = e.course_id
        GROUP BY s.student_id
        ORDER BY s.registration_date DESC, s.student_id DESC
        LIMIT 5
        """
    ).fetchall()

    return render_template(
        "dashboard/dashboard.html",
        active_page="dashboard",
        total_students=counts["total_students"],
        total_courses=counts["total_courses"],
        total_attendance=counts["total_attendance"],
        recent_students=recent_students,
    )
