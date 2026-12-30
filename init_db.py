"""
Initialize the SQLite database using schema.sql.

Usage:
    python init_db.py
"""

from config import Config
from db import init_database


def main():
    """Initialize the configured SQLite database file."""
    init_database(Config.DATABASE_PATH, Config.SCHEMA_PATH)
    print(f"Database initialized successfully at: {Config.DATABASE_PATH}")


if __name__ == "__main__":
    main()
