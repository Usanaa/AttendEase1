# AttendEase – Smart Attendance Monitoring System

A modern, responsive, full-stack attendance monitoring web application built for college faculty using **HTML, CSS, JavaScript**, **Python Flask**, and **PostgreSQL (`psycopg2`)**.

## Features

- **Faculty Authentication & Dashboard**: Secure faculty registration & login (`werkzeug.security` password hashing + Flask sessions) with live KPIs (`Total Students`, `Total Subjects`, `Today's Attendance`, `Students Below 75%`), interactive SVG charts, subject-wise progress bars, and recent activity.
- **Student Management**: Add, edit, delete, view, search, and filter students by name, roll number, department, year, and attendance standing.
- **Subject Management**: Add, edit, delete, and view subjects with per-subject attendance rates and session counts.
- **Daily Attendance Recording**: Select a subject and date, mark individual students as **Present** or **Absent** (or use bulk **Mark All Present / Absent**), and save permanently to PostgreSQL (`ON CONFLICT` upsert prevents duplicates and supports updates).
- **Automatic Percentage & 75% Alert Engine**: Automatically calculates attendance percentages, classifies standing (`Healthy`, `Below 75%`, `Critical`), and computes how many consecutive Present classes are needed to reach 75%.
- **Subject-wise, Student-wise & Low Attendance Reports**: Date-range filterable reports with CSV export and print-ready formatting.
- **Animated Educational UI**: Light Pink, Pure White, Light Violet, and Soft Lavender palette with Light/Dark theme toggle, multidirectional rotating dotted rings, orbiting academic icons, and floating educational symbols.

## Folder Structure

```text
attendease/
├── app.py                   # Flask application factory & REST API routes
├── config.py                # Environment & database configuration
├── db.py                    # psycopg2 connection & PostgreSQL schema initializer
├── requirements.txt         # Python dependencies
├── .env.example             # Sample environment variables
├── sql/
│   └── schema.sql           # PostgreSQL database tables & indexes
├── services/
│   ├── __init__.py
│   ├── analytics.py         # Percentage calculation, loops, conditionals & reports
│   └── validators.py        # Input validation helpers
├── static/
│   ├── css/styles.css       # Light/Dark themes, responsive grids & animations
│   └── js/
│       ├── api.js           # Fetch API wrapper
│       ├── animations.js    # Educational SVG symbols & orbit hydration
│       ├── charts.js        # Interactive SVG bar, donut & trend charts
│       └── app.js           # Frontend application controller
├── templates/
│   └── index.html           # Main HTML template
└── tests/
    └── test_app.py          # Pytest integration suite against PostgreSQL
```

## PostgreSQL Setup Instructions

1. **Create the PostgreSQL database** (connect via `psql` or pgAdmin):
   ```sql
   CREATE DATABASE attendease_db;
   ```
2. **Apply the schema** (`sql/schema.sql`):
   ```bash
   psql -U postgres -d attendease_db -f sql/schema.sql
   ```
   *(Note: Running `python db.py` or `python app.py` also automatically creates `attendease_db` and applies `sql/schema.sql` if the configured PostgreSQL user has `CREATEDB` privilege.)*

## Running the Application

1. **Create and activate a virtual environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Configure environment variables**:
   ```bash
   cp .env.example .env
   ```
   Update `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `SECRET_KEY` in `.env` to match your PostgreSQL credentials.
4. **Start the Flask server**:
   ```bash
   python app.py
   ```
5. Open `http://127.0.0.1:5050` in your browser, create your faculty account on the **Create Account** tab, and start adding subjects, students, and daily attendance.

## Running Tests

```bash
pytest -v
```
