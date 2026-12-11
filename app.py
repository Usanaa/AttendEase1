"""AttendEase – Smart Attendance Monitoring System (Flask Backend)."""

from datetime import date
from decimal import Decimal
from functools import wraps
from flask import Flask, jsonify, render_template, request, session
import psycopg2
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import check_db_health, db_cursor, init_db
from services.analytics import (
    ATTENDANCE_THRESHOLD,
    build_dashboard_summary,
    build_student_report,
    build_student_summaries,
    build_subject_report,
    build_subject_summaries,
    filter_students,
)
from services.validators import (
    parse_iso_date,
    validate_attendance_batch,
    validate_faculty_login,
    validate_faculty_registration,
    validate_password_change,
    validate_profile_update,
    validate_settings_payload,
    validate_student_payload,
    validate_subject_payload,
)


def login_required(view_func):
    """Ensure an authenticated faculty session exists before accessing API endpoints."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("faculty_id"):
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return view_func(*args, **kwargs)

    return wrapped


def _serialize_record(row: dict) -> dict:
    """Convert date/datetime/Decimal values in a database row dictionary to JSON-safe types."""
    cleaned = {}
    for key, value in row.items():
        if hasattr(value, "isoformat"):
            cleaned[key] = value.isoformat()
        elif isinstance(value, Decimal):
            cleaned[key] = float(value)
        else:
            cleaned[key] = value
    return cleaned


def _get_or_create_faculty_settings(
    cur, faculty_id: int, fallback_department: str = "Computer Science"
) -> dict:
    """Fetch faculty_settings row for faculty_id, creating defaults in PostgreSQL if absent."""
    cur.execute(
        """
        SELECT setting_id, faculty_id, theme_mode, attendance_threshold,
               default_department, default_semester, academic_year,
               notify_low_attendance, notify_daily_summary, notify_email_alerts,
               updated_at
        FROM faculty_settings
        WHERE faculty_id = %s
        """,
        (faculty_id,),
    )
    settings = cur.fetchone()
    if settings:
        return _serialize_record(settings)

    cur.execute(
        """
        INSERT INTO faculty_settings (faculty_id, default_department)
        VALUES (%s, %s)
        ON CONFLICT (faculty_id) DO NOTHING
        """,
        (faculty_id, fallback_department or "Computer Science"),
    )
    cur.execute(
        """
        SELECT setting_id, faculty_id, theme_mode, attendance_threshold,
               default_department, default_semester, academic_year,
               notify_low_attendance, notify_daily_summary, notify_email_alerts,
               updated_at
        FROM faculty_settings
        WHERE faculty_id = %s
        """,
        (faculty_id,),
    )
    return _serialize_record(cur.fetchone())


def _get_faculty_threshold(cur, faculty_id: int) -> float:
    """Read the faculty's configured attendance threshold from PostgreSQL."""
    cur.execute(
        "SELECT attendance_threshold FROM faculty_settings WHERE faculty_id = %s",
        (faculty_id,),
    )
    row = cur.fetchone()
    if not row or row["attendance_threshold"] is None:
        return ATTENDANCE_THRESHOLD
    return float(row["attendance_threshold"])


