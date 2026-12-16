#!/usr/bin/env python
"""Seed presentation-ready demo data into exam_system.db.

Idempotent: safe to run multiple times. Creates/ensures:
  * the three login accounts (admin / student / demo student)
  * Exam #1  -> Fail(Cheating) with 5 linked MTOP video evidences
  * Exam #2  -> Pass certificate for Demo Student
  * every student unlocked (exam_status = 'not given')

Usage (from the project root, with the venv active):
    python seed_demo.py
"""
import os
import sqlite3
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import storage
from werkzeug.security import generate_password_hash

DEMO_ACCOUNTS = [
    ("Admin", "admin@test.com", "admin123", "ADMIN"),
    ("Student", "student@test.com", "123456", "STUDENT"),
    ("Demo Student", "student2@test.com", "123456", "STUDENT"),
]

FAIL_PROFILE = "Student_001Profile.jpg"
PASS_PROFILE = "Demo Student_002Profile.jpg"

DEMO_VIOLATIONS = [
    ("More than one person is detected", "2026-11-04 12:40:56", "65 seconds", 97.0, "MTOPViolation2519.mp4"),
    ("More than one person is detected", "2026-11-04 12:42:01", "76 seconds", 114.0, "MTOPViolation48319.mp4"),
    ("More than one person is detected", "2026-11-04 13:32:11", "17 seconds", 25.0, "MTOPViolation35983.mp4"),
    ("More than one person is detected", "2026-11-04 13:32:40", "7 seconds", 10.0, "MTOPViolation34114.mp4"),
    ("More than one person is detected", "2026-11-04 13:32:52", "81 seconds", 121.0, "MTOPViolation39338.mp4"),
]


def _is_hashed(value):
    return isinstance(value, str) and (
        value.startswith("scrypt:") or value.startswith("pbkdf2:")
    )


def ensure_accounts(conn):
    created = 0
    for name, email, password, role in DEMO_ACCOUNTS:
        row = conn.execute("SELECT id FROM students WHERE email=?", (email,)).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO students (name, email, password, role, exam_status) "
                "VALUES (?, ?, ?, ?, 'not given')",
                (name, email, generate_password_hash(password), role),
            )
            created += 1
    return created


def ensure_fail_exam(conn):
    """Exam for student id=2: Fail(Cheating) with penalty 367 / trust 0."""
    started = time.mktime(time.strptime("2026-11-04", "%Y-%m-%d"))
    row = conn.execute(
        "SELECT id FROM exam_sessions WHERE student_id=2 AND status='submitted' "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row is None:
        cur = conn.execute(
            "INSERT INTO exam_sessions "
            "(student_id, student_name, status, started_at, submitted_at, "
            " total_mark, penalty, trust_score, result_status, profile_name) "
            "VALUES (?, ?, 'submitted', ?, ?, ?, ?, ?, ?, ?)",
            (2, "Student", started, started, 40, 367.0, 0.0,
             "Fail(Cheating)", FAIL_PROFILE),
        )
        exam_id = cur.lastrowid
        action = "created"
    else:
        exam_id = row[0]
        conn.execute(
            "UPDATE exam_sessions SET total_mark=?, penalty=?, trust_score=?, "
            "result_status=?, profile_name=?, status='submitted' WHERE id=?",
            (40, 367.0, 0.0, "Fail(Cheating)", FAIL_PROFILE, exam_id),
        )
        action = "updated"
    return exam_id, action


def ensure_violations(conn, exam_id):
    existing = conn.execute(
        "SELECT COUNT(*) FROM violations WHERE exam_id=?", (exam_id,)
    ).fetchone()[0]
    if existing >= len(DEMO_VIOLATIONS):
        return 0
    # Clear partial rows so re-runs converge to exactly the demo set.
    conn.execute("DELETE FROM violations WHERE exam_id=?", (exam_id,))
    for name, when, duration, mark, link in DEMO_VIOLATIONS:
        conn.execute(
            "INSERT INTO violations (exam_id, name, time, duration, mark, link) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (exam_id, name, when, duration, mark, link),
        )
    return len(DEMO_VIOLATIONS)


def ensure_pass_exam(conn):
    """Exam for student id=3 (Demo Student): Pass with trust 100."""
    started = time.time() - 300
    row = conn.execute(
        "SELECT id FROM exam_sessions WHERE student_id=3 AND status='submitted' "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row is None:
        cur = conn.execute(
            "INSERT INTO exam_sessions "
            "(student_id, student_name, status, started_at, submitted_at, "
            " total_mark, penalty, trust_score, result_status, profile_name) "
            "VALUES (?, ?, 'submitted', ?, ?, ?, ?, ?, ?, ?)",
            (3, "Demo Student", started, started, 85, 0.0, 100.0,
             "Pass", PASS_PROFILE),
        )
        return cur.lastrowid, "created"
    exam_id = row[0]
    conn.execute(
        "UPDATE exam_sessions SET total_mark=?, penalty=?, trust_score=?, "
        "result_status=?, profile_name=?, status='submitted' WHERE id=?",
        (85, 0.0, 100.0, "Pass", PASS_PROFILE, exam_id),
    )
    return exam_id, "updated"


def unlock_students(conn):
    conn.execute("UPDATE students SET exam_status='not given' WHERE role='STUDENT'")


def check_assets():
    missing = []
    videos_dir = os.path.join(BASE_DIR, "static", "OutputVideos")
    profiles_dir = os.path.join(BASE_DIR, "static", "Profiles")
    for _, _, _, _, link in DEMO_VIOLATIONS:
        if not os.path.exists(os.path.join(videos_dir, link)):
            missing.append(f"static/OutputVideos/{link}")
    for profile in (FAIL_PROFILE, PASS_PROFILE):
        if not os.path.exists(os.path.join(profiles_dir, profile)):
            missing.append(f"static/Profiles/{profile}")
    return missing


def main():
    print("Seeding demo data ...")
    storage.init_storage()  # creates tables; runs legacy JSON migration if empty
    conn = sqlite3.connect(storage.DATABASE, timeout=20.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        accounts = ensure_accounts(conn)
        fail_id, fail_action = ensure_fail_exam(conn)
        violations = ensure_violations(conn, fail_id)
        pass_id, pass_action = ensure_pass_exam(conn)
        unlock_students(conn)
        conn.commit()

        exams = conn.execute(
            "SELECT id, student_id, result_status, total_mark, penalty, trust_score "
            "FROM exam_sessions ORDER BY id"
        ).fetchall()
        vcount = conn.execute("SELECT COUNT(*) FROM violations").fetchone()[0]
        students = conn.execute(
            "SELECT email, exam_status FROM students ORDER BY id"
        ).fetchall()

        print(f"  accounts created : {accounts}")
        print(f"  exam #{fail_id}   : {fail_action} -> Fail(Cheating) "
              f"(mark 40, penalty 367, trust 0)")
        print(f"  violations added : {violations}")
        print(f"  exam #{pass_id}   : {pass_action} -> Pass "
              f"(mark 85, trust 100)")
        print(f"  exams in db      : {len(exams)}")
        print(f"  violations in db : {vcount}")
        for email, status in students:
            print(f"    - {email} ({status})")

        missing = check_assets()
        if missing:
            print("\nWARNING: demo evidence files missing on disk:")
            for path in missing:
                print(f"  - {path}")
            print("  Admin 'Watch Video' will report these as not found.")
        else:
            print("\nAll evidence assets present on disk.")
        print("\nDone. Start the server with run.bat / python app.py")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
