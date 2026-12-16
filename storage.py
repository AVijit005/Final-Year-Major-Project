import json
import os
import sqlite3
import threading
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE_DIR, '.env'))
except Exception:
    pass
DATABASE = os.getenv('DATABASE_PATH', os.path.join(BASE_DIR, 'exam_system.db'))
if not os.path.isabs(DATABASE):
    DATABASE = os.path.join(BASE_DIR, DATABASE)

_storage_lock = threading.RLock()


def get_conn():
    conn = sqlite3.connect(DATABASE, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def _row_to_result(row):
    submitted = row['submitted_at']
    date_text = time.strftime('%Y-%m-%d', time.localtime(submitted)) if submitted else ''
    return {
        'Id': row['id'],
        'StId': row['student_id'],
        'Name': row['student_name'],
        'TotalMark': row['total_mark'] if row['total_mark'] is not None else 0,
        'TrustScore': row['trust_score'] if row['trust_score'] is not None else 100,
        'Penalty': row['penalty'] if row['penalty'] is not None else 0,
        'Status': row['result_status'] or '',
        'Date': date_text,
        'Link': row['profile_name'] or '',
        'StartedAt': row['started_at'],
        'SubmittedAt': row['submitted_at'],
    }


def _row_to_violation(row):
    return {
        'Name': row['name'],
        'Time': row['time'],
        'Duration': row['duration'] or '',
        'Mark': row['mark'],
        'Link': row['link'] or '',
        'RId': row['exam_id'],
    }


def init_storage():
    with _storage_lock:
        conn = get_conn()
        try:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS exam_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER NOT NULL,
                    student_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    started_at REAL NOT NULL,
                    submitted_at REAL,
                    total_mark INTEGER,
                    penalty REAL DEFAULT 0,
                    trust_score REAL DEFAULT 100,
                    result_status TEXT,
                    profile_name TEXT DEFAULT ''
                );
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS violations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exam_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    time TEXT NOT NULL,
                    duration TEXT DEFAULT '',
                    mark REAL NOT NULL DEFAULT 0,
                    link TEXT DEFAULT ''
                );
            ''')
            try:
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_exam_active_student "
                    "ON exam_sessions(student_id) WHERE status='in_progress'"
                )
            except sqlite3.IntegrityError:
                pass
            conn.commit()
            default_db = os.path.join(BASE_DIR, 'exam_system.db')
            if os.path.abspath(DATABASE) == os.path.abspath(default_db):
                _migrate_legacy_json(conn)
        finally:
            conn.close()


def _migrate_legacy_json(conn):
    """Import legacy result.json/violation.json once, skipping orphan records."""
    count = conn.execute("SELECT COUNT(*) FROM exam_sessions").fetchone()[0]
    if count:
        return
    result_path = os.path.join(BASE_DIR, 'result.json')
    violation_path = os.path.join(BASE_DIR, 'violation.json')
    results = []
    violations = []
    try:
        if os.path.exists(result_path):
            with open(result_path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
                if isinstance(data, list):
                    results = data
    except Exception:
        results = []
    try:
        if os.path.exists(violation_path):
            with open(violation_path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
                if isinstance(data, list):
                    violations = data
    except Exception:
        violations = []

    imported_ids = set()
    for item in results:
        if not isinstance(item, dict):
            continue
        try:
            exam_id = int(item.get('Id', 0))
        except (TypeError, ValueError):
            continue
        if exam_id <= 0:
            continue  # old "System Initializer" placeholder is intentionally dropped
        try:
            student_id = int(item.get('StId', 0))
        except (TypeError, ValueError):
            student_id = 0
        date_text = str(item.get('Date', '') or '')
        try:
            started = time.mktime(time.strptime(date_text, '%Y-%m-%d'))
        except Exception:
            started = time.time()
        status = str(item.get('Status', '') or '')
        total_mark = item.get('TotalMark', 0)
        trust = item.get('TrustScore', 100)
        try:
            total_mark = int(total_mark)
        except (TypeError, ValueError):
            total_mark = 0
        try:
            trust = float(trust)
        except (TypeError, ValueError):
            trust = 100.0
        try:
            conn.execute(
                "INSERT OR IGNORE INTO exam_sessions "
                "(id, student_id, student_name, status, started_at, submitted_at, "
                "total_mark, penalty, trust_score, result_status, profile_name) "
                "VALUES (?, ?, ?, 'submitted', ?, ?, ?, ?, ?, ?, ?)",
                (
                    exam_id, student_id, str(item.get('Name', 'Student') or 'Student'),
                    started, started, total_mark, max(0.0, 100.0 - trust), trust,
                    status, str(item.get('Link', '') or ''),
                ),
            )
            imported_ids.add(exam_id)
        except sqlite3.Error:
            continue

    for item in violations:
        if not isinstance(item, dict):
            continue
        try:
            rid = int(item.get('RId', 0))
        except (TypeError, ValueError):
            continue
        if rid not in imported_ids:
            continue  # skip orphaned violations with no matching result
        try:
            mark = float(item.get('Mark', 0))
        except (TypeError, ValueError):
            mark = 0.0
        conn.execute(
            "INSERT INTO violations (exam_id, name, time, duration, mark, link) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                rid, str(item.get('Name', 'Violation') or 'Violation'),
                str(item.get('Time', '') or ''), str(item.get('Duration', '') or ''),
                mark, str(item.get('Link', '') or ''),
            ),
        )
    conn.commit()


def create_or_get_active_exam(student_id, student_name, profile_name):
    with _storage_lock:
        conn = get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM exam_sessions WHERE student_id=? AND status='in_progress' "
                "ORDER BY id DESC LIMIT 1",
                (student_id,),
            ).fetchone()
            if row is not None:
                return _row_to_result(row)
            now = time.time()
            cur = conn.execute(
                "INSERT INTO exam_sessions "
                "(student_id, student_name, status, started_at, profile_name) "
                "VALUES (?, ?, 'in_progress', ?, ?)",
                (student_id, student_name, now, profile_name or ''),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM exam_sessions WHERE id=?", (cur.lastrowid,)).fetchone()
            return _row_to_result(row)
        finally:
            conn.close()


def delete_in_progress_exam(exam_id):
    """Remove an unsubmitted exam session (used when proctoring cannot start)."""
    with _storage_lock:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM violations WHERE exam_id=?", (int(exam_id),))
            conn.execute(
                "DELETE FROM exam_sessions WHERE id=? AND status='in_progress'",
                (int(exam_id),),
            )
            conn.commit()
        finally:
            conn.close()


def get_active_exam(student_id):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM exam_sessions WHERE student_id=? AND status='in_progress' "
            "ORDER BY id DESC LIMIT 1",
            (student_id,),
        ).fetchone()
        return _row_to_result(row) if row else None
    finally:
        conn.close()


def get_exam(exam_id):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM exam_sessions WHERE id=?", (exam_id,)).fetchone()
        return _row_to_result(row) if row else None
    finally:
        conn.close()


def get_result_by_id(exam_id):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM exam_sessions WHERE id=? AND status='submitted'", (exam_id,)
        ).fetchone()
        return _row_to_result(row) if row else None
    finally:
        conn.close()


def finalize_exam(exam_id, total_mark, penalty, trust_score, result_status):
    with _storage_lock:
        conn = get_conn()
        try:
            cur = conn.execute(
                "UPDATE exam_sessions SET status='submitted', submitted_at=?, total_mark=?, "
                "penalty=?, trust_score=?, result_status=? "
                "WHERE id=? AND status='in_progress'",
                (time.time(), int(total_mark), float(penalty), float(trust_score),
                 result_status, exam_id),
            )
            if cur.rowcount > 0:
                conn.execute(
                    "UPDATE students SET exam_status='given' "
                    "WHERE id=(SELECT student_id FROM exam_sessions WHERE id=?)",
                    (exam_id,),
                )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def add_violation(exam_id, name, time_str, duration, mark, link):
    with _storage_lock:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO violations (exam_id, name, time, duration, mark, link) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (int(exam_id), str(name), str(time_str), str(duration), float(mark), str(link or '')),
            )
            conn.commit()
        except Exception as exc:
            print(f"Error saving violation: {exc}")
        finally:
            conn.close()


def get_violations(exam_id):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM violations WHERE exam_id=? ORDER BY id ASC", (int(exam_id),)
        ).fetchall()
        return [_row_to_violation(r) for r in rows]
    finally:
        conn.close()


def get_penalty(exam_id):
    conn = get_conn()
    try:
        val = conn.execute(
            "SELECT COALESCE(SUM(mark), 0) FROM violations WHERE exam_id=?", (int(exam_id),)
        ).fetchone()[0]
        return float(val or 0.0)
    finally:
        conn.close()


def get_results():
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM exam_sessions WHERE status='submitted' ORDER BY id ASC"
        ).fetchall()
        return [_row_to_result(r) for r in rows]
    finally:
        conn.close()


def get_result_details(exam_id):
    result = get_result_by_id(exam_id)
    return {
        'Result': [result] if result else [],
        'Violation': get_violations(exam_id) if result else [],
    }


def violation_exists(exam_id, link):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT 1 FROM violations WHERE exam_id=? AND link=? LIMIT 1",
            (int(exam_id), str(link)),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def delete_student_exam_data(student_id):
    """Delete a student's exam sessions and violations, returning removed evidence links."""
    with _storage_lock:
        conn = get_conn()
        try:
            rows = conn.execute(
                "SELECT v.link FROM violations v JOIN exam_sessions e "
                "ON v.exam_id = e.id WHERE e.student_id=?",
                (int(student_id),),
            ).fetchall()
            links = [r['link'] for r in rows]
            conn.execute(
                "DELETE FROM violations WHERE exam_id IN "
                "(SELECT id FROM exam_sessions WHERE student_id=?)",
                (int(student_id),),
            )
            conn.execute("DELETE FROM exam_sessions WHERE student_id=?", (int(student_id),))
            conn.commit()
            return links
        finally:
            conn.close()
