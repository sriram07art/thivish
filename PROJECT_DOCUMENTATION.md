# Project Documentation — ScholarAdmin (Student Management System)

**Stack:** HTML5, CSS3, JavaScript, Bootstrap 5, Python 3, Flask, SQLite, ReportLab, Gunicorn  
**Database Engine:** SQLite (`PRAGMA foreign_keys = ON`)

---

## 1. Abstract

ScholarAdmin is a focused, single-administrator web-based **Student Management System** developed as a Python full-stack mini project. In small educational departments and colleges, maintaining student registrations, course enrollments, daily attendance registers, and examination marks across paper logs or standalone spreadsheets causes slow record lookup, duplicate entries, calculation errors, and poor access control. ScholarAdmin centralizes all academic records into a relational SQLite database served through a modular Flask application with a clean Bootstrap 5 interface. The system enforces server-side and client-side validation, Werkzeug password hashing, session-based access control, CSRF protection, automated attendance percentage and Pass/Fail evaluation (`>= 40/100` in every subject), and instant downloadable PDF reporting powered by ReportLab.

---

## 2. Introduction

Managing academic records accurately is essential for institutional administration. Even a small institution handles hundreds of attendance entries and multi-subject exam scores each semester. Manually computing attendance eligibility percentages (`Present / Recorded × 100`) and checking subject-wise pass conditions across spreadsheets is repetitive and error-prone.

ScholarAdmin provides one unified web portal where an authenticated administrator can:
- Register, search, inspect, update, and remove student records.
- Define courses and assign courses to students without duplicate enrollments.
- Mark daily Present/Absent attendance with idempotent update support and future-date protection.
- Record and update subject-wise marks with automatic Total, Average, and Pass/Fail computation.
- Monitor live summary metrics on the Dashboard and export clean PDF reports.

---

## 3. Existing System

In traditional manual or spreadsheet-based workflows:
1. **Slow Retrieval**: Finding a student's contact details, course enrollments, or attendance history requires flipping through registers or opening multiple files.
2. **Manual Calculations**: Percentages, totals, averages, and pass/fail verdicts are computed manually, introducing human arithmetic mistakes.
3. **Data Redundancy & Inconsistency**: Updating a student's phone number or email in one sheet leaves stale copies in attendance or marks sheets.
4. **Weak Security & Integrity**: Unprotected spreadsheets lack password hashing, role enforcement, referential integrity, and deletion safeguards (such as preventing deletion of an active course with existing marks).
5. **Formatting Effort for Reports**: Generating printable student, attendance, or result summaries requires manual re-formatting.

---

## 4. Proposed System

The proposed **ScholarAdmin** web application solves these limitations using a three-tier architecture:
- **Centralized Relational Storage**: Six normalized SQLite tables (`admin`, `students`, `courses`, `enrollments`, `attendance`, `marks`) connected by primary and foreign keys with `PRAGMA foreign_keys = ON`.
- **Automated Business Rules**:
  - Auto-generated unique student codes (`STU-1001+`) and normalized unique email/course codes.
  - Duplicate enrollment prevention via `UNIQUE(student_id, course_id)`.
  - Course delete protection when attendance or marks records exist (enforced in Flask and SQLite trigger).
  - Attendance upsert per `(enrollment_id, date)` and strict blocking of future attendance dates.
  - Dynamic marks entry (`0–100` validated) with server-side Total, Average, and strict Pass/Fail evaluation.
- **Instant PDF Export**: ReportLab generates formatted, XML-escaped PDF reports directly from live SQLite queries.
- **Security Hardening**: Salted password hashing, CSRF tokens on all POST forms, parameterized SQL queries (`?`), environment-driven `SECRET_KEY`, and `no-store` cache headers.

---

## 5. Objectives