def create_app(auto_init_db: bool = True) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)

    if auto_init_db:
        try:
            init_db()
        except Exception as exc:
            app.logger.warning("Database auto-initialization skipped or failed: %s", exc)

    @app.errorhandler(404)
    def handle_not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Requested resource was not found."}), 404
        return render_template("index.html"), 404

    @app.errorhandler(500)
    def handle_server_error(err):
        app.logger.exception("Unhandled server error: %s", err)
        return jsonify({"error": "An unexpected server error occurred."}), 500

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/health", methods=["GET"])
    def health():
        ok, message = check_db_health()
        status_code = 200 if ok else 503
        return jsonify({"ok": ok, "database": message}), status_code

    # ------------------------------------------------------------------
    # Faculty Authentication
    # ------------------------------------------------------------------

    @app.route("/api/auth/me", methods=["GET"])
    def auth_me():
        try:
            with db_cursor(commit=True) as cur:
                cur.execute("SELECT COUNT(*) AS count FROM faculty")
                has_faculty = cur.fetchone()["count"] > 0

                faculty_id = session.get("faculty_id")
                if not faculty_id:
                    return jsonify(
                        {
                            "authenticated": False,
                            "faculty": None,
                            "settings": None,
                            "has_faculty": has_faculty,
                        }
                    )

                cur.execute(
                    """
                    SELECT faculty_id, full_name, email, department, created_at
                    FROM faculty
                    WHERE faculty_id = %s
                    """,
                    (faculty_id,),
                )
                faculty = cur.fetchone()
                if not faculty:
                    session.clear()
                    return jsonify(
                        {
                            "authenticated": False,
                            "faculty": None,
                            "settings": None,
                            "has_faculty": has_faculty,
                        }
                    )

                settings = _get_or_create_faculty_settings(
                    cur, faculty_id, faculty["department"]
                )
                return jsonify(
                    {
                        "authenticated": True,
                        "faculty": _serialize_record(faculty),
                        "settings": settings,
                        "has_faculty": has_faculty,
                    }
                )
        except psycopg2.Error as exc:
            app.logger.warning("Database error in /api/auth/me: %s", exc)
            return jsonify(
                {
                    "error": "Database not connected. Update DB_PASSWORD and DB_NAME in .env, then restart app.py."
                }
            ), 503

    @app.route("/api/auth/register", methods=["POST"])
    def auth_register():
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_faculty_registration(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        password_hash = generate_password_hash(cleaned["password"])
        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    INSERT INTO faculty (full_name, email, department, password_hash)
                    VALUES (%s, %s, %s, %s)
                    RETURNING faculty_id, full_name, email, department, created_at
                    """,
                    (
                        cleaned["full_name"],
                        cleaned["email"],
                        cleaned["department"],
                        password_hash,
                    ),
                )
                faculty = cur.fetchone()
                settings = _get_or_create_faculty_settings(
                    cur, faculty["faculty_id"], faculty["department"]
                )
        except psycopg2.errors.UniqueViolation:
            return jsonify({"error": "A faculty account with this email already exists."}), 409
        except psycopg2.Error as exc:
            app.logger.warning("Database error in /api/auth/register: %s", exc)
            return jsonify(
                {
                    "error": "Database connection failed. Update DB_PASSWORD in .env with your PostgreSQL password and restart the server."
                }
            ), 503

        session["faculty_id"] = faculty["faculty_id"]
        return jsonify(
            {
                "message": "Faculty account created successfully.",
                "faculty": _serialize_record(faculty),
                "settings": settings,
            }
        ), 201

    @app.route("/api/auth/login", methods=["POST"])
    def auth_login():
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_faculty_login(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    SELECT faculty_id, full_name, email, department, password_hash, created_at
                    FROM faculty
                    WHERE email = %s
                    """,
                    (cleaned["email"],),
                )
                faculty = cur.fetchone()
                if not faculty or not check_password_hash(
                    faculty["password_hash"], cleaned["password"]
                ):
                    return jsonify({"error": "Invalid email or password."}), 401

                settings = _get_or_create_faculty_settings(
                    cur, faculty["faculty_id"], faculty["department"]
                )
        except psycopg2.Error as exc:
            app.logger.warning("Database error in /api/auth/login: %s", exc)
            return jsonify(
                {
                    "error": "Database connection failed. Update DB_PASSWORD in .env with your PostgreSQL password and restart the server."
                }
            ), 503

        session["faculty_id"] = faculty["faculty_id"]
        faculty.pop("password_hash", None)
        return jsonify(
            {
                "message": "Signed in successfully.",
                "faculty": _serialize_record(faculty),
                "settings": settings,
            }
        )

    @app.route("/api/auth/logout", methods=["POST"])
    def auth_logout():
        session.clear()
        return jsonify({"message": "Logged out successfully."})

    # ------------------------------------------------------------------
    # Settings & Profile Management (PostgreSQL-backed)
    # ------------------------------------------------------------------

    @app.route("/api/settings", methods=["GET"])
    @login_required
    def get_settings():
        faculty_id = session["faculty_id"]
        with db_cursor(commit=True) as cur:
            cur.execute(
                """
                SELECT faculty_id, full_name, email, department, created_at
                FROM faculty
                WHERE faculty_id = %s
                """,
                (faculty_id,),
            )
            faculty = cur.fetchone()
            if not faculty:
                return jsonify({"error": "Faculty account not found."}), 404
            settings = _get_or_create_faculty_settings(cur, faculty_id, faculty["department"])

        return jsonify({"faculty": _serialize_record(faculty), "settings": settings})

    @app.route("/api/settings", methods=["PUT"])
    @login_required
    def update_settings():
        faculty_id = session["faculty_id"]
        payload = request.get_json(silent=True) or {}

        with db_cursor(commit=True) as cur:
            cur.execute("SELECT department FROM faculty WHERE faculty_id = %s", (faculty_id,))
            fac = cur.fetchone()
            if not fac:
                return jsonify({"error": "Faculty account not found."}), 404

            current = _get_or_create_faculty_settings(cur, faculty_id, fac["department"])
            cleaned, errors = validate_settings_payload(payload, current)
            if errors:
                return jsonify({"error": errors[0], "errors": errors}), 400

            cur.execute(
                """
                UPDATE faculty_settings
                SET theme_mode = %s,
                    attendance_threshold = %s,
                    default_department = %s,
                    default_semester = %s,
                    academic_year = %s,
                    notify_low_attendance = %s,
                    notify_daily_summary = %s,
                    notify_email_alerts = %s,
                    updated_at = CURRENT_TIMESTAMP
                WHERE faculty_id = %s
                RETURNING setting_id, faculty_id, theme_mode, attendance_threshold,
                          default_department, default_semester, academic_year,
                          notify_low_attendance, notify_daily_summary, notify_email_alerts,
                          updated_at
                """,
                (
                    cleaned["theme_mode"],
                    cleaned["attendance_threshold"],
                    cleaned["default_department"],
                    cleaned["default_semester"],
                    cleaned["academic_year"],
                    cleaned["notify_low_attendance"],
                    cleaned["notify_daily_summary"],
                    cleaned["notify_email_alerts"],
                    faculty_id,
                ),
            )
            updated = _serialize_record(cur.fetchone())

        return jsonify({"message": "Settings saved to PostgreSQL.", "settings": updated})

    @app.route("/api/settings/profile", methods=["PUT"])
    @login_required
    def update_profile():
        faculty_id = session["faculty_id"]
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_profile_update(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    UPDATE faculty
                    SET full_name = %s,
                        email = %s,
                        department = %s
                    WHERE faculty_id = %s
                    RETURNING faculty_id, full_name, email, department, created_at
                    """,
                    (
                        cleaned["full_name"],
                        cleaned["email"],
                        cleaned["department"],
                        faculty_id,
                    ),
                )
                faculty = cur.fetchone()
        except psycopg2.errors.UniqueViolation:
            return jsonify({"error": "Another faculty account already uses this email."}), 409

        if not faculty:
            return jsonify({"error": "Faculty account not found."}), 404

        return jsonify(
            {
                "message": "Profile updated successfully.",
                "faculty": _serialize_record(faculty),
            }
        )

    @app.route("/api/settings/password", methods=["PUT"])
    @login_required
    def update_password():
        faculty_id = session["faculty_id"]
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_password_change(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        with db_cursor(commit=True) as cur:
            cur.execute(
                "SELECT password_hash FROM faculty WHERE faculty_id = %s",
                (faculty_id,),
            )
            row = cur.fetchone()
            if not row:
                return jsonify({"error": "Faculty account not found."}), 404

            if not check_password_hash(row["password_hash"], cleaned["current_password"]):
                return jsonify({"error": "Current password is incorrect."}), 401

            new_hash = generate_password_hash(cleaned["new_password"])
            cur.execute(
                "UPDATE faculty SET password_hash = %s WHERE faculty_id = %s",
                (new_hash, faculty_id),
            )

        return jsonify({"message": "Password changed successfully."})

    # ------------------------------------------------------------------
    # Dashboard Overview
    # ------------------------------------------------------------------

    @app.route("/api/dashboard", methods=["GET"])
    @login_required
    def get_dashboard():
        faculty_id = session["faculty_id"]
        with db_cursor() as cur:
            threshold = _get_faculty_threshold(cur, faculty_id)

            cur.execute(
                """
                SELECT student_id, student_name, roll_number, department, year, semester
                FROM students
                ORDER BY student_name ASC
                """
            )
            students = cur.fetchall()

            cur.execute(
                """
                SELECT subject_id, subject_name, subject_code, department, semester, academic_year
                FROM subjects
                ORDER BY subject_name ASC
                """
            )
            subjects = cur.fetchall()

            cur.execute(
                """
                SELECT attendance_id, student_id, subject_id, attendance_date, status
                FROM attendance
                """
            )
            attendance_rows = cur.fetchall()

            cur.execute(
                """
                SELECT
                    a.attendance_id,
                    a.attendance_date,
                    a.status,
                    a.created_at,
                    s.student_id,
                    s.student_name,
                    s.roll_number,
                    s.department,
                    s.semester,
                    sub.subject_id,
                    sub.subject_name,
                    sub.subject_code
                FROM attendance a
                JOIN students s ON s.student_id = a.student_id
                JOIN subjects sub ON sub.subject_id = a.subject_id
                ORDER BY a.attendance_date DESC, a.attendance_id DESC
                LIMIT 12
                """
            )
            recent_records = [_serialize_record(row) for row in cur.fetchall()]

        summary = build_dashboard_summary(
            students=students,
            subjects=subjects,
            attendance_rows=attendance_rows,
            recent_records=recent_records,
            threshold=threshold,
        )
        return jsonify(summary)

    # ------------------------------------------------------------------
    # Students CRUD & Filtering
    # ------------------------------------------------------------------

    @app.route("/api/students", methods=["GET"])
    @login_required
    def list_students():
        faculty_id = session["faculty_id"]
        search = request.args.get("search", "")
        department = request.args.get("department", "")
        year = request.args.get("year", "")
        semester = request.args.get("semester", "")
        status_filter = request.args.get("status", "")

        with db_cursor() as cur:
            threshold = _get_faculty_threshold(cur, faculty_id)
            cur.execute(
                """
                SELECT student_id, student_name, roll_number, department, year, semester, created_at
                FROM students
                ORDER BY semester ASC, year ASC, student_name ASC
                """
            )
            students = cur.fetchall()

            cur.execute("SELECT student_id, subject_id, attendance_date, status FROM attendance")
            attendance_rows = cur.fetchall()

        summaries = build_student_summaries(students, attendance_rows, threshold=threshold)
        departments = sorted({s["department"] for s in students})
        filtered = filter_students(
            summaries,
            search=search,
            department=department,
            year=year,
            semester=semester,
            status_filter=status_filter,
        )

        return jsonify(
            {
                "students": filtered,
                "total_count": len(summaries),
                "filtered_count": len(filtered),
                "departments": departments,
                "threshold": threshold,
            }
        )

    @app.route("/api/students", methods=["POST"])
    @login_required
    def create_student():
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_student_payload(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    INSERT INTO students (student_name, roll_number, department, year, semester)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING student_id, student_name, roll_number, department, year, semester, created_at
                    """,
                    (
                        cleaned["student_name"],
                        cleaned["roll_number"],
                        cleaned["department"],
                        cleaned["year"],
                        cleaned["semester"],
                    ),
                )
                student = _serialize_record(cur.fetchone())
        except psycopg2.errors.UniqueViolation:
            return jsonify({"error": "A student with this roll number already exists."}), 409

        return jsonify({"message": "Student added successfully.", "student": student}), 201

    @app.route("/api/students/<int:student_id>", methods=["PUT"])
    @login_required
    def update_student(student_id: int):
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_student_payload(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    UPDATE students
                    SET student_name = %s,
                        roll_number = %s,
                        department = %s,
                        year = %s,
                        semester = %s
                    WHERE student_id = %s
                    RETURNING student_id, student_name, roll_number, department, year, semester, created_at
                    """,
                    (
                        cleaned["student_name"],
                        cleaned["roll_number"],
                        cleaned["department"],
                        cleaned["year"],
                        cleaned["semester"],
                        student_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg2.errors.UniqueViolation:
            return jsonify({"error": "Another student already uses this roll number."}), 409

        if not row:
            return jsonify({"error": "Student not found."}), 404

        return jsonify(
            {"message": "Student updated successfully.", "student": _serialize_record(row)}
        )

    @app.route("/api/students/<int:student_id>", methods=["DELETE"])
    @login_required
    def delete_student(student_id: int):
        with db_cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM students WHERE student_id = %s RETURNING student_id",
                (student_id,),
            )
            deleted = cur.fetchone()

        if not deleted:
            return jsonify({"error": "Student not found."}), 404

        return jsonify({"message": "Student deleted successfully."})

    # ------------------------------------------------------------------
    # Subjects CRUD
    # ------------------------------------------------------------------

    @app.route("/api/subjects", methods=["GET"])
    @login_required
    def list_subjects():
        faculty_id = session["faculty_id"]
        with db_cursor() as cur:
            threshold = _get_faculty_threshold(cur, faculty_id)
            cur.execute(
                """
                SELECT subject_id, subject_name, subject_code, department, semester, academic_year, created_at
                FROM subjects
                ORDER BY semester ASC, subject_name ASC
                """
            )
            subjects = cur.fetchall()

            cur.execute("SELECT student_id, subject_id, attendance_date, status FROM attendance")
            attendance_rows = cur.fetchall()

        summaries = build_subject_summaries(subjects, attendance_rows, threshold=threshold)
        return jsonify({"subjects": summaries, "threshold": threshold})

    @app.route("/api/subjects", methods=["POST"])
    @login_required
    def create_subject():
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_subject_payload(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    INSERT INTO subjects (subject_name, subject_code, department, semester, academic_year)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING subject_id, subject_name, subject_code, department, semester, academic_year, created_at
                    """,
                    (
                        cleaned["subject_name"],
                        cleaned["subject_code"],
                        cleaned["department"],
                        cleaned["semester"],
                        cleaned["academic_year"],
                    ),
                )
                subject = _serialize_record(cur.fetchone())
        except psycopg2.errors.UniqueViolation:
            return jsonify({"error": "A subject with this code already exists."}), 409

        return jsonify({"message": "Subject created successfully.", "subject": subject}), 201

    @app.route("/api/subjects/<int:subject_id>", methods=["PUT"])
    @login_required
    def update_subject(subject_id: int):
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_subject_payload(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        try:
            with db_cursor(commit=True) as cur:
                cur.execute(
                    """
                    UPDATE subjects
                    SET subject_name = %s,
                        subject_code = %s,
                        department = %s,
                        semester = %s,
                        academic_year = %s
                    WHERE subject_id = %s
                    RETURNING subject_id, subject_name, subject_code, department, semester, academic_year, created_at
                    """,
                    (
                        cleaned["subject_name"],
                        cleaned["subject_code"],
                        cleaned["department"],
                        cleaned["semester"],
                        cleaned["academic_year"],
                        subject_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg2.errors.UniqueViolation:
            return jsonify({"error": "Another subject already uses this code."}), 409

        if not row:
            return jsonify({"error": "Subject not found."}), 404

        return jsonify(
            {"message": "Subject updated successfully.", "subject": _serialize_record(row)}
        )

    @app.route("/api/subjects/<int:subject_id>", methods=["DELETE"])
    @login_required
    def delete_subject(subject_id: int):
        with db_cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM subjects WHERE subject_id = %s RETURNING subject_id",
                (subject_id,),
            )
            deleted = cur.fetchone()

        if not deleted:
            return jsonify({"error": "Subject not found."}), 404

        return jsonify({"message": "Subject deleted successfully."})

    # ------------------------------------------------------------------
    # Daily Attendance Marking & Records
    # ------------------------------------------------------------------

    @app.route("/api/attendance/sheet", methods=["GET"])
    @login_required
    def attendance_sheet():
        raw_subject_id = request.args.get("subject_id")
        raw_date = request.args.get("date") or date.today().isoformat()
        department = request.args.get("department", "").strip()
        semester = request.args.get("semester", "").strip()
        year = request.args.get("year", "").strip()
        search = request.args.get("search", "").strip()

        parsed_date = parse_iso_date(raw_date)
        if parsed_date is None:
            return jsonify({"error": "Date must be in YYYY-MM-DD format."}), 400

        try:
            subject_id = int(raw_subject_id)
        except (TypeError, ValueError):
            return jsonify({"error": "Valid subject_id is required."}), 400

        with db_cursor() as cur:
            cur.execute(
                """
                SELECT subject_id, subject_name, subject_code, department, semester, academic_year
                FROM subjects
                WHERE subject_id = %s
                """,
                (subject_id,),
            )
            subject = cur.fetchone()
            if not subject:
                return jsonify({"error": "Selected subject was not found."}), 404

            cur.execute(
                """
                SELECT student_id, student_name, roll_number, department, year, semester
                FROM students
                ORDER BY semester ASC, year ASC, roll_number ASC
                """
            )
            students = cur.fetchall()

            cur.execute(
                """
                SELECT student_id, status
                FROM attendance
                WHERE subject_id = %s AND attendance_date = %s
                """,
                (subject_id, parsed_date),
            )
            existing_rows = cur.fetchall()

        existing_map = {row["student_id"]: row["status"] for row in existing_rows}

        sheet = []
        for student in students:
            if department and department.lower() != "all":
                if student["department"].lower() != department.lower():
                    continue
            if semester and semester.lower() != "all":
                if str(student["semester"]) != semester:
                    continue
            if year and year.lower() != "all":
                if str(student["year"]) != year:
                    continue
            if search:
                q = search.lower()
                if q not in student["student_name"].lower() and q not in student["roll_number"].lower():
                    continue

            sid = student["student_id"]
            sheet.append(
                {
                    "student_id": sid,
                    "student_name": student["student_name"],
                    "roll_number": student["roll_number"],
                    "department": student["department"],
                    "year": student["year"],
                    "semester": student["semester"],
                    "status": existing_map.get(sid, "Present"),
                    "already_marked": sid in existing_map,
                }
            )

        return jsonify(
            {
                "subject": subject,
                "attendance_date": parsed_date.isoformat(),
                "has_existing_records": len(existing_rows) > 0,
                "total_students_count": len(students),
                "students": sheet,
            }
        )

    @app.route("/api/attendance/record", methods=["POST"])
    @login_required
    def record_attendance():
        payload = request.get_json(silent=True) or {}
        cleaned, errors = validate_attendance_batch(payload)
        if errors:
            return jsonify({"error": errors[0], "errors": errors}), 400

        subject_id = cleaned["subject_id"]
        att_date = cleaned["attendance_date"]
        records = cleaned["records"]

        with db_cursor(commit=True) as cur:
            cur.execute(
                "SELECT subject_id FROM subjects WHERE subject_id = %s",
                (subject_id,),
            )
            if not cur.fetchone():
                return jsonify({"error": "Selected subject does not exist."}), 404

            student_ids = [rec["student_id"] for rec in records]
            cur.execute(
                "SELECT student_id FROM students WHERE student_id = ANY(%s)",
                (student_ids,),
            )
            found_ids = {row["student_id"] for row in cur.fetchall()}
            missing = [sid for sid in student_ids if sid not in found_ids]
            if missing:
                return jsonify({"error": f"Unknown student IDs: {missing}"}), 400

            present_saved = 0
            absent_saved = 0
            for rec in records:
                cur.execute(
                    """
                    INSERT INTO attendance (student_id, subject_id, attendance_date, status)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (student_id, subject_id, attendance_date)
                    DO UPDATE SET status = EXCLUDED.status
                    """,
                    (rec["student_id"], subject_id, att_date, rec["status"]),
                )
                if rec["status"] == "Present":
                    present_saved += 1
                else:
                    absent_saved += 1

        return jsonify(
            {
                "message": f"Saved attendance for {len(records)} student(s).",
                "saved_count": len(records),
                "present_count": present_saved,
                "absent_count": absent_saved,
                "attendance_date": att_date.isoformat(),
            }
        )

    @app.route("/api/attendance/records", methods=["GET"])
    @login_required
    def list_attendance_records():
        subject_id = request.args.get("subject_id", "").strip()
        student_id = request.args.get("student_id", "").strip()
        att_date = request.args.get("date", "").strip()
        limit = min(int(request.args.get("limit", 100) or 100), 500)

        conditions = []
        params = []

        if subject_id:
            try:
                conditions.append("a.subject_id = %s")
                params.append(int(subject_id))
            except ValueError:
                return jsonify({"error": "Invalid subject_id filter."}), 400

        if student_id:
            try:
                conditions.append("a.student_id = %s")
                params.append(int(student_id))
            except ValueError:
                return jsonify({"error": "Invalid student_id filter."}), 400

        if att_date:
            parsed = parse_iso_date(att_date)
            if not parsed:
                return jsonify({"error": "Invalid date filter. Use YYYY-MM-DD."}), 400
            conditions.append("a.attendance_date = %s")
            params.append(parsed)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        params.append(limit)

        query = f"""
            SELECT
                a.attendance_id,
                a.attendance_date,
                a.status,
                s.student_id,
                s.student_name,
                s.roll_number,
                s.department,
                s.year,
                sub.subject_id,
                sub.subject_name,
                sub.subject_code
            FROM attendance a
            JOIN students s ON s.student_id = a.student_id
            JOIN subjects sub ON sub.subject_id = a.subject_id
            {where_clause}
            ORDER BY a.attendance_date DESC, a.attendance_id DESC
            LIMIT %s
        """

        with db_cursor() as cur:
            cur.execute(query, tuple(params))
            rows = [_serialize_record(row) for row in cur.fetchall()]

        return jsonify({"records": rows})

    @app.route("/api/attendance/<int:attendance_id>", methods=["DELETE"])
    @login_required
    def delete_attendance_record(attendance_id: int):
        with db_cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM attendance WHERE attendance_id = %s RETURNING attendance_id",
                (attendance_id,),
            )
            deleted = cur.fetchone()

        if not deleted:
            return jsonify({"error": "Attendance record not found."}), 404

        return jsonify({"message": "Attendance record removed."})

    # ------------------------------------------------------------------
    # Reports (Subject-wise, Student-wise, Below 75%)
    # ------------------------------------------------------------------

    @app.route("/api/reports/subject/<int:subject_id>", methods=["GET"])
    @login_required
    def subject_report(subject_id: int):
        faculty_id = session["faculty_id"]
        start_date = parse_iso_date(request.args.get("start_date"))
        end_date = parse_iso_date(request.args.get("end_date"))

        if request.args.get("start_date") and not start_date:
            return jsonify({"error": "Invalid start_date format. Use YYYY-MM-DD."}), 400
        if request.args.get("end_date") and not end_date:
            return jsonify({"error": "Invalid end_date format. Use YYYY-MM-DD."}), 400
        if start_date and end_date and start_date > end_date:
            return jsonify({"error": "Start date cannot be after end date."}), 400

        with db_cursor() as cur:
            threshold = _get_faculty_threshold(cur, faculty_id)
            cur.execute(
                """
                SELECT subject_id, subject_name, subject_code, department, semester, academic_year
                FROM subjects
                WHERE subject_id = %s
                """,
                (subject_id,),
            )
            subject = cur.fetchone()
            if not subject:
                return jsonify({"error": "Subject not found."}), 404

            cur.execute(
                "SELECT student_id, student_name, roll_number, department, year, semester FROM students ORDER BY roll_number ASC"
            )
            students = cur.fetchall()

            conditions = ["subject_id = %s"]
            params = [subject_id]
            if start_date:
                conditions.append("attendance_date >= %s")
                params.append(start_date)
            if end_date:
                conditions.append("attendance_date <= %s")
                params.append(end_date)

            cur.execute(
                f"""
                SELECT attendance_id, student_id, subject_id, attendance_date, status
                FROM attendance
                WHERE {' AND '.join(conditions)}
                ORDER BY attendance_date DESC
                """,
                tuple(params),
            )
            attendance_rows = cur.fetchall()

        report = build_subject_report(subject, students, attendance_rows, threshold=threshold)
        return jsonify(report)

    @app.route("/api/reports/student/<int:student_id>", methods=["GET"])
    @login_required
    def student_report(student_id: int):
        faculty_id = session["faculty_id"]
        start_date = parse_iso_date(request.args.get("start_date"))
        end_date = parse_iso_date(request.args.get("end_date"))

        if request.args.get("start_date") and not start_date:
            return jsonify({"error": "Invalid start_date format. Use YYYY-MM-DD."}), 400
        if request.args.get("end_date") and not end_date:
            return jsonify({"error": "Invalid end_date format. Use YYYY-MM-DD."}), 400
        if start_date and end_date and start_date > end_date:
            return jsonify({"error": "Start date cannot be after end date."}), 400

        with db_cursor() as cur:
            threshold = _get_faculty_threshold(cur, faculty_id)
            cur.execute(
                "SELECT student_id, student_name, roll_number, department, year, semester FROM students WHERE student_id = %s",
                (student_id,),
            )
            student = cur.fetchone()
            if not student:
                return jsonify({"error": "Student not found."}), 404

            cur.execute(
                """
                SELECT subject_id, subject_name, subject_code, department, semester, academic_year
                FROM subjects
                ORDER BY subject_name ASC
                """
            )
            subjects = cur.fetchall()

            conditions = ["a.student_id = %s"]
            params = [student_id]
            if start_date:
                conditions.append("a.attendance_date >= %s")
                params.append(start_date)
            if end_date:
                conditions.append("a.attendance_date <= %s")
                params.append(end_date)

            cur.execute(
                f"""
                SELECT
                    a.attendance_id,
                    a.student_id,
                    a.subject_id,
                    a.attendance_date,
                    a.status,
                    sub.subject_name,
                    sub.subject_code
                FROM attendance a
                JOIN subjects sub ON sub.subject_id = a.subject_id
                WHERE {' AND '.join(conditions)}
                ORDER BY a.attendance_date DESC, a.attendance_id DESC
                """,
                tuple(params),
            )
            attendance_rows = cur.fetchall()

        report = build_student_report(student, subjects, attendance_rows, threshold=threshold)
        return jsonify(report)

    @app.route("/api/reports/low-attendance", methods=["GET"])
    @login_required
    def low_attendance_report():
        faculty_id = session["faculty_id"]
        department = request.args.get("department", "")
        year = request.args.get("year", "")
        semester = request.args.get("semester", "")

        with db_cursor() as cur:
            threshold = _get_faculty_threshold(cur, faculty_id)
            cur.execute(
                "SELECT student_id, student_name, roll_number, department, year, semester FROM students ORDER BY student_name ASC"
            )
            students = cur.fetchall()
            cur.execute("SELECT student_id, subject_id, attendance_date, status FROM attendance")
            attendance_rows = cur.fetchall()

        summaries = build_student_summaries(students, attendance_rows, threshold=threshold)
        below = filter_students(
            summaries,
            department=department,
            year=year,
            semester=semester,
            status_filter="below75",
        )
        below.sort(key=lambda item: item["attendance_percentage"])

        return jsonify(
            {
                "threshold": threshold,
                "count": len(below),
                "students": below,
            }
        )

    return app


if __name__ == "__main__":
    flask_app = create_app(auto_init_db=True)
    flask_app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
