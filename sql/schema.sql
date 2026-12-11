-- AttendEase – Smart Attendance Monitoring System
-- PostgreSQL Database Creation & Schema Script
-- Run as a PostgreSQL superuser to create the database:
--   CREATE DATABASE attendease_db;
-- Then connect to attendease_db (\c attendease_db) and run the statements below.

CREATE TABLE IF NOT EXISTS faculty (
    faculty_id SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    department VARCHAR(100) NOT NULL DEFAULT 'Computer Science',
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS faculty_settings (
    setting_id SERIAL PRIMARY KEY,
    faculty_id INTEGER UNIQUE NOT NULL REFERENCES faculty(faculty_id) ON DELETE CASCADE,
    theme_mode VARCHAR(10) NOT NULL DEFAULT 'dark' CHECK (theme_mode IN ('dark', 'light')),
    attendance_threshold NUMERIC(5,2) NOT NULL DEFAULT 75.00 CHECK (attendance_threshold BETWEEN 1 AND 100),
    default_department VARCHAR(100) NOT NULL DEFAULT 'Computer Science',
    default_semester INTEGER NOT NULL DEFAULT 1 CHECK (default_semester BETWEEN 1 AND 8),
    academic_year VARCHAR(20) NOT NULL DEFAULT '2026-2027',
    notify_low_attendance BOOLEAN NOT NULL DEFAULT TRUE,
    notify_daily_summary BOOLEAN NOT NULL DEFAULT TRUE,
    notify_email_alerts BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS students (
    student_id SERIAL PRIMARY KEY,
    student_name VARCHAR(120) NOT NULL,
    roll_number VARCHAR(40) UNIQUE NOT NULL,
    department VARCHAR(100) NOT NULL,
    year INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
    semester INTEGER NOT NULL DEFAULT 1 CHECK (semester BETWEEN 1 AND 8),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS subjects (
    subject_id SERIAL PRIMARY KEY,
    subject_name VARCHAR(150) NOT NULL,
    subject_code VARCHAR(30) UNIQUE NOT NULL,
    department VARCHAR(100) NOT NULL DEFAULT 'Computer Science',
    semester INTEGER NOT NULL DEFAULT 1 CHECK (semester BETWEEN 1 AND 8),
    academic_year VARCHAR(20) NOT NULL DEFAULT '2026-2027',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS attendance (
    attendance_id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(subject_id) ON DELETE CASCADE,
    attendance_date DATE NOT NULL,
    status VARCHAR(10) NOT NULL CHECK (status IN ('Present', 'Absent')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_student_subject_date UNIQUE (student_id, subject_id, attendance_date)
);

-- Safe idempotent upgrades for existing databases without dropping data
ALTER TABLE students ADD COLUMN IF NOT EXISTS semester INTEGER NOT NULL DEFAULT 1;
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS department VARCHAR(100) NOT NULL DEFAULT 'Computer Science';
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS semester INTEGER NOT NULL DEFAULT 1;
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS academic_year VARCHAR(20) NOT NULL DEFAULT '2026-2027';

CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(attendance_date);
CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_attendance_subject ON attendance(subject_id);
CREATE INDEX IF NOT EXISTS idx_students_department_year ON students(department, year);
CREATE INDEX IF NOT EXISTS idx_students_department_semester ON students(department, semester);
CREATE INDEX IF NOT EXISTS idx_subjects_department_semester ON subjects(department, semester);