1. Digitize and centralize student, course, enrollment, attendance, and marks records in SQLite.
2. Eliminate manual calculation errors for attendance percentages, totals, averages, and Pass/Fail results.
3. Restrict all administrative operations to an authenticated administrator session.
4. Enforce strict data integrity using database constraints, server-side validators, and CSRF protection.
5. Deliver a clean, responsive Bootstrap 5 UI tested in Chrome alongside automated `unittest` verification and ReportLab PDF reporting.

---

## 6. Hardware and Software Requirements

### 6.1 Hardware Requirements (Minimum)

| Component | Requirement |
| :--- | :--- |
| Processor | Dual-core 1.8 GHz or higher |
| RAM | 4 GB |
| Storage | 1 GB free disk space |
| Display | 1366 × 768 resolution or higher |
| Peripherals | Keyboard and mouse |

### 6.2 Software Requirements

| Component | Specification |
| :--- | :--- |
| Operating System | Windows 10/11, Linux (Ubuntu 24.04), or macOS |
| Backend Runtime | Python 3.12 with Flask 3 |
| Security & WSGI | Werkzeug, python-dotenv, Gunicorn |
| Database | SQLite 3 (`sqlite3` standard library) |
| PDF Generation | ReportLab 4 |
| Frontend | HTML5, CSS3, JavaScript (ES6), Bootstrap 5.3, Bootstrap Icons |
| IDE / Browser | Visual Studio Code / Google Chrome |

---

## 7. System Architecture

ScholarAdmin uses a **Three-Tier Modular Architecture** separating browser presentation, Flask Blueprint business logic, and SQLite relational persistence:

```mermaid
flowchart TD
    B["Presentation Layer<br/>HTML5, CSS3, JS, Bootstrap 5 (Chrome)"]
    A["Application Layer (Flask Blueprints)<br/>auth | dashboard | students | courses | attendance | marks | reports"]
    V["Validation & PDF Layer<br/>validators.py | pdf_generator.py (ReportLab)"]
    D["Data Layer<br/>SQLite Database (PRAGMA foreign_keys = ON)"]

    B -- "HTTP Requests + CSRF Token" --> A
    A -- "Rendered Jinja2 HTML / PDF Bytes" --> B
    A --> V
    A -- "Parameterized SQL Queries (?)" --> D
    D -- "sqlite3.Row Records" --> A
```

---

## 8. Data Flow Diagrams (DFD)

### 8.1 Level 0 — Context Diagram

```mermaid
flowchart LR
    Admin["Administrator"]
    SMS(("ScholarAdmin<br/>Student Management System"))

    Admin -- "Credentials, Student/Course/Attendance/Marks Inputs" --> SMS
    SMS -- "Dashboard KPIs, Validation Feedback, Report Previews & PDFs" --> Admin
```

### 8.2 Level 1 — Modular Data Flow

```mermaid
flowchart LR
    Admin["Administrator"]

    P1(("1.0<br/>Admin Auth"))
    P2(("2.0<br/>Manage Students"))
    P3(("3.0<br/>Manage Courses & Enrollments"))
    P4(("4.0<br/>Mark Attendance"))
    P5(("5.0<br/>Manage Marks"))
    P6(("6.0<br/>Reports & PDF Export"))

    D1[("D1: admin")]
    D2[("D2: students")]
    D3[("D3: courses & enrollments")]
    D4[("D4: attendance")]
    D5[("D5: marks")]

    Admin --> P1 --> D1
    Admin --> P2 --> D2
    Admin --> P3 --> D3
    D2 --> P3
    Admin --> P4 --> D4
    D3 --> P4
    Admin --> P5 --> D5
    D3 --> P5
    Admin --> P6
    D2 --> P6
    D3 --> P6
    D4 --> P6
    D5 --> P6
```

---

## 9. Entity Relationship (ER) Diagram

