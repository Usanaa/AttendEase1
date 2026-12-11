"""Attendance analytics and reporting logic using Python functions, loops, and conditionals."""

from datetime import date

ATTENDANCE_THRESHOLD = 75.0


def calculate_percentage(present_count: int, total_count: int) -> float:
    """Compute attendance percentage rounded to 2 decimal places."""
    if total_count <= 0:
        return 0.0
    return round((present_count / total_count) * 100.0, 2)


def classify_attendance_status(
    percentage: float,
    total_classes: int,
    threshold: float = ATTENDANCE_THRESHOLD,
) -> str:
    """Classify a student's attendance standing based on the configured threshold."""
    if total_classes <= 0:
        return "No Records"
    critical_cutoff = max(threshold - 15.0, 0.0)
    if percentage < critical_cutoff:
        return "Critical"
    if percentage < threshold:
        t_label = int(threshold) if float(threshold).is_integer() else threshold
        return f"Below {t_label}%"
    return "Healthy"


def classes_needed_for_threshold(
    present_count: int,
    total_count: int,
    target: float = ATTENDANCE_THRESHOLD,
) -> int:
    """Calculate consecutive Present sessions needed to reach at least target%."""
    if total_count <= 0:
        return 1
    if calculate_percentage(present_count, total_count) >= target:
        return 0

    needed = 0
    current_present = present_count
    current_total = total_count
    while (current_present / current_total) * 100.0 < target:
        current_present += 1
        current_total += 1
        needed += 1
        if needed >= 500:
            break
    return needed


def build_student_summaries(
    students: list[dict],
    attendance_rows: list[dict],
    threshold: float = ATTENDANCE_THRESHOLD,
) -> list[dict]:
    """Aggregate attendance metrics per student using loops and conditionals."""
    stats_by_student = {}
    for student in students:
        sid = student["student_id"]
        stats_by_student[sid] = {
            "total_classes": 0,
            "present_count": 0,
            "absent_count": 0,
        }

    for row in attendance_rows:
        sid = row["student_id"]
        if sid not in stats_by_student:
            continue
        stats = stats_by_student[sid]
        stats["total_classes"] += 1
        if row["status"] == "Present":
            stats["present_count"] += 1
        elif row["status"] == "Absent":
            stats["absent_count"] += 1

    summaries = []
    for student in students:
        sid = student["student_id"]
        stats = stats_by_student[sid]
        total = stats["total_classes"]
        present = stats["present_count"]
        absent = stats["absent_count"]
        percentage = calculate_percentage(present, total)
        standing = classify_attendance_status(percentage, total, threshold=threshold)
        is_below = total > 0 and percentage < threshold
        needed = classes_needed_for_threshold(present, total, target=threshold) if is_below else 0

        summaries.append(
            {
                "student_id": sid,
                "student_name": student["student_name"],
                "roll_number": student["roll_number"],
                "department": student["department"],
                "year": student["year"],
                "semester": student.get("semester", 1),
                "total_classes": total,
                "present_count": present,
                "absent_count": absent,
                "attendance_percentage": percentage,
                "standing": standing,
                "is_below_75": is_below,
                "is_below_threshold": is_below,
                "classes_needed": needed,
            }
        )

    return summaries


def filter_students(
    student_summaries: list[dict],
    search: str = "",
    department: str = "",
    year: str = "",
    semester: str = "",
    status_filter: str = "",
) -> list[dict]:
    """Filter student summary records by search term, department, year, semester, and status."""
    query = search.strip().lower()
    dept_filter = department.strip().lower()
    year_filter = str(year).strip()
    semester_filter = str(semester).strip()
    standing_filter = status_filter.strip().lower()

    filtered = []
    for student in student_summaries:
        if query:
            name_match = query in student["student_name"].lower()
            roll_match = query in student["roll_number"].lower()
            dept_match = query in student["department"].lower()
            if not (name_match or roll_match or dept_match):
                continue

        if dept_filter and dept_filter != "all":
            if student["department"].lower() != dept_filter:
                continue

        if year_filter and year_filter.lower() != "all":
            if str(student["year"]) != year_filter:
                continue

        if semester_filter and semester_filter.lower() != "all":
            if str(student.get("semester", 1)) != semester_filter:
                continue

        if standing_filter == "below75":
            if not student["is_below_75"]:
                continue
        elif standing_filter == "healthy":
            if student["total_classes"] == 0 or student["is_below_75"]:
                continue
        elif standing_filter == "norecords":
            if student["total_classes"] > 0:
                continue

        filtered.append(student)

    return filtered


