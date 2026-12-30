"""
Comprehensive unit and integration tests for ScholarAdmin — Student Management System.

Covers SRS test cases TC-01 through TC-30, empty-database behavior,
CSRF enforcement, SQL injection safety, foreign key constraints,
upserts, Pass/Fail calculation rules, ReportLab PDF generation,
and idempotent sample data seeding.
"""

import os
import re
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta

from app import create_app
from config import Config, TestConfig
from create_admin import create_admin_account
from db import init_database, open_connection
from seed_sample_data import seed_database


class ScholarAdminTestCase(unittest.TestCase):
    """Base test case using a fresh temporary SQLite DB per test method."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_scholaradmin.db")
        init_database(self.db_path, Config.SCHEMA_PATH)
        create_admin_account(self.db_path, "admin", "testpass123", "Dr. Test Admin")

        class LocalTestConfig(TestConfig):
            DATABASE_PATH = self.db_path

        self.app = create_app(LocalTestConfig)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _get_csrf(self, path="/login"):
        resp = self.client.get(path)
        self.assertIn(resp.status_code, (200, 400, 401))
        match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', resp.data)
        self.assertIsNotNone(match, f"CSRF token missing on {path}")
        return match.group(1).decode("utf-8")

    def _login(self, username="admin", password="testpass123"):
        token = self._get_csrf("/login")
        return self.client.post(
            "/login",
            data={"csrf_token": token, "username": username, "password": password},
            follow_redirects=False,
        )

    def test_auth_access_control_csrf_and_logout(self):
        """TC-01..TC-04 & TC-29: Auth redirects, login validation, POST logout, CSRF."""
        protected_routes = [
            "/",
            "/dashboard",
            "/students",
            "/students/new",
            "/courses",
            "/attendance",
            "/marks",
            "/reports",
            "/reports/download",
        ]
        for route in protected_routes:
            resp = self.client.get(route, follow_redirects=False)
            self.assertEqual(resp.status_code, 302, f"Expected redirect on {route}")
            self.assertIn("/login", resp.headers["Location"])

        # Missing CSRF token rejected (HTTP 400)
        no_csrf = self.client.post("/login", data={"username": "admin", "password": "testpass123"})
        self.assertEqual(no_csrf.status_code, 400)

        # Invalid password rejected with generic error (HTTP 401)
        bad_login = self._login("admin", "wrongpass")
        self.assertEqual(bad_login.status_code, 401)
        self.assertIn(b"Invalid username or password", bad_login.data)

        # Valid login opens dashboard & sets no-store cache headers
        good_login = self._login()
        self.assertEqual(good_login.status_code, 302)
        self.assertIn("/dashboard", good_login.headers["Location"])

        dash = self.client.get("/dashboard")
        self.assertEqual(dash.status_code, 200)
        self.assertIn("no-store", dash.headers.get("Cache-Control", ""))

        # Logout via POST clears session; subsequent request requires login again
        logout_csrf = self._get_csrf("/dashboard")
        logout_resp = self.client.post("/logout", data={"csrf_token": logout_csrf}, follow_redirects=False)
        self.assertEqual(logout_resp.status_code, 302)
        self.assertIn("/login", logout_resp.headers["Location"])

        after_logout = self.client.get("/dashboard", follow_redirects=False)
        self.assertEqual(after_logout.status_code, 302)
        self.assertIn("/login", after_logout.headers["Location"])

    def test_empty_database_behavior(self):
        """Empty DB renders zero KPIs, empty messages, and refuses empty PDF creation."""
        self._login()
        dash = self.client.get("/dashboard")
        self.assertEqual(dash.status_code, 200)
        self.assertIn(b"No student registrations yet", dash.data)

        for route in ("/students", "/courses", "/attendance", "/marks", "/reports"):
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200, f"Empty DB failed on {route}")

        # Reports PDF download on empty DB returns 400 and does not emit PDF bytes
        pdf_resp = self.client.get("/reports/download?report_type=student")
        self.assertEqual(pdf_resp.status_code, 400)
        self.assertNotIn("application/pdf", pdf_resp.content_type or "")

    def test_students_crud_validation_sqli_and_cascade(self):
        """TC-05..TC-12 & TC-30: Student validation, STU code, search, SQLi, JSON, cascade delete."""
        self._login()
        csrf = self._get_csrf("/students/new")
        today_str = date.today().isoformat()
        tomorrow_str = (date.today() + timedelta(days=1)).isoformat()

        # Blank name rejected (TC-06)
        blank_resp = self.client.post(
            "/students/new",
            data={
                "csrf_token": csrf,
                "name": "",
                "email": "valid@college.edu",
                "phone": "9876543210",
                "registration_date": today_str,
            },
        )
        self.assertEqual(blank_resp.status_code, 400)
        self.assertIn(b"Full name is required", blank_resp.data)

        # Invalid 5-digit phone & future registration date rejected
        bad_phone = self.client.post(
            "/students/new",
            data={
                "csrf_token": csrf,
                "name": "Ananya Menon",
                "email": "ananya@college.edu",
                "phone": "98765",
                "registration_date": tomorrow_str,
            },
        )
        self.assertEqual(bad_phone.status_code, 400)
        self.assertIn(b"Enter a valid 10-digit phone number", bad_phone.data)
        self.assertIn(b"Registration date cannot be in the future", bad_phone.data)

        # Valid student add (TC-05)
        ok_resp = self.client.post(
            "/students/new",
            data={
                "csrf_token": csrf,
                "name": "Aarav & Co",
                "email": "aarav@college.edu",
                "phone": "+91 98765 43210",
                "date_of_birth": "2005-03-15",
                "gender": "Male",
                "address": "Bengaluru",
                "registration_date": today_str,
            },
            follow_redirects=True,
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.assertIn(b"STU-1001", ok_resp.data)
        self.assertIn(b"Aarav &amp; Co", ok_resp.data)

        # Duplicate email rejected case-insensitively (TC-07)
        dup_resp = self.client.post(
            "/students/new",
            data={
                "csrf_token": csrf,
                "name": "Duplicate User",
                "email": "AARAV@COLLEGE.EDU",
                "phone": "9123456789",
                "registration_date": today_str,
            },
        )
        self.assertEqual(dup_resp.status_code, 400)
        self.assertIn(b"This email address is already registered", dup_resp.data)

        # Search by ID & partial name (TC-08, TC-09)
        by_id = self.client.get("/students?q=STU-1001")
        self.assertIn(b"Aarav", by_id.data)
        by_name = self.client.get("/students?q=Aar")
        self.assertIn(b"STU-1001", by_name.data)

        # SQL injection search safety (TC-30)
        sqli = self.client.get("/students?q=' OR '1'='1")
        self.assertEqual(sqli.status_code, 200)
        self.assertIn(b"No matching students found", sqli.data)
        self.assertNotIn(b"aarav@college.edu", sqli.data)

        # View JSON endpoint
        json_resp = self.client.get("/students/1/json")
        self.assertEqual(json_resp.status_code, 200)
        self.assertEqual(json_resp.get_json()["student_code"], "STU-1001")

        # Update phone number (TC-10)
        edit_csrf = self._get_csrf("/students/1/edit")
        edit_resp = self.client.post(
            "/students/1/edit",
            data={
                "csrf_token": edit_csrf,
                "name": "Aarav & Co",
                "email": "aarav@college.edu",
                "phone": "9988776655",
                "date_of_birth": "2005-03-15",
                "gender": "Male",
                "address": "Bengaluru",
                "registration_date": today_str,
            },
            follow_redirects=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.assertIn(b"9988776655", edit_resp.data)

        # Add course, enroll, attendance, marks -> verify student delete cascades all
        self.client.post(
            "/courses/add",
            data={"csrf_token": edit_csrf, "course_code": "CS-101", "course_name": "DS", "duration": "16W"},
        )
        self.client.post("/courses/enroll", data={"csrf_token": edit_csrf, "student_id": "1", "course_id": "1"})
        self.client.post(
            "/attendance",
            data={"csrf_token": edit_csrf, "course_id": "1", "date": today_str, "status_1": "Present"},
        )
        self.client.post(
            "/marks",
            data={"csrf_token": edit_csrf, "student_id": "1", "course_id": "1", "subject[]": ["DSA"], "marks_obtained[]": ["80"]},
        )

        del_resp = self.client.post("/students/1/delete", data={"csrf_token": edit_csrf}, follow_redirects=True)
        self.assertEqual(del_resp.status_code, 200)

        conn = open_connection(self.db_path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM students").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM marks").fetchone()[0], 0)
        finally:
            conn.close()

    def test_courses_enrollments_and_delete_restriction(self):
        """TC-13..TC-15 & Delete Restrict: Duplicate block + course delete protection."""
        self._login()
        csrf = self._get_csrf("/courses")
        today_str = date.today().isoformat()

        # Create student & two courses
        self.client.post(
            "/students/new",
            data={"csrf_token": csrf, "name": "Priya Nair", "email": "priya@college.edu", "phone": "9823456781", "registration_date": today_str},
        )
        self.client.post(
            "/courses/add",
            data={"csrf_token": csrf, "course_code": "CS-101", "course_name": "Data Structures", "duration": "16 Weeks"},
        )
        self.client.post(
            "/courses/add",
            data={"csrf_token": csrf, "course_code": "CS-102", "course_name": "Database Systems", "duration": "16 Weeks"},
        )

        # Duplicate course code rejected (TC-13)
        dup_course = self.client.post(
            "/courses/add",
            data={"csrf_token": csrf, "course_code": "cs-101", "course_name": "Duplicate", "duration": "10 Weeks"},
        )
        self.assertEqual(dup_course.status_code, 400)
        self.assertIn(b"already exists", dup_course.data)

        # Enroll Priya in CS-101 (TC-14)
        enroll_ok = self.client.post(
            "/courses/enroll",
            data={"csrf_token": csrf, "student_id": "1", "course_id": "1"},
            follow_redirects=True,
        )
        self.assertEqual(enroll_ok.status_code, 200)
        self.assertIn(b"CS-101", enroll_ok.data)

        # Duplicate enrollment rejected (TC-15)
        enroll_dup = self.client.post(
            "/courses/enroll",
            data={"csrf_token": csrf, "student_id": "1", "course_id": "1"},
        )
        self.assertEqual(enroll_dup.status_code, 400)
        self.assertIn(b"Duplicate enrollments are not permitted", enroll_dup.data)

        # Mark attendance on CS-101 -> deleting CS-101 MUST be blocked
        self.client.post(
            "/attendance",
            data={"csrf_token": csrf, "course_id": "1", "date": today_str, "status_1": "Present"},
        )
        blocked_del = self.client.post("/courses/1/delete", data={"csrf_token": csrf})
        self.assertEqual(blocked_del.status_code, 400)
        self.assertIn(b"Cannot delete CS-101", blocked_del.data)

        # Verify SQLite trigger also blocks direct SQL delete
        conn = open_connection(self.db_path)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM courses WHERE course_id = 1")
                conn.commit()
        finally:
            conn.close()

        # Clean course CS-102 (no attendance/marks) deletes cleanly
        clean_del = self.client.post("/courses/2/delete", data={"csrf_token": csrf}, follow_redirects=True)
        self.assertEqual(clean_del.status_code, 200)
        self.assertIn(b"CS-102 deleted successfully", clean_del.data)

    def test_attendance_upsert_future_block_and_percentage(self):
        """TC-16..TC-20: Daily attendance upsert, future-date block, percentage & N/A."""
        self._login()
        csrf = self._get_csrf("/courses")
        today = date.today()
        tomorrow_str = (today + timedelta(days=1)).isoformat()

        # Create 2 students enrolled in CS-101; only mark 1st student via separate course or test N/A before marking
        self.client.post(
            "/students/new",
            data={"csrf_token": csrf, "name": "Student One", "email": "s1@college.edu", "phone": "9000000001", "registration_date": today.isoformat()},
        )
        self.client.post(
            "/courses/add",
            data={"csrf_token": csrf, "course_code": "CS-101", "course_name": "Data Structures", "duration": "16 Weeks"},
        )
        self.client.post("/courses/enroll", data={"csrf_token": csrf, "student_id": "1", "course_id": "1"})

        # Before marking: percentage shows N/A (TC-20)
        before_resp = self.client.get("/attendance?course_id=1")
        self.assertIn(b"N/A", before_resp.data)

        # Future date rejected (TC-18)
        future_resp = self.client.post(
            "/attendance",
            data={"csrf_token": csrf, "course_id": "1", "date": tomorrow_str, "status_1": "Present"},
        )
        self.assertEqual(future_resp.status_code, 400)
        self.assertIn(b"Attendance date cannot be in the future", future_resp.data)

        # Save 4 days: 3 Present, 1 Absent -> 75.0%, plus upsert test on day 0 (TC-16, TC-17, TC-19)
        day0 = today.isoformat()
        self.client.post("/attendance", data={"csrf_token": csrf, "course_id": "1", "date": day0, "status_1": "Absent"})
        # Upsert same date to Present
        self.client.post("/attendance", data={"csrf_token": csrf, "course_id": "1", "date": day0, "status_1": "Present"})
        self.client.post("/attendance", data={"csrf_token": csrf, "course_id": "1", "date": (today - timedelta(days=1)).isoformat(), "status_1": "Present"})
        self.client.post("/attendance", data={"csrf_token": csrf, "course_id": "1", "date": (today - timedelta(days=2)).isoformat(), "status_1": "Present"})
        self.client.post("/attendance", data={"csrf_token": csrf, "course_id": "1", "date": (today - timedelta(days=3)).isoformat(), "status_1": "Absent"})

        conn = open_connection(self.db_path)
        try:
            row_count = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
            self.assertEqual(row_count, 4, "Upsert should not create duplicate attendance rows")
        finally:
            conn.close()

        att_page = self.client.get("/attendance?course_id=1")
        self.assertIn(b"75.0%", att_page.data)

    def test_marks_validation_and_pass_fail_rules(self):
        """TC-21..TC-25 & [95, 39]: Bounds validation and strict Pass >= 40 per subject."""
        self._login()
        csrf = self._get_csrf("/courses")
        today_str = date.today().isoformat()

        self.client.post(
            "/students/new",
            data={"csrf_token": csrf, "name": "Rohan Verma", "email": "rohan@college.edu", "phone": "9000000002", "registration_date": today_str},
        )
        self.client.post(
            "/courses/add",
            data={"csrf_token": csrf, "course_code": "CS-101", "course_name": "Data Structures", "duration": "16 Weeks"},
        )
        self.client.post("/courses/enroll", data={"csrf_token": csrf, "student_id": "1", "course_id": "1"})

        # Out-of-range marks rejected (TC-21, TC-22)
        for bad_val in ("105", "-1"):
            bad = self.client.post(
                "/marks",
                data={
                    "csrf_token": csrf,
                    "student_id": "1",
                    "course_id": "1",
                    "subject[]": ["Algorithms"],
                    "marks_obtained[]": [bad_val],
                },
            )
            self.assertEqual(bad.status_code, 400)
            self.assertIn(b"between 0 and 100", bad.data)

        # [95, 39] -> Total 134.0 / 200, Average 67.0%, overall Fail
        fail_case = self.client.post(
            "/marks",
            data={
                "csrf_token": csrf,
                "student_id": "1",
                "course_id": "1",
                "subject[]": ["Algorithms & Complexity", "Trees & Graphs"],
                "marks_obtained[]": ["95", "39"],
            },
            follow_redirects=True,
        )
        self.assertEqual(fail_case.status_code, 200)
        self.assertIn(b"134.0 / 200", fail_case.data)
        self.assertIn(b"67.0%", fail_case.data)
        self.assertIn(b"Fail", fail_case.data)

        # Boundary [40, 80] -> Pass
        pass_case = self.client.post(
            "/marks",
            data={
                "csrf_token": csrf,
                "student_id": "1",
                "course_id": "1",
                "subject[]": ["Algorithms & Complexity", "Trees & Graphs"],
                "marks_obtained[]": ["40", "80"],
            },
            follow_redirects=True,
        )
        self.assertEqual(pass_case.status_code, 200)
        self.assertIn(b"120.0 / 200", pass_case.data)
        self.assertIn(b"60.0%", pass_case.data)
        self.assertIn(b"Pass", pass_case.data)

    def test_reports_date_validation_and_pdf_exports_with_xml_escaping(self):
        """TC-27, TC-28 & ReportLab XML escaping: All 3 PDFs + reversed date rejection."""
        self._login()
        csrf = self._get_csrf("/courses")
        today_str = date.today().isoformat()

        # Include '&' and '<' in student name and subject to test ReportLab XML escaping
        self.client.post(
            "/students/new",
            data={"csrf_token": csrf, "name": "Riya & Sons <Test>", "email": "riya@college.edu", "phone": "9811112222", "registration_date": today_str},
        )
        self.client.post(
            "/courses/add",
            data={"csrf_token": csrf, "course_code": "CS-101", "course_name": "Algorithms & Data", "duration": "16 Weeks"},
        )
        self.client.post("/courses/enroll", data={"csrf_token": csrf, "student_id": "1", "course_id": "1"})
        self.client.post("/attendance", data={"csrf_token": csrf, "course_id": "1", "date": today_str, "status_1": "Present"})
        self.client.post(
            "/marks",
            data={
                "csrf_token": csrf,
                "student_id": "1",
                "course_id": "1",
                "subject[]": ["Trees & Graphs"],
                "marks_obtained[]": ["88"],
            },
        )

        # Reversed date range rejected (TC-28)
        bad_range = self.client.get("/reports?report_type=attendance&start_date=2026-12-20&end_date=2026-12-01")
        self.assertEqual(bad_range.status_code, 400)
        self.assertIn(b"Start date must not be after end date", bad_range.data)

        bad_pdf = self.client.get("/reports/download?report_type=attendance&start_date=2026-12-20&end_date=2026-12-01")
        self.assertEqual(bad_pdf.status_code, 400)

        # All 3 PDF reports succeed with application/pdf and %PDF- signature (TC-27)
        for rep_type in ("student", "attendance", "marks"):
            resp = self.client.get(f"/reports/download?report_type={rep_type}")
            self.assertEqual(resp.status_code, 200, f"PDF download failed for {rep_type}")
            self.assertEqual(resp.mimetype, "application/pdf")
            self.assertTrue(resp.data.startswith(b"%PDF-"), f"Invalid PDF magic bytes for {rep_type}")

    def test_seed_sample_data_idempotency_and_secret_validation(self):
        """Seed script runs idempotently twice; missing SECRET_KEY fails loudly outside tests."""
        seed_database(self.db_path)
        seed_database(self.db_path)

        conn = open_connection(self.db_path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM students").fetchone()[0], 5)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0], 4)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0], 9)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0], 30)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM marks").fetchone()[0], 9)
        finally:
            conn.close()

        class MissingSecretConfig(Config):
            TESTING = False
            SECRET_KEY = ""

        with self.assertRaises(RuntimeError):
            create_app(MissingSecretConfig)


if __name__ == "__main__":
    unittest.main()