```mermaid
erDiagram
    ADMIN {
        INTEGER admin_id PK
        TEXT username UK
        TEXT password_hash
        TEXT full_name
        TEXT created_at
    }

    STUDENTS {
        INTEGER student_id PK
        TEXT student_code UK
        TEXT name
        TEXT date_of_birth
        TEXT gender
        TEXT email UK
        TEXT phone
        TEXT address
        TEXT registration_date
        TEXT created_at
    }

    COURSES {
        INTEGER course_id PK
        TEXT course_code UK
        TEXT course_name
        TEXT duration
    }

    ENROLLMENTS {
        INTEGER enrollment_id PK
        INTEGER student_id FK
        INTEGER course_id FK
        TEXT enrolled_at
    }

    ATTENDANCE {
        INTEGER attendance_id PK
        INTEGER enrollment_id FK
        TEXT date
        TEXT status
    }

    MARKS {
        INTEGER mark_id PK
        INTEGER enrollment_id FK
        TEXT subject
        REAL marks_obtained
    }

    STUDENTS ||--o{ ENROLLMENTS : "enrolls via"
    COURSES ||--o{ ENROLLMENTS : "assigned in"
    ENROLLMENTS ||--o{ ATTENDANCE : "tracks"
    ENROLLMENTS ||--o{ MARKS : "records"
```

---

## 10. Database Design (Data Dictionary)

Referential integrity is enforced on every SQLite connection via `PRAGMA foreign_keys = ON;`. Totals, averages, percentages, and Pass/Fail results are computed dynamically at read time rather than duplicated in tables.

### 10.1 `admin`
| Column | Type | Constraints |
| :--- | :--- | :--- |
| `admin_id` | INTEGER | `PRIMARY KEY AUTOINCREMENT` |
| `username` | TEXT | `NOT NULL UNIQUE COLLATE NOCASE` |
| `password_hash` | TEXT | `NOT NULL` (Werkzeug salted hash) |
| `full_name` | TEXT | `NOT NULL DEFAULT 'Administrator'` |
| `created_at` | TEXT | `NOT NULL DEFAULT (datetime('now'))` |

### 10.2 `students`
| Column | Type | Constraints |
| :--- | :--- | :--- |
| `student_id` | INTEGER | `PRIMARY KEY AUTOINCREMENT` |
| `student_code` | TEXT | `UNIQUE` (`STU-1001+` generated on insert) |
| `name` | TEXT | `NOT NULL` |
| `date_of_birth` | TEXT | Optional ISO date (`YYYY-MM-DD`, not future) |
| `gender` | TEXT | Optional (`Female`, `Male`, `Other`) |
| `email` | TEXT | `NOT NULL UNIQUE COLLATE NOCASE` |
| `phone` | TEXT | Optional validated 10-digit number |
| `address` | TEXT | Optional text |
| `registration_date` | TEXT | `NOT NULL` ISO date (`<= today`) |
| `created_at` | TEXT | `NOT NULL DEFAULT (datetime('now'))` |

### 10.3 `courses`
| Column | Type | Constraints |
| :--- | :--- | :--- |
| `course_id` | INTEGER | `PRIMARY KEY AUTOINCREMENT` |
| `course_code` | TEXT | `NOT NULL UNIQUE COLLATE NOCASE` |
| `course_name` | TEXT | `NOT NULL` |
| `duration` | TEXT | Optional (e.g., `16 Weeks`) |

### 10.4 `enrollments`
| Column | Type | Constraints |
| :--- | :--- | :--- |
| `enrollment_id` | INTEGER | `PRIMARY KEY AUTOINCREMENT` |
| `student_id` | INTEGER | `NOT NULL FK -> students(student_id) ON DELETE CASCADE` |
| `course_id` | INTEGER | `NOT NULL FK -> courses(course_id) ON DELETE CASCADE` |
| `enrolled_at` | TEXT | `NOT NULL DEFAULT (date('now'))` |
| *Table Constraint* | — | `UNIQUE (student_id, course_id)` |