def build_subject_summaries(
    subjects: list[dict],
    attendance_rows: list[dict],
    threshold: float = ATTENDANCE_THRESHOLD,
) -> list[dict]:
    """Aggregate attendance metrics per subject."""
    stats_by_subject = {}
    student_subject_stats = {}

    for subject in subjects:
        sub_id = subject["subject_id"]
        stats_by_subject[sub_id] = {
            "total_records": 0,
            "present_count": 0,
            "absent_count": 0,
            "dates": set(),
        }
        student_subject_stats[sub_id] = {}

    for row in attendance_rows:
        sub_id = row["subject_id"]
        if sub_id not in stats_by_subject:
            continue

        stats = stats_by_subject[sub_id]
        stats["total_records"] += 1
        stats["dates"].add(str(row["attendance_date"]))

        sid = row["student_id"]
        if sid not in student_subject_stats[sub_id]:
            student_subject_stats[sub_id][sid] = {"present": 0, "total": 0}
        student_subject_stats[sub_id][sid]["total"] += 1

        if row["status"] == "Present":
            stats["present_count"] += 1
            student_subject_stats[sub_id][sid]["present"] += 1
        elif row["status"] == "Absent":
            stats["absent_count"] += 1

    summaries = []
    for subject in subjects:
        sub_id = subject["subject_id"]
        stats = stats_by_subject[sub_id]
        total = stats["total_records"]
        present = stats["present_count"]
        absent = stats["absent_count"]
        percentage = calculate_percentage(present, total)

        below_threshold_in_subject = 0
        for _sid, s_counts in student_subject_stats[sub_id].items():
            s_pct = calculate_percentage(s_counts["present"], s_counts["total"])
            if s_counts["total"] > 0 and s_pct < threshold:
                below_threshold_in_subject += 1

        summaries.append(
            {
                "subject_id": sub_id,
                "subject_name": subject["subject_name"],
                "subject_code": subject["subject_code"],
                "department": subject.get("department", "Computer Science"),
                "semester": subject.get("semester", 1),
                "academic_year": subject.get("academic_year", "2026-2027"),
                "sessions_held": len(stats["dates"]),
                "total_records": total,
                "present_count": present,
                "absent_count": absent,
                "attendance_percentage": percentage,
                "students_below_75": below_threshold_in_subject,
            }
        )

    return summaries


def build_daily_trend(attendance_rows: list[dict], max_days: int = 7) -> list[dict]:
    """Build chronological attendance percentages for the most recent active dates."""
    by_date = {}
    for row in attendance_rows:
        day_str = str(row["attendance_date"])
        if day_str not in by_date:
            by_date[day_str] = {"present": 0, "absent": 0, "total": 0}
        by_date[day_str]["total"] += 1
        if row["status"] == "Present":
            by_date[day_str]["present"] += 1
        else:
            by_date[day_str]["absent"] += 1

    sorted_dates = sorted(by_date.keys())[-max_days:]
    trend = []
    for day_str in sorted_dates:
        counts = by_date[day_str]
        trend.append(
            {
                "date": day_str,
                "present_count": counts["present"],
                "absent_count": counts["absent"],
                "total_count": counts["total"],
                "percentage": calculate_percentage(counts["present"], counts["total"]),
            }
        )
    return trend


def build_dashboard_summary(
    students: list[dict],
    subjects: list[dict],
    attendance_rows: list[dict],
    recent_records: list[dict],
    target_date: date | None = None,
    threshold: float = ATTENDANCE_THRESHOLD,
) -> dict:
    """Compile all dashboard KPIs, charts, alerts, and recent activity."""
    today = target_date or date.today()
    today_str = today.isoformat()

    student_summaries = build_student_summaries(students, attendance_rows, threshold=threshold)
    subject_summaries = build_subject_summaries(subjects, attendance_rows, threshold=threshold)

    today_present = 0
    today_absent = 0
    today_total = 0
    overall_present = 0
    overall_total = len(attendance_rows)

    for row in attendance_rows:
        if row["status"] == "Present":
            overall_present += 1
        if str(row["attendance_date"]) == today_str:
            today_total += 1
            if row["status"] == "Present":
                today_present += 1
            else:
                today_absent += 1

    low_attendance_students = []
    health_distribution = {
        "healthy": 0,
        "warning": 0,
        "critical": 0,
        "no_records": 0,
    }
    critical_cutoff = max(threshold - 15.0, 0.0)

    for s in student_summaries:
        if s["total_classes"] == 0:
            health_distribution["no_records"] += 1
        elif s["attendance_percentage"] < critical_cutoff:
            health_distribution["critical"] += 1
            low_attendance_students.append(s)
        elif s["attendance_percentage"] < threshold:
            health_distribution["warning"] += 1
            low_attendance_students.append(s)
        else:
            health_distribution["healthy"] += 1

    low_attendance_students.sort(key=lambda item: item["attendance_percentage"])

    return {
        "kpis": {
            "threshold": threshold,
            "total_students": len(students),
            "total_subjects": len(subjects),
            "today_attendance": {
                "date": today_str,
                "present_count": today_present,
                "absent_count": today_absent,
                "total_marked": today_total,
                "percentage": calculate_percentage(today_present, today_total),
            },
            "below_75_count": len(low_attendance_students),
            "overall_percentage": calculate_percentage(overall_present, overall_total),
        },
        "subject_summaries": subject_summaries,
        "low_attendance_students": low_attendance_students,
        "health_distribution": health_distribution,
        "daily_trend": build_daily_trend(attendance_rows),
        "recent_records": recent_records,
    }


