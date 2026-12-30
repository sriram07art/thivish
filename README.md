# ScholarAdmin — Student Management System

A full-stack college mini project built with **Python, Flask, SQLite, ReportLab, HTML/CSS/JavaScript, and Bootstrap 5**. ScholarAdmin replaces paper registers and disconnected spreadsheets with a secure, single-administrator academic records portal.

## Key Features

- **Admin Authentication & Session Security**: Salted password hashing with Werkzeug, session-based login, `@login_required` route protection, `Cache-Control: no-store` headers on authenticated pages, POST-only logout, and CSRF protection on every state-changing form.
- **Dashboard**: Live KPI cards (Total Students, Total Courses, Attendance Records) and the 5 most recently registered students, with clean zero-data empty states.
- **Students Management**: Auto-generated `STU-1001+` codes, full CRUD, search by Student ID or partial name (parameterized SQL `LIKE`), View Profile modal, and delete confirmation modal cascading enrollments, attendance, and marks.
- **Courses & Enrollments**: Add/edit/delete courses, assign courses to students while blocking duplicate enrollments, view/remove enrollments, and block deleting any course that has attendance or marks records (enforced both in Flask and via SQLite trigger).
- **Attendance Tracking**: Daily Present/Absent pill toggles, idempotent upsert per `(enrollment_id, date)` so re-saving updates rather than duplicates, future-date blocking, saved date history, and automatic percentage (`N/A` when unrecorded).
- **Marks & Results**: Dynamic subject rows with live client-side and authoritative server-side Total, Average, and strict Pass/Fail calculation (`Pass` requires `>= 40` out of `100` in every subject).
- **Reports & PDF Export**: On-screen preview and ReportLab PDF downloads for Student Information, Attendance Summary (by course and date range), and Marks & Results (with XML character escaping and reversed date-range validation).

## Tech Stack

- **Backend**: Python 3.12, Flask 3, Werkzeug, ReportLab, Gunicorn, python-dotenv
- **Database**: SQLite 3 (`PRAGMA foreign_keys = ON`)
- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Bootstrap 5.3, Bootstrap Icons, Instrument Sans

## Project Structure

```text
.
├── app.py                     # Flask app factory and WSGI entry point
├── config.py                  # Environment-driven configuration & SECRET_KEY guard
├── db.py                      # SQLite connection helpers and schema initializer
├── schema.sql                 # Database schema, constraints, indexes, and triggers
├── init_db.py                 # CLI script to initialize SQLite tables
├── create_admin.py            # Interactive CLI to create/update an admin account
├── seed_sample_data.py        # Idempotent sample dataset loader for demos
├── requirements.txt           # Python dependencies (includes gunicorn)
├── Procfile                   # Gunicorn process declaration (web: gunicorn app:app)
├── .env.example               # Environment variable template
├── .gitignore                 # Excludes venv/, .env, *.db, caches, and logs
├── blueprints/                # Modular Flask Blueprints (auth, dashboard, students, courses, attendance, marks, reports)
├── utils/                     # Input validators and ReportLab PDF generators
├── templates/                 # Jinja2 + Bootstrap 5 templates
├── static/                    # Custom CSS design tokens and JS helpers
├── tests/                     # Automated unittest suite (test_app.py)
└── PROJECT_DOCUMENTATION.md   # Complete 14-section academic project report
```

## Prerequisites & Local Setup (VS Code + Chrome)

1. **Create and activate a virtual environment**
   ```bash
   python3 -m venv venv
   # macOS / Linux:
   source venv/bin/activate
   # Windows PowerShell:
   venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Paste the generated 64-character hex string into `SECRET_KEY=` inside `.env`. Keep `FLASK_DEBUG=0` for production (or set `FLASK_DEBUG=1` only during local debugging).

4. **Initialize the SQLite database & create an admin account**
   ```bash
   python init_db.py
   python create_admin.py
   ```
   *(No admin password is ever hardcoded; `create_admin.py` prompts securely via `getpass`.)*

5. **(Optional) Load sample demonstration records**
   ```bash
   python seed_sample_data.py
   ```

6. **Run the application**
   - **Development / Local Flask server**:
     ```bash
     python app.py
     ```
     Open `http://127.0.0.1:5000` in Chrome.
   - **Production WSGI server (Gunicorn)**:
     ```bash
     gunicorn --bind 0.0.0.0:8000 app:app
     ```

## Running Automated Tests

```bash
python -m unittest discover -s tests -v
```

All tests run against an isolated temporary SQLite database and verify authentication, CSRF protection, SQL injection resistance, empty-database behavior, CRUD workflows, business rules, PDF generation, and idempotent seeding.
