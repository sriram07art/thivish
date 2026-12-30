-- ScholarAdmin — Student Management System Database Schema
-- SQLite schema aligned with the SRS Data Dictionary and ER Diagram.
-- Always enable foreign key enforcement on every connection.

PRAGMA foreign_keys = ON;

-- 1. Admin: Single-administrator login credentials (salted Werkzeug password hash)
CREATE TABLE IF NOT EXISTS admin (
    admin_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL DEFAULT 'Administrator',
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. Students: Core student profile records
CREATE TABLE IF NOT EXISTS students (
    student_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code      TEXT UNIQUE,
    name              TEXT NOT NULL,
    date_of_birth     TEXT,
    gender            TEXT,
    email             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone             TEXT,
    address           TEXT,
    registration_date TEXT NOT NULL,
    created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 3. Courses: Academic courses offered by the institution
CREATE TABLE IF NOT EXISTS courses (
    course_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code TEXT NOT NULL UNIQUE COLLATE NOCASE,
    course_name TEXT NOT NULL,
    duration    TEXT
);

-- 4. Enrollments: Many-to-many link between Students and Courses
--    Deleting a student removes their enrollments (and cascaded attendance/marks).
CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    INTEGER NOT NULL,
    course_id     INTEGER NOT NULL,
    enrolled_at   TEXT NOT NULL DEFAULT (date('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE,
    UNIQUE (student_id, course_id)
);

-- 5. Attendance: One daily Present/Absent record per enrollment (student + course + date)
CREATE TABLE IF NOT EXISTS attendance (
    attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
    enrollment_id INTEGER NOT NULL,
    date          TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('Present', 'Absent')),
    FOREIGN KEY (enrollment_id) REFERENCES enrollments(enrollment_id) ON DELETE CASCADE,
    UNIQUE (enrollment_id, date)
);

-- 6. Marks: Numeric subject scores (0 to 100) per enrollment
CREATE TABLE IF NOT EXISTS marks (
    mark_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    enrollment_id  INTEGER NOT NULL,
    subject        TEXT NOT NULL COLLATE NOCASE,
    marks_obtained REAL NOT NULL CHECK (marks_obtained >= 0 AND marks_obtained <= 100),
    FOREIGN KEY (enrollment_id) REFERENCES enrollments(enrollment_id) ON DELETE CASCADE,
    UNIQUE (enrollment_id, subject)
);

-- Business Rule Trigger: Block deleting a course if any attendance or marks exist
CREATE TRIGGER IF NOT EXISTS prevent_course_delete_with_records
BEFORE DELETE ON courses
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'Cannot delete course: existing attendance records must be removed first.')
    WHERE EXISTS (
        SELECT 1
        FROM attendance a
        JOIN enrollments e ON e.enrollment_id = a.enrollment_id
        WHERE e.course_id = OLD.course_id
    );

    SELECT RAISE(ABORT, 'Cannot delete course: existing marks records must be removed first.')
    WHERE EXISTS (
        SELECT 1
        FROM marks m
        JOIN enrollments e ON e.enrollment_id = m.enrollment_id
        WHERE e.course_id = OLD.course_id
    );
END;

-- Indexes for fast search and reporting
CREATE INDEX IF NOT EXISTS idx_students_name ON students(name);
CREATE INDEX IF NOT EXISTS idx_students_code ON students(student_code);
CREATE INDEX IF NOT EXISTS idx_enrollments_student ON enrollments(student_id);
CREATE INDEX IF NOT EXISTS idx_enrollments_course ON enrollments(course_id);
CREATE INDEX IF NOT EXISTS idx_attendance_enrollment_date ON attendance(enrollment_id, date);
CREATE INDEX IF NOT EXISTS idx_marks_enrollment ON marks(enrollment_id);