def build_subject_report(
    subject: dict,
    students: list[dict],
    subject_attendance_rows: list[dict],
    threshold: float = ATTENDANCE_THRESHOLD,
) -> dict:
    """Generate a detailed subject-wise attendance report across all students."""
    per_student = {}
    for student in students:
        per_student[student["student_id"]] = {"present": 0, "absent": 0, "total": 0}

    session_dates = set()
    total_present = 0
    for row in subject_attendance_rows:
        session_dates.add(str(row["attendance_date"]))
        sid = row["student_id"]
        if sid not in per_student:
            continue
        per_student[sid]["total"] += 1
        if row["status"] == "Present":
            per_student[sid]["present"] += 1
            total_present += 1
        else:
            per_student[sid]["absent"] += 1

    student_rows = []
    below_count = 0
    for student in students:
        sid = student["student_id"]
        counts = per_student[sid]
        pct = calculate_percentage(counts["present"], counts["total"])
        standing = classify_attendance_status(pct, counts["total"], threshold=threshold)
        is_below = counts["total"] > 0 and pct < threshold
        if is_below:
            below_count += 1
        student_rows.append(
            {
                "student_id": sid,
                "student_name": student["student_name"],
                "roll_number": student["roll_number"],
                "department": student["department"],
                "year": student["year"],
                "semester": student.get("semester", 1),
                "present_count": counts["present"],
                "absent_count": counts["absent"],
                "total_classes": counts["total"],
                "attendance_percentage": pct,
                "standing": standing,
                "is_below_75": is_below,
            }
        )

    total_records = len(subject_attendance_rows)
    return {
        "threshold": threshold,
        "subject": subject,
        "summary": {
            "sessions_held": len(session_dates),
            "total_records": total_records,
            "present_count": total_present,
            "absent_count": total_records - total_present,
            "attendance_percentage": calculate_percentage(total_present, total_records),
            "students_below_75": below_count,
        },
        "students": student_rows,
    }


def build_student_report(
    student: dict,
    subjects: list[dict],
    student_attendance_rows: list[dict],
    threshold: float = ATTENDANCE_THRESHOLD,
) -> dict:
    """Generate a detailed student-wise attendance report across all subjects."""
    by_subject = {}
    for subject in subjects:
        by_subject[subject["subject_id"]] = {"present": 0, "absent": 0, "total": 0}

    overall_present = 0
    for row in student_attendance_rows:
        sub_id = row["subject_id"]
        if sub_id not in by_subject:
            continue
        by_subject[sub_id]["total"] += 1
        if row["status"] == "Present":
            by_subject[sub_id]["present"] += 1
            overall_present += 1
        else:
            by_subject[sub_id]["absent"] += 1

    subject_rows = []
    for subject in subjects:
        sub_id = subject["subject_id"]
        counts = by_subject[sub_id]
        pct = calculate_percentage(counts["present"], counts["total"])
        standing = classify_attendance_status(pct, counts["total"], threshold=threshold)
        subject_rows.append(
            {
                "subject_id": sub_id,
                "subject_name": subject["subject_name"],
                "subject_code": subject["subject_code"],
                "department": subject.get("department", "Computer Science"),
                "semester": subject.get("semester", 1),
                "academic_year": subject.get("academic_year", "2026-2027"),
                "present_count": counts["present"],
                "absent_count": counts["absent"],
                "total_classes": counts["total"],
                "attendance_percentage": pct,
                "standing": standing,
                "is_below_75": counts["total"] > 0 and pct < threshold,
            }
        )

    total_classes = len(student_attendance_rows)
    overall_pct = calculate_percentage(overall_present, total_classes)
    is_below = total_classes > 0 and overall_pct < threshold
    return {
        "threshold": threshold,
        "student": student,
        "summary": {
            "total_classes": total_classes,
            "present_count": overall_present,
            "absent_count": total_classes - overall_present,
            "attendance_percentage": overall_pct,
            "standing": classify_attendance_status(overall_pct, total_classes, threshold=threshold),
            "is_below_75": is_below,
            "classes_needed": classes_needed_for_threshold(
                overall_present, total_classes, target=threshold
            )
            if is_below
            else 0,
        },
        "subjects": subject_rows,
        "history": [
            {
                "attendance_id": row["attendance_id"],
                "subject_id": row["subject_id"],
                "subject_name": row.get("subject_name", ""),
                "subject_code": row.get("subject_code", ""),
                "attendance_date": str(row["attendance_date"]),
                "status": row["status"],
            }
            for row in student_attendance_rows
        ],
    }
