"""
Application configuration for ScholarAdmin — Student Management System.

Reads settings from environment variables (and an optional .env file)
so secrets such as SECRET_KEY are never hardcoded in source files.
"""

import os
from dotenv import load_dotenv

# Base directory of the project repository
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load .env when running locally (does not override real environment variables)
load_dotenv(os.path.join(BASE_DIR, ".env"))

PLACEHOLDER_SECRET = "replace-with-a-64-char-random-hex-string"


def resolve_database_path(raw_path=None):
    """Resolve DATABASE_PATH relative to the project root if not absolute."""
    path = raw_path or os.environ.get("DATABASE_PATH", "scholaradmin.db")
    if not os.path.isabs(path):
        path = os.path.join(BASE_DIR, path)
    return path


class Config:
    """Default configuration suitable for local execution and Gunicorn deployment."""

    TESTING = False
    DEBUG = os.environ.get("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    DATABASE_PATH = resolve_database_path()
    SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

    # Cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0").lower() in (
        "1",
        "true",
        "yes",
    )

    # Host and port for local Flask runner
    HOST = os.environ.get("HOST", "127.0.0.1")
    PORT = int(os.environ.get("PORT", "5000"))

    @staticmethod
    def validate_secret_key(app_config):
        """Ensure a strong non-placeholder SECRET_KEY is present outside tests."""
        secret = app_config.get("SECRET_KEY", "")
        if app_config.get("TESTING"):
            return
        if not secret or secret == PLACEHOLDER_SECRET or len(secret) < 16:
            raise RuntimeError(
                "SECRET_KEY environment variable is missing or insecure. "
                "Copy .env.example to .env and set a random SECRET_KEY generated via: "
                "python -c \"import secrets; print(secrets.token_hex(32))\""
            )


class TestConfig(Config):
    """Isolated configuration used by the automated unittest suite."""

    TESTING = True
    DEBUG = False
    SECRET_KEY = "test-only-ephemeral-secret-key-for-unittest"
    SESSION_COOKIE_SECURE = False
