"""
Authentication, session protection, and CSRF utilities for ScholarAdmin.

Routes:
    GET/POST /login  -> Admin sign-in with Werkzeug password hash verification
    POST     /logout -> CSRF-protected session clear and redirect to login
"""

import hmac
import secrets
from functools import wraps
from urllib.parse import urlparse
from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from db import get_db

auth_bp = Blueprint("auth", __name__)


def generate_csrf_token():
    """Return the session's CSRF token, generating a cryptographic token if absent."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


def validate_csrf_token():
    """Verify CSRF token on all state-changing HTTP requests (POST/PUT/PATCH/DELETE)."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        session_token = session.get("_csrf_token")
        submitted_token = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
        if (
            not session_token
            or not submitted_token
            or not hmac.compare_digest(str(session_token), str(submitted_token))
        ):
            abort(400, description="Invalid or missing CSRF token. Please refresh the page and try again.")


def is_safe_next_url(target):
    """Ensure post-login redirects stay strictly within the same application origin."""
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/") and not target.startswith("//")


def login_required(view_func):
    """Protect management routes so unauthenticated requests redirect to /login."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_id"):
            next_target = request.full_path.rstrip("?") if request.query_string else request.path
            return redirect(url_for("auth.login", next=next_target))
        return view_func(*args, **kwargs)

    return wrapped_view


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Render and process the administrator login form."""
    if session.get("admin_id"):
        return redirect(url_for("dashboard.index"))

    error_message = None
    field_errors = {}
    entered_username = ""

    if request.method == "POST":
        entered_username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not entered_username:
            field_errors["username"] = "Username is required."
        if not password:
            field_errors["password"] = "Password is required."

        if not field_errors:
            db = get_db()
            admin = db.execute(
                "SELECT admin_id, username, password_hash, full_name FROM admin WHERE username = ?",
                (entered_username,),
            ).fetchone()

            # Use a single generic message whether username or password is wrong
            if admin and check_password_hash(admin["password_hash"], password):
                session.clear()
                session["_csrf_token"] = secrets.token_urlsafe(32)
                session["admin_id"] = admin["admin_id"]
                session["admin_username"] = admin["username"]
                session["admin_full_name"] = admin["full_name"] or admin["username"]

                next_url = request.form.get("next") or request.args.get("next")
                if is_safe_next_url(next_url):
                    return redirect(next_url)
                return redirect(url_for("dashboard.index"))

            error_message = "Invalid username or password. Please verify your administrator credentials and try again."

        return (
            render_template(
                "auth/login.html",
                error_message=error_message,
                field_errors=field_errors,
                entered_username=entered_username,
                next_url=request.form.get("next") or request.args.get("next", ""),
            ),
            401,
        )

    return render_template(
        "auth/login.html",
        error_message=error_message,
        field_errors=field_errors,
        entered_username=entered_username,
        next_url=request.args.get("next", ""),
    )


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """Clear the admin session and redirect to the login page."""
    session.clear()
    flash("You have been signed out safely.", "success")
    return redirect(url_for("auth.login"))
