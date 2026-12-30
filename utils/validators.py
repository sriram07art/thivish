"""
Server-side validation helpers for ScholarAdmin forms and business rules.

Client-side HTML/JS validation improves UX, while these server-side checks
guarantee data integrity even if requests are submitted directly via curl or scripts.
"""

import re
from datetime import date, datetime

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
COURSE_CODE_REGEX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\- ]{1,19}$")
VALID_GENDERS = {"", "Female", "Male", "Other"}
VALID_ATTENDANCE_STATUSES = {"Present", "Absent"}


def parse_iso_date(raw_value):
    """Parse a YYYY-MM-DD string into a datetime.date, or return None if invalid."""
    text = (raw_value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def normalize_phone(raw_phone):
    """
    Validate and normalize a phone number.

    Accepts empty string (optional) or a 10-digit local number, optionally
    prefixed with '+91' or '91' and spaces/hyphens (e.g. '+91 98765 43210').
    Returns (cleaned_display_phone, error_message).
    """
    text = (raw_phone or "").strip()
    if not text:
        return "", None

    # Allow only digits, spaces, '+', '-', and parentheses
    if not re.fullmatch(r"[0-9+\-\s()]+", text):
        return text, "Enter a valid 10-digit phone number."

    digits = re.sub(r"\D", "", text)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]

    if len(digits) != 10:
        return text, "Enter a valid 10-digit phone number."

    # Format cleanly if user entered plain 10 digits, or keep clean 10-digit value
    return digits, None


def validate_student_form(form_data, existing_student_id=None, db=None):
    """
    Validate student registration/update fields.

    Returns (cleaned_dict, field_errors_dict).
    """
    errors = {}
    today = date.today()

    name = " ".join((form_data.get("name") or "").split())
    email = (form_data.get("email") or "").strip().lower()
    raw_phone = (form_data.get("phone") or "").strip()
    raw_dob = (form_data.get("date_of_birth") or "").strip()
    gender = (form_data.get("gender") or "").strip()
    address = (form_data.get("address") or "").strip()
    raw_reg_date = (form_data.get("registration_date") or "").strip()

    if not name:
        errors["name"] = "Full name is required."
    elif len(name) < 2 or len(name) > 120:
        errors["name"] = "Full name must be between 2 and 120 characters."

    if not email:
        errors["email"] = "Email address is required."
    elif not EMAIL_REGEX.match(email) or len(email) > 160:
        errors["email"] = "Enter a valid email address."
    elif db is not None:
        if existing_student_id is None:
            dup = db.execute(
                "SELECT student_id FROM students WHERE email = ?",
                (email,),
            ).fetchone()
        else:
            dup = db.execute(
                "SELECT student_id FROM students WHERE email = ? AND student_id != ?",
                (email, existing_student_id),
            ).fetchone()
        if dup:
            errors["email"] = "This email address is already registered."

    phone_clean, phone_err = normalize_phone(raw_phone)
    if phone_err:
        errors["phone"] = phone_err

    if not raw_reg_date:
        errors["registration_date"] = "Registration date is required."
    else:
        reg_date = parse_iso_date(raw_reg_date)
        if reg_date is None:
            errors["registration_date"] = "Enter a valid registration date (YYYY-MM-DD)."
        elif reg_date > today:
            errors["registration_date"] = "Registration date cannot be in the future."

    if raw_dob:
        dob = parse_iso_date(raw_dob)
        if dob is None:
            errors["date_of_birth"] = "Enter a valid date of birth (YYYY-MM-DD)."
        elif dob > today:
            errors["date_of_birth"] = "Date of birth cannot be in the future."

    if gender not in VALID_GENDERS:
        errors["gender"] = "Select a valid gender option."

    if len(address) > 300:
        errors["address"] = "Address must be 300 characters or fewer."

    cleaned = {
        "name": name,
        "email": email,
        "phone": phone_clean,
        "date_of_birth": raw_dob,
        "gender": gender,
        "address": address,
        "registration_date": raw_reg_date,
    }
    return cleaned, errors


def validate_course_form(form_data, existing_course_id=None, db=None):
    """
    Validate course creation/editing fields.

    Returns (cleaned_dict, field_errors_dict).
    """
    errors = {}
    course_code = " ".join((form_data.get("course_code") or "").split()).upper()
    course_name = " ".join((form_data.get("course_name") or "").split())
    duration = " ".join((form_data.get("duration") or "").split())

    if not course_code:
        errors["course_code"] = "Course code is required."
    elif not COURSE_CODE_REGEX.match(course_code):
        errors["course_code"] = "Course code must be 2–20 alphanumeric/hyphen characters (e.g. CS-101)."
    elif db is not None:
        if existing_course_id is None:
            dup = db.execute(
                "SELECT course_id FROM courses WHERE course_code = ?",
                (course_code,),
            ).fetchone()
        else:
            dup = db.execute(
                "SELECT course_id FROM courses WHERE course_code = ? AND course_id != ?",
                (course_code, existing_course_id),
            ).fetchone()
        if dup:
            errors["course_code"] = f"Course code '{course_code}' already exists."

    if not course_name:
        errors["course_name"] = "Course name is required."
    elif len(course_name) < 2 or len(course_name) > 120:
        errors["course_name"] = "Course name must be between 2 and 120 characters."

    if len(duration) > 60:
        errors["duration"] = "Duration must be 60 characters or fewer."

    return {
        "course_code": course_code,
        "course_name": course_name,
        "duration": duration,
    }, errors


def validate_attendance_date(raw_date):
    """Validate attendance date is valid ISO YYYY-MM-DD and not in the future."""
    parsed = parse_iso_date(raw_date)
    if parsed is None:
        return None, "Please select a valid attendance date."
    if parsed > date.today():
        return None, "Attendance date cannot be in the future."
    return parsed.isoformat(), None


def validate_mark_value(raw_mark):
    """Validate a single mark value is numeric and strictly within 0 to 100."""
    text = ("" if raw_mark is None else str(raw_mark)).strip()
    if not text:
        return None, "Marks value is required."
    try:
        value = float(text)
    except ValueError:
        return None, "Marks must be a numeric value between 0 and 100."

    if value < 0 or value > 100 or value != value:  # reject NaN
        return None, "Marks must be between 0 and 100."

    # Keep clean rounding up to 2 decimals
    return round(value, 2), None


def validate_date_range(raw_start, raw_end):
    """Validate optional/required start and end report dates satisfy start <= end."""
    start_str = (raw_start or "").strip()
    end_str = (raw_end or "").strip()

    start_d = parse_iso_date(start_str) if start_str else None
    end_d = parse_iso_date(end_str) if end_str else None

    if start_str and start_d is None:
        return None, None, "Invalid start date format."
    if end_str and end_d is None:
        return None, None, "Invalid end date format."
    if start_d and end_d and start_d > end_d:
        return None, None, "Start date must not be after end date."

    return (start_d.isoformat() if start_d else ""), (end_d.isoformat() if end_d else ""), None
