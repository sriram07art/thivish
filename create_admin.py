"""
Create or update a ScholarAdmin administrator account from the command line.

No admin password is ever hardcoded in the source code; passwords are read
interactively with getpass (or validated securely) and stored using
Werkzeug's salted PBKDF2 password hashing.

Usage:
    python create_admin.py
    python create_admin.py --username admin --full-name "Dr. Rajesh Kumar"
"""

import argparse
import getpass
import sqlite3
from werkzeug.security import generate_password_hash

from config import Config
from db import init_database, open_connection


def create_admin_account(db_path, username, password, full_name="Administrator"):
    """Insert a new admin user or update password/name if the username already exists."""
    clean_username = (username or "").strip()
    clean_full_name = (full_name or "").strip() or clean_username

    if not clean_username or len(clean_username) < 3:
        raise ValueError("Username must be at least 3 characters long.")
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")

    password_hash = generate_password_hash(password)
    conn = open_connection(db_path)
    try:
        existing = conn.execute(
            "SELECT admin_id FROM admin WHERE username = ?",
            (clean_username,),
        ).fetchone()

        if existing:
            conn.execute(
                """
                UPDATE admin
                SET password_hash = ?, full_name = ?
                WHERE admin_id = ?
                """,
                (password_hash, clean_full_name, existing["admin_id"]),
            )
            action = "updated"
        else:
            conn.execute(
                """
                INSERT INTO admin (username, password_hash, full_name)
                VALUES (?, ?, ?)
                """,
                (clean_username, password_hash, clean_full_name),
            )
            action = "created"

        conn.commit()
        return action
    except sqlite3.Error as exc:
        conn.rollback()
        raise RuntimeError(f"Failed to save admin account: {exc}") from exc
    finally:
        conn.close()


def main():
    """Prompt for admin details and store a salted hash in SQLite."""
    parser = argparse.ArgumentParser(description="Create a ScholarAdmin administrator account.")
    parser.add_argument("--username", help="Admin login username")
    parser.add_argument("--full-name", help="Display name shown in the portal top bar")
    args = parser.parse_args()

    # Ensure tables exist before inserting admin account
    init_database(Config.DATABASE_PATH, Config.SCHEMA_PATH)

    username = args.username or input("Admin username (e.g. admin): ").strip()
    full_name = args.full_name or input("Admin display name [Administrator]: ").strip() or "Administrator"

    password = getpass.getpass("Admin password (min 6 characters): ")
    confirm = getpass.getpass("Confirm admin password: ")

    if password != confirm:
        print("Error: Passwords do not match. Admin account was not saved.")
        raise SystemExit(1)

    try:
        action = create_admin_account(Config.DATABASE_PATH, username, password, full_name)
    except ValueError as err:
        print(f"Validation error: {err}")
        raise SystemExit(1)

    print(f"Admin account '{username}' {action} successfully in {Config.DATABASE_PATH}.")


if __name__ == "__main__":
    main()
