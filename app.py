"""
ScholarAdmin — Student Management System Flask Application Entry Point.

Supports:
    - Direct local run: python app.py
    - Production WSGI: gunicorn app:app
    - Unit testing: create_app(TestConfig)
"""

import sys
from flask import Flask, render_template, request
from werkzeug.exceptions import HTTPException

from blueprints.attendance import attendance_bp
from blueprints.auth import auth_bp, generate_csrf_token, validate_csrf_token
from blueprints.courses import courses_bp
from blueprints.dashboard import dashboard_bp
from blueprints.marks import marks_bp
from blueprints.reports import reports_bp
from blueprints.students import students_bp
from config import Config
from db import init_app as init_db_teardown


def create_app(config_class=Config):
    """Create and configure a Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)
    Config.validate_secret_key(app.config)

    # Register SQLite per-request teardown
    init_db_teardown(app)

    # Expose CSRF token helper inside all Jinja templates
    @app.context_processor
    def inject_csrf():
        return {"csrf_token": generate_csrf_token}

    # Validate CSRF token on all POST/PUT/PATCH/DELETE requests
    @app.before_request
    def csrf_protect():
        validate_csrf_token()

    # Prevent browsers from caching protected pages after logout (Back + reload check)
    @app.after_request
    def add_no_cache_headers(response):
        if not request.path.startswith("/static/") and "application/pdf" not in (response.content_type or ""):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    # Register modular Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(marks_bp)
    app.register_blueprint(reports_bp)

    # Friendly error pages
    def _render_error(status_code, title, description):
        return (
            render_template(
                "error.html",
                status_code=status_code,
                title=title,
                description=description,
            ),
            status_code,
        )

    @app.errorhandler(400)
    def handle_bad_request(err):
        desc = getattr(err, "description", "The request could not be processed.")
        return _render_error(400, "Bad Request", desc)

    @app.errorhandler(403)
    def handle_forbidden(err):
        desc = getattr(err, "description", "You do not have permission to access this resource.")
        return _render_error(403, "Access Forbidden", desc)

    @app.errorhandler(404)
    def handle_not_found(err):
        desc = getattr(err, "description", "The requested page or record was not found.")
        return _render_error(404, "Page Not Found", desc)

    @app.errorhandler(500)
    def handle_internal_error(err):
        return _render_error(
            500,
            "Internal Server Error",
            "An unexpected error occurred while processing your request.",
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(err):
        return _render_error(err.code or 500, err.name or "Error", err.description or "Unexpected error.")

    return app


# Instantiate module-level WSGI app for Gunicorn (gunicorn app:app) and direct execution
app = None if "unittest" in sys.modules else create_app(Config)


if __name__ == "__main__":
    if app is None:
        app = create_app(Config)
    app.run(
        host=app.config.get("HOST", "127.0.0.1"),
        port=app.config.get("PORT", 5000),
        debug=app.config.get("DEBUG", False),
    )
