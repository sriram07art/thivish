"""
SQLite database connection and initialization helpers for ScholarAdmin.

Every connection enables PRAGMA foreign_keys = ON so relational constraints
and cascade/restrict rules are strictly enforced at the database layer.
"""

import os
import sqlite3
from flask import current_app, g


def open_connection(db_path):
    """Open a standalone SQLite connection with foreign keys and Row factory enabled."""
    parent_dir = os.path.dirname(db_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def get_db():
    """Return the per-request SQLite connection stored on Flask's g object."""
    if "db" not in g:
        g.db = open_connection(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(exception=None):
    """Close the per-request SQLite connection at teardown."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_database(db_path, schema_path):
    """Create tables, triggers, and indexes defined in schema.sql idempotently."""
    with open(schema_path, "r", encoding="utf-8") as schema_file:
        schema_sql = schema_file.read()

    conn = open_connection(db_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


def init_app(app):
    """Register database teardown hook with the Flask application."""
    app.teardown_appcontext(close_db)
