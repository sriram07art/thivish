"""
Idempotently populate ScholarAdmin with sample academic records for demonstration.

Does NOT create any admin account or password (use create_admin.py separately).
Running this script multiple times will not create duplicate students, courses,
enrollments, attendance, or marks.

Usage:
    python seed_sample_data.py
"""

from datetime import date, timedelta

from config import Config
from db import init_database, open_connection


def seed_database(db_path):
    """Insert sample students, courses, enrollments, attendance, and marks idempotently."""
    today = date.today()
    conn = open_connection(db_path)

    try:
        # 1. Sample Students
        sample_students = [
            (
                "Aarav Sharma",
                "2005-03-15",
                "Male",
                "aarav.sharma@college.edu",
                "9876543210",
                "12 MG Road, Bengaluru",
                (today - timedelta(days=12)).isoformat(),
            ),
            (
                "Priya Nair",
                "2005-07-22",
                "Female",
                "priya.nair@college.edu",
                "9823456781",
                "44 Marine Drive, Kochi",
                (today - timedelta(days=10)).isoformat(),
            ),
            (
                "Rohan Verma",
                "2004-11-08",
                "Male",
                "rohan.verma@college.edu",
                "9711233445",
                "19 Civil Lines, Jaipur",
                (today - timedelta(days=7)).isoformat(),
            ),
            (
                "Sneha Patel",
                "2005-01-30",
                "Female",
                "sneha.patel@college.edu",
                "9900122334",
                "8 Navrangpura, Ahmedabad",
                (today - timedelta(days=4)).isoformat(),
            ),
            (
                "Vikram Iyer",
                "2005-09-12",
                "Male",
                "vikram.iyer@college.edu",
                "9845011223",
                "25 Besant Nagar, Chennai",
                (today - timedelta(days=2)).isoformat(),
            ),
        ]

        student_ids = {}
        for name, dob, gender, email, phone, addr, reg_date in sample_students:
            existing = conn.execute(
                "SELECT student_id, student_code FROM students WHERE email = ?",
                (email,),
            ).fetchone()
            if existing:
                student_ids[email] = existing["student_id"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO students
                        (name, date_of_birth, gender, email, phone, address, registration_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (name, dob, gender, email, phone, addr, reg_date),
                )
                sid = cur.lastrowid
                code = f"STU-{1000 + sid}"
                conn.execute(
                    "UPDATE students SET student_code = ? WHERE student_id = ?",
                    (code, sid),
                )
                student_ids[email] = sid

        # 2. Sample Courses
        sample_courses = [
            ("CS-101", "Data Structures", "16 Weeks"),
            ("CS-102", "Database Systems", "16 Weeks"),
            ("CS-103", "Web Engineering", "12 Weeks"),
            ("MA-101", "Discrete Mathematics", "14 Weeks"),
        ]
        course_ids = {}
        for code, cname, duration in sample_courses:
            existing = conn.execute(
                "SELECT course_id FROM courses WHERE course_code = ?",
                (code,),
            ).fetchone()
            if existing:
                course_ids[code] = existing["course_id"]
            else:
                cur = conn.execute(
                    "INSERT INTO courses (course_code, course_name, duration) VALUES (?, ?, ?)",
                    (code, cname, duration),
                )
                course_ids[code] = cur.lastrowid

        # 3. Sample Enrollments (9 records)
        enrollment_pairs = [
            ("aarav.sharma@college.edu", "CS-101"),
            ("aarav.sharma@college.edu", "MA-101"),
            ("priya.nair@college.edu", "CS-101"),
            ("priya.nair@college.edu", "CS-102"),
            ("rohan.verma@college.edu", "CS-101"),
            ("rohan.verma@college.edu", "CS-103"),
            ("sneha.patel@college.edu", "CS-102"),
            ("sneha.patel@college.edu", "MA-101"),
            ("vikram.iyer@college.edu", "CS-101"),
        ]
        enrollment_ids = {}
        for email, ccode in enrollment_pairs:
            sid = student_ids[email]
            cid = course_ids[ccode]
            conn.execute(
                "INSERT OR IGNORE INTO enrollments (student_id, course_id) VALUES (?, ?)",
                (sid, cid),
            )
            row = conn.execute(
                "SELECT enrollment_id FROM enrollments WHERE student_id = ? AND course_id = ?",
                (sid, cid),
            ).fetchone()
            enrollment_ids[(email, ccode)] = row["enrollment_id"]

        # 4. Sample Attendance (30 records across CS-101 & CS-102 past dates)
        attendance_entries = []
        # Aarav CS-101: 4/4 Present (100%), Priya CS-101: 3/4 Present (75%), Rohan CS-101: 2/4 Present (50%)
        for offset, st in [(5, "Present"), (4, "Present"), (3, "Present"), (2, "Present")]:
            attendance_entries.append((enrollment_ids[("aarav.sharma@college.edu", "CS-101")], (today - timedelta(days=offset)).isoformat(), st))
        for offset, st in [(5, "Present"), (4, "Absent"), (3, "Present"), (2, "Present")]:
            attendance_entries.append((enrollment_ids[("priya.nair@college.edu", "CS-101")], (today - timedelta(days=offset)).isoformat(), st))
        for offset, st in [(5, "Present"), (4, "Absent"), (3, "Absent"), (2, "Present")]:
            attendance_entries.append((enrollment_ids[("rohan.verma@college.edu", "CS-101")], (today - timedelta(days=offset)).isoformat(), st))
        # Sneha CS-102 & Priya CS-102 (6 records each = 12) + Aarav MA-101 (3) + Sneha MA-101 (3) = 30 total
        for offset, st in [(6, "Present"), (5, "Present"), (4, "Present"), (3, "Present"), (2, "Absent"), (1, "Present")]:
            attendance_entries.append((enrollment_ids[("sneha.patel@college.edu", "CS-102")], (today - timedelta(days=offset)).isoformat(), st))
        for offset, st in [(6, "Present"), (5, "Present"), (4, "Absent"), (3, "Present"), (2, "Present"), (1, "Present")]:
            attendance_entries.append((enrollment_ids[("priya.nair@college.edu", "CS-102")], (today - timedelta(days=offset)).isoformat(), st))
        for offset, st in [(4, "Present"), (3, "Present"), (2, "Present")]:
            attendance_entries.append((enrollment_ids[("aarav.sharma@college.edu", "MA-101")], (today - timedelta(days=offset)).isoformat(), st))
        for offset, st in [(4, "Present"), (3, "Absent"), (2, "Present")]:
            attendance_entries.append((enrollment_ids[("sneha.patel@college.edu", "MA-101")], (today - timedelta(days=offset)).isoformat(), st))

        for eid, att_date, status in attendance_entries:
            conn.execute(
                """
                INSERT INTO attendance (enrollment_id, date, status)
                VALUES (?, ?, ?)
                ON CONFLICT(enrollment_id, date) DO UPDATE SET status = excluded.status
                """,
                (eid, att_date, status),
            )

        # 5. Sample Marks (9 rows: Aarav Pass, Priya Pass, Rohan Fail due to 31 in Trees & Graphs)
        marks_entries = [
            (enrollment_ids[("aarav.sharma@college.edu", "CS-101")], "Algorithms & Complexity", 78.0),
            (enrollment_ids[("aarav.sharma@college.edu", "CS-101")], "Trees & Graphs", 84.0),
            (enrollment_ids[("aarav.sharma@college.edu", "CS-101")], "Sorting & Hashing Lab", 66.0),
            (enrollment_ids[("priya.nair@college.edu", "CS-101")], "Algorithms & Complexity", 91.0),
            (enrollment_ids[("priya.nair@college.edu", "CS-101")], "Trees & Graphs", 88.0),
            (enrollment_ids[("priya.nair@college.edu", "CS-101")], "Sorting & Hashing Lab", 95.0),
            (enrollment_ids[("rohan.verma@college.edu", "CS-101")], "Algorithms & Complexity", 72.0),
            (enrollment_ids[("rohan.verma@college.edu", "CS-101")], "Trees & Graphs", 31.0),
            (enrollment_ids[("rohan.verma@college.edu", "CS-101")], "Sorting & Hashing Lab", 68.0),
        ]
        for eid, subj, score in marks_entries:
            conn.execute(
                """
                INSERT INTO marks (enrollment_id, subject, marks_obtained)
                VALUES (?, ?, ?)
                ON CONFLICT(enrollment_id, subject) DO UPDATE SET marks_obtained = excluded.marks_obtained
                """,
                (eid, subj, score),
            )

        conn.commit()
    finally:
        conn.close()


def main():
    """Initialize schema if needed and insert sample records."""
    init_database(Config.DATABASE_PATH, Config.SCHEMA_PATH)
    seed_database(Config.DATABASE_PATH)
    print(f"Sample data seeded idempotently into: {Config.DATABASE_PATH}")


if __name__ == "__main__":
    main()