### 10.5 `attendance`
| Column | Type | Constraints |
| :--- | :--- | :--- |
| `attendance_id` | INTEGER | `PRIMARY KEY AUTOINCREMENT` |
| `enrollment_id` | INTEGER | `NOT NULL FK -> enrollments(enrollment_id) ON DELETE CASCADE` |
| `date` | TEXT | `NOT NULL` ISO date (`<= today`) |
| `status` | TEXT | `NOT NULL CHECK (status IN ('Present', 'Absent'))` |
| *Table Constraint* | — | `UNIQUE (enrollment_id, date)` |

### 10.6 `marks`
| Column | Type | Constraints |
| :--- | :--- | :--- |
| `mark_id` | INTEGER | `PRIMARY KEY AUTOINCREMENT` |
| `enrollment_id` | INTEGER | `NOT NULL FK -> enrollments(enrollment_id) ON DELETE CASCADE` |
| `subject` | TEXT | `NOT NULL COLLATE NOCASE` |
| `marks_obtained` | REAL | `NOT NULL CHECK (marks_obtained >= 0 AND marks_obtained <= 100)` |
| *Table Constraint* | — | `UNIQUE (enrollment_id, subject)` |

### 10.7 Database Trigger
`prevent_course_delete_with_records` (`BEFORE DELETE ON courses`) raises an `ABORT` error if any row exists in `attendance` or `marks` linked to that course via `enrollments`.

---

## 11. User Interface Screenshot Placeholders

Capture and insert high-resolution Google Chrome screenshots (`1366×768` or `1280×800`) into the placeholders below before final submission:

1. **Screenshot 1 — Admin Login Screen (`/login`)**:  
   `[Insert Screenshot: Split-panel login screen showing brand showcase, password visibility toggle, and error alert handling]`
2. **Screenshot 2 — Dashboard (`/dashboard`)**:  
   `[Insert Screenshot: Dashboard displaying Total Students, Total Courses, Attendance Records KPIs, and Recent Student Registrations]`
3. **Screenshot 3 — Students Directory (`/students`)**:  
   `[Insert Screenshot: Searchable student directory table with View Profile modal and Delete Confirmation modal]`
4. **Screenshot 4 — Student Registration / Edit Form (`/students/new`)**:  
   `[Insert Screenshot: Two-column student form showing inline validation errors and clean Bootstrap styling]`
5. **Screenshot 5 — Courses & Enrollments (`/courses`)**:  
   `[Insert Screenshot: Course catalog, Add/Edit modals, Assign Course panel, Active Enrollments, and delete restriction alert]`
6. **Screenshot 6 — Daily Attendance (`/attendance`)**:  
   `[Insert Screenshot: Course/date selector, green Present / red Absent pills, history table, and N/A percentage fallback]`
7. **Screenshot 7 — Marks & Results (`/marks`)**:  
   `[Insert Screenshot: Dynamic subject marks entry table with live Total, Average, and Pass/Fail summary card]`
8. **Screenshot 8 — Reports & PDF Export (`/reports`)**:  
   `[Insert Screenshot: Report filter bar, on-screen preview table, and opened ReportLab PDF document in Chrome]`

---

## 12. Testing (Test Case Table)

Verified via automated `unittest` (`tests/test_app.py`) and end-to-end Chrome/Gunicorn execution against a real SQLite backend:

