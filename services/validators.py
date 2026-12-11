"""Input validation functions using Python conditionals and loops."""

from datetime import date, datetime
import re

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ROLL_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,40}$")
SUBJECT_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,30}$")


def _clean_text(value) -> str:
    """Normalize string input by stripping surrounding whitespace."""
    if value is None:
        return ""
    return str(value).strip()


def validate_faculty_registration(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate faculty sign-up fields and return cleaned payload or errors."""
    errors = []
    full_name = _clean_text(payload.get("full_name"))
    email = _clean_text(payload.get("email")).lower()
    department = _clean_text(payload.get("department")) or "Computer Science"
    password = payload.get("password") or ""

    if len(full_name) < 2 or len(full_name) > 120:
        errors.append("Full name must be between 2 and 120 characters.")

    if not EMAIL_PATTERN.match(email):
        errors.append("Please enter a valid faculty email address.")

    if len(department) < 2 or len(department) > 100:
        errors.append("Department must be between 2 and 100 characters.")

    if not isinstance(password, str) or len(password) < 6:
        errors.append("Password must be at least 6 characters long.")

    if errors:
        return None, errors

    return {
        "full_name": full_name,
        "email": email,
        "department": department,
        "password": password,
    }, []


def validate_faculty_login(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate faculty login credentials."""
    errors = []
    email = _clean_text(payload.get("email")).lower()
    password = payload.get("password") or ""

    if not EMAIL_PATTERN.match(email):
        errors.append("Please provide a valid email address.")
    if not isinstance(password, str) or not password:
        errors.append("Password is required.")

    if errors:
        return None, errors

    return {"email": email, "password": password}, []


def validate_profile_update(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate faculty profile settings update."""
    errors = []
    full_name = _clean_text(payload.get("full_name"))
    email = _clean_text(payload.get("email")).lower()
    department = _clean_text(payload.get("department"))

    if len(full_name) < 2 or len(full_name) > 120:
        errors.append("Full name must be between 2 and 120 characters.")

    if not EMAIL_PATTERN.match(email):
        errors.append("Please enter a valid faculty email address.")

    if len(department) < 2 or len(department) > 100:
        errors.append("Department must be between 2 and 100 characters.")

    if errors:
        return None, errors

    return {
        "full_name": full_name,
        "email": email,
        "department": department,
    }, []


def validate_password_change(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate password change payload."""
    errors = []
    current_password = payload.get("current_password") or ""
    new_password = payload.get("new_password") or ""
    confirm_password = payload.get("confirm_password")

    if not isinstance(current_password, str) or not current_password:
        errors.append("Current password is required.")

    if not isinstance(new_password, str) or len(new_password) < 6:
        errors.append("New password must be at least 6 characters long.")

    if confirm_password is not None and new_password != confirm_password:
        errors.append("New password and confirmation do not match.")

    if errors:
        return None, errors

    return {
        "current_password": current_password,
        "new_password": new_password,
    }, []


def validate_settings_payload(payload: dict, current: dict) -> tuple[dict | None, list[str]]:
    """Validate partial or full faculty settings update against current settings."""
    errors = []

    theme_mode = _clean_text(payload.get("theme_mode", current["theme_mode"])).lower()
    if theme_mode not in ("dark", "light"):
        errors.append("Theme mode must be 'dark' or 'light'.")

    raw_threshold = payload.get("attendance_threshold", current["attendance_threshold"])
    threshold = float(current["attendance_threshold"])
    try:
        threshold = round(float(raw_threshold), 2)
        if threshold < 1 or threshold > 100:
            errors.append("Attendance threshold must be between 1 and 100%.")
    except (TypeError, ValueError):
        errors.append("Attendance threshold must be a valid number.")

    default_department = _clean_text(
        payload.get("default_department", current["default_department"])
    )
    if len(default_department) < 2 or len(default_department) > 100:
        errors.append("Default department must be between 2 and 100 characters.")

    raw_semester = payload.get("default_semester", current["default_semester"])
    default_semester = int(current["default_semester"])
    try:
        default_semester = int(raw_semester)
        if default_semester < 1 or default_semester > 8:
            errors.append("Default semester must be between 1 and 8.")
    except (TypeError, ValueError):
        errors.append("Default semester must be an integer between 1 and 8.")

    academic_year = _clean_text(payload.get("academic_year", current["academic_year"]))
    if len(academic_year) < 4 or len(academic_year) > 20:
        errors.append("Academic year must be between 4 and 20 characters (e.g. 2026-2027).")

    def _to_bool(key: str) -> bool:
        val = payload.get(key, current[key])
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.strip().lower() in ("true", "1", "yes", "on")
        return bool(val)

    if errors:
        return None, errors

    return {
        "theme_mode": theme_mode,
        "attendance_threshold": threshold,
        "default_department": default_department,
        "default_semester": default_semester,
        "academic_year": academic_year,
        "notify_low_attendance": _to_bool("notify_low_attendance"),
        "notify_daily_summary": _to_bool("notify_daily_summary"),
        "notify_email_alerts": _to_bool("notify_email_alerts"),
    }, []


def validate_student_payload(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate student creation/update fields."""
    errors = []
    student_name = _clean_text(payload.get("student_name"))
    roll_number = _clean_text(payload.get("roll_number")).upper()
    department = _clean_text(payload.get("department"))
    raw_year = payload.get("year")
    raw_semester = payload.get("semester")

    if len(student_name) < 2 or len(student_name) > 120:
        errors.append("Student name must be between 2 and 120 characters.")

    if not ROLL_PATTERN.match(roll_number):
        errors.append("Roll number must be 2–40 characters (letters, numbers, '-' or '_').")

    if len(department) < 2 or len(department) > 100:
        errors.append("Department must be between 2 and 100 characters.")

    year = None
    try:
        year = int(raw_year)
        if year < 1 or year > 4:
            errors.append("Year must be between 1 and 4.")
    except (TypeError, ValueError):
        errors.append("Year must be a valid integer between 1 and 4.")

    semester = None
    if raw_semester in (None, ""):
        semester = ((year - 1) * 2 + 1) if year else 1
    else:
        try:
            semester = int(raw_semester)
            if semester < 1 or semester > 8:
                errors.append("Semester must be between 1 and 8.")
        except (TypeError, ValueError):
            errors.append("Semester must be a valid integer between 1 and 8.")

    if errors:
        return None, errors

    return {
        "student_name": student_name,
        "roll_number": roll_number,
        "department": department,
        "year": year,
        "semester": semester,
    }, []


def validate_subject_payload(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate subject creation/update fields including department, semester, and academic year."""
    errors = []
    subject_name = _clean_text(payload.get("subject_name"))
    subject_code = _clean_text(payload.get("subject_code")).upper()
    department = _clean_text(payload.get("department")) or "Computer Science"
    raw_semester = payload.get("semester")
    academic_year = _clean_text(payload.get("academic_year")) or "2026-2027"

    if len(subject_name) < 2 or len(subject_name) > 150:
        errors.append("Subject name must be between 2 and 150 characters.")

    if not SUBJECT_CODE_PATTERN.match(subject_code):
        errors.append("Subject code must be 2–30 characters (letters, numbers, '-' or '_').")

    if len(department) < 2 or len(department) > 100:
        errors.append("Department must be between 2 and 100 characters.")

    semester = 1
    if raw_semester not in (None, ""):
        try:
            semester = int(raw_semester)
            if semester < 1 or semester > 8:
                errors.append("Semester must be between 1 and 8.")
        except (TypeError, ValueError):
            errors.append("Semester must be a valid integer between 1 and 8.")

    if len(academic_year) < 4 or len(academic_year) > 20:
        errors.append("Academic year must be between 4 and 20 characters (e.g. 2026-2027).")

    if errors:
        return None, errors

    return {
        "subject_name": subject_name,
        "subject_code": subject_code,
        "department": department,
        "semester": semester,
        "academic_year": academic_year,
    }, []


def parse_iso_date(raw_date: str | None) -> date | None:
    """Parse an ISO YYYY-MM-DD date string safely."""
    if not raw_date:
        return None
    try:
        return datetime.strptime(str(raw_date).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def validate_attendance_batch(payload: dict) -> tuple[dict | None, list[str]]:
    """Validate daily attendance submission containing subject_id, date, and records."""
    errors = []

    raw_subject_id = payload.get("subject_id")
    try:
        subject_id = int(raw_subject_id)
        if subject_id <= 0:
            errors.append("Subject selection is required.")
    except (TypeError, ValueError):
        subject_id = None
        errors.append("Subject selection must be valid.")

    parsed_date = parse_iso_date(payload.get("attendance_date"))
    if parsed_date is None:
        errors.append("Attendance date must be in YYYY-MM-DD format.")
    elif parsed_date > date.today():
        errors.append("Attendance date cannot be in the future.")

    raw_records = payload.get("records")
    cleaned_records = []
    seen_students = set()

    if not isinstance(raw_records, list) or len(raw_records) == 0:
        errors.append("At least one student attendance entry is required.")
    else:
        for index, item in enumerate(raw_records, start=1):
            if not isinstance(item, dict):
                errors.append(f"Record #{index} has an invalid format.")
                continue

            try:
                student_id = int(item.get("student_id"))
                if student_id <= 0:
                    errors.append(f"Record #{index} has an invalid student ID.")
                    continue
            except (TypeError, ValueError):
                errors.append(f"Record #{index} has an invalid student ID.")
                continue

            if student_id in seen_students:
                errors.append(f"Duplicate student entry found for student ID {student_id}.")
                continue
            seen_students.add(student_id)

            status = _clean_text(item.get("status")).capitalize()
            if status not in ("Present", "Absent"):
                errors.append(f"Record #{index} status must be 'Present' or 'Absent'.")
                continue

            cleaned_records.append({"student_id": student_id, "status": status})

    if errors:
        return None, errors

    return {
        "subject_id": subject_id,
        "attendance_date": parsed_date,
        "records": cleaned_records,
    }, []
