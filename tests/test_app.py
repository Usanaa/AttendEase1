"""Integration and unit tests for AttendEase with real PostgreSQL via psycopg2."""

from datetime import date, timedelta
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

import pytest

from config import Config
from services.analytics import (
    calculate_percentage,
    classes_needed_for_threshold,
    classify_attendance_status,
)
from services.validators import (
    validate_attendance_batch,
    validate_student_payload,
    validate_subject_payload,
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _pg_bin(name: str) -> str | None:
    pg18 = Path(f"/Library/PostgreSQL/18/bin/{name}")
    if pg18.exists():
        return str(pg18)
    return shutil.which(name)


@pytest.fixture(scope="session")
def pg_test_db():
    """Spin up an isolated temporary PostgreSQL instance for tests."""
    initdb_bin = _pg_bin("initdb")
    pg_ctl_bin = _pg_bin("pg_ctl")
    if not initdb_bin or not pg_ctl_bin:
        pytest.skip("PostgreSQL binaries not found on system.")

    temp_dir = Path(tempfile.mkdtemp(prefix="attendease_pgtest_", dir="/tmp"))
    data_dir = temp_dir / "data"
    log_file = temp_dir / "postgres.log"
    port = _find_free_port()

    subprocess.run(
        [
            initdb_bin,
            "-D",
            str(data_dir),
            "-U",
            "postgres",
            "--auth=trust",
            "--encoding=UTF8",
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    subprocess.run(
        [
            pg_ctl_bin,
            "-D",
            str(data_dir),
            "-l",
            str(log_file),
            "-o",
            f"-p {port} -k {temp_dir}",
            "start",
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    Config.DB_HOST = "127.0.0.1"
    Config.DB_PORT = port
    Config.DB_NAME = "attendease_test_db"
    Config.DB_USER = "postgres"
    Config.DB_PASSWORD = ""
    Config.DATABASE_URL = ""

    # Wait briefly for socket readiness
    time.sleep(0.5)

    from db import init_db

    init_db()
    yield port

    subprocess.run(
        [pg_ctl_bin, "-D", str(data_dir), "stop", "-m", "immediate"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture()
def client(pg_test_db):
    """Provide a clean Flask test client with empty tables before each test."""
    from app import create_app
    from db import db_cursor

    with db_cursor(commit=True) as cur:
        cur.execute(
            "TRUNCATE TABLE attendance, students, subjects, faculty_settings, faculty RESTART IDENTITY CASCADE"
        )

    flask_app = create_app(auto_init_db=False)
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as test_client:
        yield test_client


# ----------------------------------------------------------------------
# Unit tests: analytics & validators
# ----------------------------------------------------------------------


def test_percentage_and_threshold_calculations():
    assert calculate_percentage(0, 0) == 0.0
    assert calculate_percentage(3, 4) == 75.0
    assert calculate_percentage(2, 3) == 66.67

    assert classify_attendance_status(0.0, 0) == "No Records"
    assert classify_attendance_status(55.0, 10) == "Critical"
    assert classify_attendance_status(70.0, 10) == "Below 75%"
    assert classify_attendance_status(75.0, 4) == "Healthy"

    # 2/4 = 50% -> +2 Present => 4/6 = 66.67%; +4 Present => 6/8 = 75%
    assert classes_needed_for_threshold(2, 4) == 4
    assert classes_needed_for_threshold(3, 4) == 0


def test_input_validators():
    cleaned_stu, errs_stu = validate_student_payload(
        {"student_name": "Aarav", "roll_number": "cs-101", "department": "CSE", "year": "2"}
    )
    assert errs_stu == []
    assert cleaned_stu["roll_number"] == "CS-101"
    assert cleaned_stu["year"] == 2

    _, bad_stu = validate_student_payload(
        {"student_name": "A", "roll_number": "!", "department": "", "year": 7}
    )
    assert len(bad_stu) == 4

    cleaned_sub, errs_sub = validate_subject_payload(
        {"subject_name": "Database Systems", "subject_code": "cs301"}
    )
    assert errs_sub == []
    assert cleaned_sub["subject_code"] == "CS301"

    _, bad_batch = validate_attendance_batch(
        {"subject_id": "abc", "attendance_date": "2099-01-01", "records": []}
    )
    assert len(bad_batch) >= 3


# ----------------------------------------------------------------------
# End-to-end PostgreSQL + Flask integration tests
# ----------------------------------------------------------------------


def _register_and_login(client):
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Dr. Meera Nair",
            "email": "meera@college.edu",
            "department": "Computer Science",
            "password": "securepassword",
        },
    )
    assert res.status_code == 201
    return res.get_json()["faculty"]


def test_auth_protection_and_login_flow(client):
    # Protected endpoint rejects unauthenticated access
    assert client.get("/api/dashboard").status_code == 401

    me_before = client.get("/api/auth/me").get_json()
    assert me_before["authenticated"] is False
    assert me_before["has_faculty"] is False

    _register_and_login(client)
    me_after = client.get("/api/auth/me").get_json()
    assert me_after["authenticated"] is True
    assert me_after["has_faculty"] is True

    client.post("/api/auth/logout")
    assert client.get("/api/dashboard").status_code == 401

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "meera@college.edu", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/auth/login",
        json={"email": "meera@college.edu", "password": "securepassword"},
    )
    assert good_login.status_code == 200


def test_full_attendance_workflow_and_reports(client):
    _register_and_login(client)

    # 1. Create Students
    s1 = client.post(
        "/api/students",
        json={
            "student_name": "Ananya Verma",
            "roll_number": "CS26-01",
            "department": "Computer Science",
            "year": 2,
        },
    )
    s2 = client.post(
        "/api/students",
        json={
            "student_name": "Rohan Kapoor",
            "roll_number": "CS26-02",
            "department": "Computer Science",
            "year": 2,
        },
    )
    assert s1.status_code == 201
    assert s2.status_code == 201
    sid1 = s1.get_json()["student"]["student_id"]
    sid2 = s2.get_json()["student"]["student_id"]

    # Duplicate roll number blocked
    dup = client.post(
        "/api/students",
        json={
            "student_name": "Duplicate",
            "roll_number": "cs26-01",
            "department": "Computer Science",
            "year": 2,
        },
    )
    assert dup.status_code == 409

    # Edit student
    upd = client.put(
        f"/api/students/{sid2}",
        json={
            "student_name": "Rohan K. Kapoor",
            "roll_number": "CS26-02",
            "department": "Computer Science",
            "year": 2,
        },
    )
    assert upd.status_code == 200
    assert upd.get_json()["student"]["student_name"] == "Rohan K. Kapoor"

    # 2. Create Subject
    sub = client.post(
        "/api/subjects",
        json={"subject_name": "Database Management", "subject_code": "CS301"},
    )
    assert sub.status_code == 201
    sub_id = sub.get_json()["subject"]["subject_id"]

    # 3. Record 4 days of attendance (Ananya: 4/4 = 100%, Rohan: 2/4 = 50% -> below 75%)
    today = date.today()
    for offset in range(4):
        day = (today - timedelta(days=offset)).isoformat()
        rohan_status = "Present" if offset < 2 else "Absent"
        rec_res = client.post(
            "/api/attendance/record",
            json={
                "subject_id": sub_id,
                "attendance_date": day,
                "records": [
                    {"student_id": sid1, "status": "Present"},
                    {"student_id": sid2, "status": rohan_status},
                ],
            },
        )
        assert rec_res.status_code == 200
        assert rec_res.get_json()["saved_count"] == 2

    # Re-recording same date updates cleanly via ON CONFLICT without duplicating
    upsert_res = client.post(
        "/api/attendance/record",
        json={
            "subject_id": sub_id,
            "attendance_date": today.isoformat(),
            "records": [
                {"student_id": sid1, "status": "Present"},
                {"student_id": sid2, "status": "Present"},
            ],
        },
    )
    assert upsert_res.status_code == 200

    # 4. Verify Dashboard KPIs
    dash = client.get("/api/dashboard").get_json()
    assert dash["kpis"]["total_students"] == 2
    assert dash["kpis"]["total_subjects"] == 1
    assert dash["kpis"]["today_attendance"]["present_count"] == 2
    assert dash["kpis"]["today_attendance"]["percentage"] == 100.0
    assert dash["kpis"]["below_75_count"] == 1
    assert dash["low_attendance_students"][0]["student_id"] == sid2
    assert dash["low_attendance_students"][0]["attendance_percentage"] == 50.0

    # 5. Verify Search & Filter Students
    filtered = client.get("/api/students?search=Rohan&status=below75").get_json()
    assert filtered["filtered_count"] == 1
    assert filtered["students"][0]["roll_number"] == "CS26-02"

    # 6. Verify Subject Report & Student Report & Low Attendance Report
    sub_rep = client.get(f"/api/reports/subject/{sub_id}").get_json()
    assert sub_rep["summary"]["sessions_held"] == 4
    assert sub_rep["summary"]["students_below_75"] == 1

    stu_rep = client.get(f"/api/reports/student/{sid2}").get_json()
    assert stu_rep["summary"]["attendance_percentage"] == 50.0
    assert stu_rep["summary"]["classes_needed"] == 4

    low_rep = client.get("/api/reports/low-attendance").get_json()
    assert low_rep["count"] == 1

    # 7. Delete student cascades properly
    del_res = client.delete(f"/api/students/{sid2}")
    assert del_res.status_code == 200
    assert client.get("/api/dashboard").get_json()["kpis"]["total_students"] == 1


def test_subject_edit_delete_and_attendance_sheet(client):
    _register_and_login(client)
    stu = client.post(
        "/api/students",
        json={
            "student_name": "Kavya Nair",
            "roll_number": "CS26-09",
            "department": "Computer Science",
            "year": 1,
        },
    ).get_json()["student"]
    sub = client.post(
        "/api/subjects",
        json={"subject_name": "Operating Systems", "subject_code": "CS302"},
    ).get_json()["subject"]

    upd = client.put(
        f"/api/subjects/{sub['subject_id']}",
        json={"subject_name": "Operating Systems Lab", "subject_code": "CS302L"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["subject"]["subject_code"] == "CS302L"

    sheet = client.get(
        f"/api/attendance/sheet?subject_id={sub['subject_id']}&date={date.today().isoformat()}"
    )
    assert sheet.status_code == 200
    sheet_data = sheet.get_json()
    assert len(sheet_data["students"]) == 1
    assert sheet_data["students"][0]["student_id"] == stu["student_id"]

    del_sub = client.delete(f"/api/subjects/{sub['subject_id']}")
    assert del_sub.status_code == 200


def test_frontend_assets_and_dom_ids(client):
    import re

    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)

    for asset in [
        "/static/css/styles.css",
        "/static/js/api.js",
        "/static/js/animations.js",
        "/static/js/charts.js",
        "/static/js/app.js",
    ]:
        resp = client.get(asset)
        assert resp.status_code == 200

    app_js = Path("static/js/app.js").read_text(encoding="utf-8")
    dynamic_ids = {"inline-show-all-btn"}
    referenced_ids = set(re.findall(r'\$\("([a-zA-Z0-9_-]+)"\)', app_js)) - dynamic_ids
    missing_ids = [
        dom_id for dom_id in sorted(referenced_ids) if f'id="{dom_id}"' not in html
    ]
    assert missing_ids == []


def test_settings_persistence_and_custom_subject_fields(client):
    _register_and_login(client)

    # 1. Default settings created in PostgreSQL
    s_res = client.get("/api/settings")
    assert s_res.status_code == 200
    s_data = s_res.get_json()
    assert s_data["settings"]["theme_mode"] == "dark"
    assert s_data["settings"]["attendance_threshold"] == 75.0

    # 2. Update settings (theme, threshold 80%, department, semester, academic year, notifications)
    upd = client.put(
        "/api/settings",
        json={
            "theme_mode": "light",
            "attendance_threshold": 80,
            "default_department": "Information Technology",
            "default_semester": 4,
            "academic_year": "2026-2027",
            "notify_low_attendance": False,
            "notify_daily_summary": True,
            "notify_email_alerts": True,
        },
    )
    assert upd.status_code == 200
    upd_settings = upd.get_json()["settings"]
    assert upd_settings["theme_mode"] == "light"
    assert upd_settings["attendance_threshold"] == 80.0
    assert upd_settings["default_department"] == "Information Technology"
    assert upd_settings["default_semester"] == 4
    assert upd_settings["notify_email_alerts"] is True

    # 3. Update profile & password
    prof = client.put(
        "/api/settings/profile",
        json={
            "full_name": "Dr. Meera S. Nair",
            "email": "meera.s@college.edu",
            "department": "Information Technology",
        },
    )
    assert prof.status_code == 200
    assert prof.get_json()["faculty"]["full_name"] == "Dr. Meera S. Nair"

    pwd = client.put(
        "/api/settings/password",
        json={
            "current_password": "securepassword",
            "new_password": "newpassword456",
            "confirm_password": "newpassword456",
        },
    )
    assert pwd.status_code == 200

    # Verify login works with the updated email & password
    client.post("/api/auth/logout")
    relogin = client.post(
        "/api/auth/login",
        json={"email": "meera.s@college.edu", "password": "newpassword456"},
    )
    assert relogin.status_code == 200
    assert relogin.get_json()["settings"]["attendance_threshold"] == 80.0

    # 4. Custom subject fields & semester filtering in attendance sheet
    sub_res = client.post(
        "/api/subjects",
        json={
            "subject_name": "Cloud Computing",
            "subject_code": "IT401",
            "department": "Information Technology",
            "semester": 4,
            "academic_year": "2026-2027",
        },
    )
    assert sub_res.status_code == 201
    sub = sub_res.get_json()["subject"]
    assert sub["department"] == "Information Technology"
    assert sub["semester"] == 4
    assert sub["academic_year"] == "2026-2027"

    stu_res = client.post(
        "/api/students",
        json={
            "student_name": "Vikram Rao",
            "roll_number": "IT26-01",
            "department": "Information Technology",
            "year": 2,
            "semester": 4,
        },
    )
    assert stu_res.status_code == 201
    stu = stu_res.get_json()["student"]
    assert stu["semester"] == 4

    # Attendance 3/4 = 75% -> Below 80% threshold!
    today = date.today()
    for offset in range(4):
        day = (today - timedelta(days=offset)).isoformat()
        status = "Absent" if offset == 0 else "Present"
        assert (
            client.post(
                "/api/attendance/record",
                json={
                    "subject_id": sub["subject_id"],
                    "attendance_date": day,
                    "records": [{"student_id": stu["student_id"], "status": status}],
                },
            ).status_code
            == 200
        )

    dash = client.get("/api/dashboard").get_json()
    assert dash["kpis"]["threshold"] == 80.0
    assert dash["kpis"]["below_75_count"] == 1
    assert dash["kpis"]["overall_percentage"] == 75.0