| ID | Test Case & Input | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| TC-01 | Valid admin login | Dashboard opens | Redirected to `/dashboard` with session created | Pass |
| TC-02 | Wrong password on login | Generic error shown | HTTP 401 with generic error alert on `/login` | Pass |
| TC-03 | Open `/dashboard` without login | Redirect to `/login` | HTTP 302 redirect to `/login?next=/dashboard` | Pass |
| TC-04 | POST `/logout`, then open `/dashboard` | Login required | Session cleared; redirected to `/login` (`no-store`) | Pass |
| TC-05 | Add student with valid data | Record saved with `STU-` ID | Saved as `STU-1001+` and displayed in table | Pass |
| TC-06 | Add student with blank name | Validation error | HTTP 400 with inline & banner validation errors | Pass |
| TC-07 | Add duplicate email (case-insensitive) | Record rejected | HTTP 400 `"This email address is already registered."` | Pass |
| TC-08 | Search student by ID (`STU-1001`) | Matching student shown | Single matching row returned | Pass |
| TC-09 | Search student by partial name (`Aar`) | Matches listed | Matching students displayed | Pass |
| TC-10 | Update student phone number | New value shown | Updated phone persisted and displayed | Pass |
| TC-11 | Delete student and confirm | Record & children removed | Student, enrollments, attendance, marks cascaded | Pass |
| TC-12 | Delete student modal -> Cancel | Record kept | Modal closed; student count unchanged | Pass |
| TC-13 | Add duplicate course code | Rejected | HTTP 400 `"Course code ... already exists."` | Pass |
| TC-14 | Assign course to student | Enrollment listed | Added to Active Enrollments table | Pass |
| TC-15 | Assign same course to same student again | Rejected | HTTP 400 `"Duplicate enrollments are not permitted."` | Pass |
| TC-16 | Save daily attendance | Entries stored | Saved in `attendance` and shown in history | Pass |
| TC-17 | Save same course & date again | Updated, not duplicated | Upsert updated status in-place (1 row per date) | Pass |
| TC-18 | Choose future attendance date | Rejected | Blocked client-side and server-side (HTTP 400) | Pass |
| TC-19 | 3 Present out of 4 recorded days | `75.0%` | Displayed `3 / 4 days` and `75.0%` | Pass |
| TC-20 | Enrolled student with 0 attendance rows | `N/A` shown | Displayed `0 / 0 days` and `N/A` | Pass |
| TC-21 | Enter marks `105` | Rejected | Rejected client-side and server-side (HTTP 400) | Pass |
| TC-22 | Enter marks `-1` | Rejected | Rejected server-side (HTTP 400) | Pass |
| TC-23 | Marks `60, 70, 80` | Total 210, Avg 70.0%, Pass | Computed `210.0 / 300`, `70.0%`, `Pass` | Pass |
| TC-24 | Marks `90, 39, 80` (and `95, 39`) | Overall `Fail` | Computed `Fail` because one subject `< 40` | Pass |
| TC-25 | Marks `40, 80` (boundary 40) | Subject & overall `Pass` | `40` evaluated as `Pass` | Pass |
| TC-26 | Dashboard counts after adding records | Counts update dynamically | Live counts reflected exact DB totals | Pass |
| TC-27 | Download PDF reports (`student`, `attendance`, `marks`) | Valid `%PDF-` file | Returned `application/pdf` starting with `%PDF-` | Pass |
| TC-28 | Report with reversed dates (`start > end`) | Validation error | HTTP 400 `"Start date must not be after end date."` | Pass |
| TC-29 | Submit POST form without CSRF token | Request refused | HTTP 400 Bad Request | Pass |
| TC-30 | SQL payload `' OR '1'='1` in search box | Treated as plain text | 0 rows matched; no SQL error or data leak | Pass |

---

## 13. Conclusion

ScholarAdmin successfully fulfills all functional, security, and academic requirements specified in the SRS. By combining Flask Blueprints, SQLite relational constraints, Werkzeug cryptography, CSRF validation, and ReportLab PDF generation inside a responsive Bootstrap 5 UI, the system provides a reliable, maintainable, and production-ready foundation for small institutional administration.

---

## 14. Future Enhancements

1. **Role-Based Student & Faculty Portals**: Separate read-only student login and faculty attendance/marks entry roles.
2. **Automated Low-Attendance Alerts**: Email/SMS notifications when a student's attendance falls below the 75% threshold.
3. **Spreadsheet & Bulk Import/Export**: CSV/Excel import for student rosters and bulk marks sheets.
4. **Cloud Deployment & Managed PostgreSQL**: Migrate SQLite connection layer to managed PostgreSQL behind HTTPS on a cloud platform.
