import functools
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time

import cv2
from dotenv import load_dotenv
from flask import (
    Flask, Response, abort, flash, g, jsonify, redirect, render_template,
    request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import storage
import utils
from questions import QUESTIONS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))
EXAM_DURATION_SECONDS = 300
EXAM_SUBMIT_GRACE_SECONDS = 10

app = Flask(__name__, template_folder='templates', static_folder='static')
_env_secret = (os.getenv('SECRET_KEY') or '').strip()
_WEAK_SECRETS = ('exam_proctor_secret_key_2026', 'replace_with_a_long_random_secret')
if not _env_secret or len(_env_secret) < 16 or _env_secret in _WEAK_SECRETS:
    _env_secret = secrets.token_hex(32)
    print('Warning: SECRET_KEY not configured securely; generated an ephemeral key.')
app.secret_key = _env_secret
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=(os.getenv('COOKIE_SECURE', '0') == '1'),
)

DATABASE = storage.DATABASE


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE, timeout=20.0)
        db.execute("PRAGMA journal_mode=WAL;")
    return db


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def _is_hashed(value):
    return isinstance(value, str) and (
        value.startswith('scrypt:') or value.startswith('pbkdf2:')
    )


def init_db():
    conn = sqlite3.connect(DATABASE, timeout=20.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        cur = conn.cursor()
        cur.execute('''
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'STUDENT',
                exam_status TEXT DEFAULT 'not given'
            );
        ''')
        cur.execute("SELECT COUNT(*) FROM students")
        if cur.fetchone()[0] == 0:
            seed_data = [
                ('Admin', 'admin@test.com', generate_password_hash('admin123'), 'ADMIN', 'not given'),
                ('Student', 'student@test.com', generate_password_hash('123456'), 'STUDENT', 'not given'),
                ('Demo Student', 'student2@test.com', generate_password_hash('123456'), 'STUDENT', 'not given'),
            ]
            cur.executemany(
                "INSERT INTO students (name, email, password, role, exam_status) VALUES (?, ?, ?, ?, ?)",
                seed_data,
            )
        # Hash any legacy plaintext passwords once.
        rows = cur.execute("SELECT id, password FROM students").fetchall()
        for row_id, pwd in rows:
            if not _is_hashed(pwd):
                cur.execute(
                    "UPDATE students SET password=? WHERE id=?",
                    (generate_password_hash(str(pwd)), row_id),
                )
        conn.commit()
    finally:
        conn.close()
    storage.init_storage()


init_db()


# ---------- CSRF ----------
def get_csrf_token():
    token = session.get('_csrf_token')
    if not token:
        token = secrets.token_urlsafe(32)
        session['_csrf_token'] = token
    return token


@app.context_processor
def inject_csrf_token():
    return {'csrf_token': get_csrf_token}


# ---------- Security headers ----------
@app.after_request
def add_security_headers(response):
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'same-origin')
    if 'studentInfo' in session or request.path in ('/login', '/logout', '/health'):
        response.headers.setdefault('Cache-Control', 'no-store')
    return response


# ---------- Health check ----------
@app.route('/health')
def health():
    db_ok = True
    try:
        get_db().execute('SELECT 1').fetchone()
    except Exception:
        db_ok = False
    sensors = {
        'face_recognition': utils.face_recognition is not None,
        'mediapipe': utils.mp is not None,
        'audio': utils.pyaudio is not None,
        'screen_capture': utils.pyautogui is not None and utils.gw is not None,
        'keyboard': utils.keyboard is not None,
        'yolo_weights': os.path.exists(os.path.join(BASE_DIR, 'yolov8n.pt')),
    }
    payload = {
        'status': 'ok' if db_ok else 'degraded',
        'database': 'ok' if db_ok else 'error',
        'proctoring_active': utils.get_active_session() is not None,
        'sensors': sensors,
    }
    return jsonify(payload), (200 if db_ok else 503)


# ---------- Login rate limiting ----------
_login_lock = threading.Lock()
_login_attempts = {}
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 300
LOGIN_LOCKOUT_SECONDS = 60


def _login_key():
    return (request.remote_addr or 'unknown', (request.form.get('username') or '').strip().lower())


def _login_locked_remaining(key):
    with _login_lock:
        entry = _login_attempts.get(key)
        if not entry:
            return 0
        now = time.time()
        if entry.get('locked_until', 0) > now:
            return int(entry['locked_until'] - now) + 1
        if now - entry.get('first_failure', now) > LOGIN_WINDOW_SECONDS:
            _login_attempts.pop(key, None)
        return 0


def _record_login_failure(key):
    with _login_lock:
        now = time.time()
        entry = _login_attempts.get(key)
        if not entry or now - entry.get('first_failure', now) > LOGIN_WINDOW_SECONDS:
            entry = {'count': 0, 'first_failure': now, 'locked_until': 0}
        entry['count'] += 1
        if entry['count'] >= LOGIN_MAX_FAILURES:
            entry['locked_until'] = now + LOGIN_LOCKOUT_SECONDS
            entry['count'] = 0
            entry['first_failure'] = now
        _login_attempts[key] = entry


def _clear_login_failures(key):
    with _login_lock:
        _login_attempts.pop(key, None)


def _validate_password(password):
    if len(password) < 8:
        return 'Password must be at least 8 characters long.'
    if password.lower() == password or password.upper() == password:
        return 'Password must contain both upper and lower case letters.'
    if not any(ch.isdigit() for ch in password):
        return 'Password must contain at least one digit.'
    return None


@app.before_request
def csrf_protect():
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        sent = request.headers.get('X-CSRFToken') or request.form.get('_csrf_token')
        expected = session.get('_csrf_token')
        if not sent or not expected or not hmac.compare_digest(str(sent), str(expected)):
            if request.path.startswith('/exam/') or request.path == '/systemCheck' or request.is_json:
                return jsonify({'error': 'Invalid or missing CSRF token'}), 400
            flash('Invalid or missing security token. Please retry.', 'error')
            return redirect(url_for('main'))


# ---------- Auth decorators ----------
def _session_role():
    user = session.get('studentInfo') or {}
    return str(user.get('Role', '')).upper()


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if 'studentInfo' not in session:
            return redirect(url_for('main'))
        return view(*args, **kwargs)
    return wrapped


def student_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if 'studentInfo' not in session:
            return redirect(url_for('main'))
        if _session_role() != 'STUDENT':
            flash('Student access required.', 'error')
            return redirect(url_for('adminStudents'))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if 'studentInfo' not in session or _session_role() != 'ADMIN':
            flash('Admin access required.', 'error')
            return redirect(url_for('main'))
        return view(*args, **kwargs)
    return wrapped


def _remove_profile_files(student_id):
    profiles_dir = os.path.join(app.static_folder, 'Profiles')
    os.makedirs(profiles_dir, exist_ok=True)
    prefix = f"{int(student_id)}_profile."
    for fname in os.listdir(profiles_dir):
        if fname.startswith(prefix):
            try:
                os.remove(os.path.join(profiles_dir, fname))
            except Exception:
                pass


# ---------- Camera stream for face enrollment ----------
def capture_by_frames():
    global cap
    try:
        while True:
            with utils.camera_lock:
                if utils.cap is None or not utils.cap.isOpened():
                    utils.cap = utils.open_camera()
                if utils.cap is None:
                    break
                success, frame = utils.cap.read()
            if not success or frame is None:
                time.sleep(0.05)
                continue
            detector = getattr(utils, '_haar_detector', None)
            if detector is not None:
                try:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    faces = detector.detectMultiScale(gray, 1.2, 4)
                    for (x, y, w, h) in faces:
                        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                except Exception:
                    pass
            ret, buffer = cv2.imencode('.jpg', frame)
            if not ret:
                continue
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    finally:
        utils.release_face_camera()


# ---------- Login ----------
@app.route('/')
def main():
    return render_template('login.html')


@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    rate_key = _login_key()
    locked = _login_locked_remaining(rate_key)
    if locked:
        flash(f'Too many failed login attempts. Try again in {locked} seconds.', category='error')
        return redirect(url_for('main'))
    db = get_db()
    rows = db.execute(
        "SELECT id, name, email, password, role, exam_status FROM students "
        "WHERE email=? OR name=?",
        (username, username),
    ).fetchall()
    matched = None
    for row in rows:
        try:
            if check_password_hash(row[3], password):
                matched = row
                break
        except Exception:
            continue
    if matched is None:
        _record_login_failure(rate_key)
        flash('Your Email or Password is incorrect, try again.', category='error')
        return redirect(url_for('main'))

    _clear_login_failures(rate_key)
    std_id, name, email, _pwd, role, exam_status = matched
    if str(role).lower() == 'student' and exam_status == 'given':
        flash('You already gave the exam', 'error')
        return redirect(url_for('main'))

    session.clear()
    session['studentInfo'] = {
        'Id': std_id,
        'Name': name,
        'Email': email,
        'Role': role,
    }
    get_csrf_token()
    if str(role).lower() == 'student':
        return redirect(url_for('rules'))
    return redirect(url_for('adminStudents'))


@app.route('/logout')
def logout():
    user = session.get('studentInfo') or {}
    if str(user.get('Role', '')).upper() == 'STUDENT':
        try:
            utils.stop_session_for_student(user.get('Id'))
        except Exception:
            pass
        utils.release_face_camera()
    session.clear()
    return redirect(url_for('main'))


# ---------- Student flow ----------
@app.route('/rules')
@student_required
def rules():
    return render_template('ExamRules.html')


@app.route('/faceInput')
@student_required
def faceInput():
    student = session['studentInfo']
    db = get_db()
    row = db.execute("SELECT exam_status FROM students WHERE id=?", (student['Id'],)).fetchone()
    if row and row[0] == 'given':
        flash('You have already taken the exam.', 'error')
        return redirect(url_for('main'))
    # Entering face input starts a fresh capture; remove any stale profile so
    # abandoning a retake cannot leave an old photo usable by recognition.
    _remove_profile_files(student['Id'])
    session.pop('profileName', None)
    session.pop('systemCheckPassed', None)
    return render_template('ExamFaceInput.html')


@app.route('/video_capture')
@student_required
def video_capture():
    if utils.get_active_session() is not None:
        return Response('Camera is in use by an active exam.', status=409, mimetype='text/plain')
    return Response(capture_by_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/saveFaceInput', methods=['POST'])
@student_required
def saveFaceInput():
    student = session['studentInfo']
    db = get_db()
    row = db.execute("SELECT exam_status FROM students WHERE id=?", (student['Id'],)).fetchone()
    if row and row[0] == 'given':
        flash('You have already taken the exam.', 'error')
        return redirect(url_for('main'))

    frame = None
    success = False
    with utils.camera_lock:
        try:
            if utils.cap is not None and utils.cap.isOpened():
                success, frame = utils.cap.read()
        except Exception:
            success, frame = False, None
        finally:
            if utils.cap is not None:
                try:
                    utils.cap.release()
                except Exception:
                    pass
                utils.cap = None
        if not success or frame is None:
            cam = utils.open_camera()
            if cam is not None:
                try:
                    success, frame = cam.read()
                finally:
                    cam.release()

    if not success or frame is None:
        flash('Could not capture frame from webcam. Please retry.', 'error')
        return redirect(url_for('faceInput'))

    detected = utils.detect_face_in_frame(frame)
    if detected is False:
        flash('No face detected in snapshot. Please look directly into the camera and click Save Image again.', 'error')
        return redirect(url_for('faceInput'))
    if detected is None:
        flash('No face detector is available. Install mediapipe or face-recognition and retry.', 'error')
        return redirect(url_for('faceInput'))

    _remove_profile_files(student['Id'])
    profile_name = f"{student['Id']}_profile.jpg"
    out_dir = os.path.join(app.static_folder, 'Profiles')
    os.makedirs(out_dir, exist_ok=True)
    full_path = os.path.join(out_dir, profile_name)
    if not cv2.imwrite(full_path, frame):
        flash('Could not save the captured image. Please retry.', 'error')
        return redirect(url_for('faceInput'))

    session['profileName'] = profile_name
    session.pop('systemCheckPassed', None)
    return redirect(url_for('confirmFaceInput'))


@app.route('/confirmFaceInput')
@student_required
def confirmFaceInput():
    utils.release_face_camera()
    profile = session.get('profileName', '')
    return render_template('ExamConfirmFaceInput.html', profile=profile)


@app.route('/systemCheck', methods=['GET'])
@student_required
def systemCheck():
    return render_template('ExamSystemCheck.html')


@app.route('/systemCheck', methods=['POST'])
@student_required
def systemCheckRoute():
    exam_data = request.get_json(silent=True)
    if not isinstance(exam_data, dict):
        return jsonify({'error': 'Invalid request body'}), 400
    input_str = exam_data.get('input', '')
    if not isinstance(input_str, str):
        return jsonify({'error': 'Invalid input'}), 400
    values = [part.strip() for part in input_str.split(';')]
    if len(values) != 2 or any(part != '✔ Available' for part in values):
        session['systemCheckPassed'] = False
        output = 'systemCheckError'
    else:
        session['systemCheckPassed'] = True
        output = 'exam'
    return jsonify({'output': output})


@app.route('/systemCheckError')
@student_required
def systemCheckError():
    return render_template('ExamSystemCheckError.html')


def _student_profile_path(student_id, profile_name=''):
    profiles_dir = os.path.join(app.static_folder, 'Profiles')
    if profile_name:
        candidate = os.path.join(profiles_dir, os.path.basename(profile_name))
        if os.path.exists(candidate):
            return candidate
    default = os.path.join(profiles_dir, f"{int(student_id)}_profile.jpg")
    return default if os.path.exists(default) else None


@app.route('/exam')
@student_required
def exam():
    student = session['studentInfo']
    db = get_db()
    row = db.execute("SELECT exam_status FROM students WHERE id=?", (student['Id'],)).fetchone()
    if row and row[0] == 'given':
        flash('You have already taken the exam.', 'error')
        return redirect(url_for('main'))

    profile_path = _student_profile_path(student['Id'], session.get('profileName', ''))
    if profile_path is None:
        flash('Please capture and confirm your face image before starting the exam.', 'error')
        return redirect(url_for('faceInput'))
    session['profileName'] = os.path.basename(profile_path)

    if not session.get('systemCheckPassed'):
        flash('Please complete the system compatibility check first.', 'error')
        return redirect(url_for('systemCheck'))

    existing = storage.get_active_exam(student['Id'])
    exam_row = existing or storage.create_or_get_active_exam(
        student['Id'], student['Name'], session['profileName']
    )
    try:
        utils.start_session(exam_row['Id'], student['Id'], student['Name'], profile_path)
    except Exception as exc:
        if existing is None:
            storage.delete_in_progress_exam(exam_row['Id'])
        flash(f'Could not start proctoring camera: {exc}', 'error')
        return redirect(url_for('systemCheck'))

    remaining = max(0, int(EXAM_DURATION_SECONDS - (time.time() - exam_row['StartedAt'])))
    questions_payload = [
        {'title': q['title'], 'choices': q['choices']} for q in QUESTIONS
    ]
    exam_config = {'remaining_seconds': remaining, 'exam_id': exam_row['Id']}
    return render_template(
        'Exam.html', questions=questions_payload, exam_config=exam_config
    )


@app.route('/exam/start', methods=['POST'])
@student_required
def exam_start():
    student = session['studentInfo']
    if not session.get('systemCheckPassed'):
        return jsonify({'error': 'System compatibility check is required.'}), 403
    db = get_db()
    row = db.execute("SELECT exam_status FROM students WHERE id=?", (student['Id'],)).fetchone()
    if row and row[0] == 'given':
        return jsonify({'error': 'You have already taken the exam.'}), 409
    profile_path = _student_profile_path(student['Id'], session.get('profileName', ''))
    if profile_path is None:
        return jsonify({'error': 'Face profile is missing.'}), 400
    exam_row = storage.get_active_exam(student['Id'])
    existing = exam_row is not None
    if exam_row is None:
        exam_row = storage.create_or_get_active_exam(
            student['Id'], student['Name'], os.path.basename(profile_path)
        )
    try:
        utils.start_session(exam_row['Id'], student['Id'], student['Name'], profile_path)
    except Exception as exc:
        if not existing:
            storage.delete_in_progress_exam(exam_row['Id'])
        return jsonify({'error': f'Could not start proctoring: {exc}'}), 503
    remaining = max(0, int(EXAM_DURATION_SECONDS - (time.time() - exam_row['StartedAt'])))
    return jsonify({'ok': True, 'exam_id': exam_row['Id'], 'remaining_seconds': remaining})


def _grade_answers(answers):
    total = len(QUESTIONS)
    correct = 0
    if not isinstance(answers, list):
        return 0
    for idx, q in enumerate(QUESTIONS):
        if idx >= len(answers):
            continue
        ans = answers[idx]
        if isinstance(ans, bool) or not isinstance(ans, int):
            continue
        if 0 <= ans < len(q['choices']) and ans == q['answer_index']:
            correct += 1
    return max(0, min(100, int(round((correct / total) * 100))))


@app.route('/exam/submit', methods=['POST'])
@student_required
def exam_submit():
    student = session['studentInfo']
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Invalid request body'}), 400
    answers = payload.get('answers', [])
    exam_row = storage.get_active_exam(student['Id'])
    if exam_row is None:
        return jsonify({'error': 'No active exam session.'}), 409

    try:
        utils.stop_session(exam_row['Id'])
    except Exception as exc:
        print(f"Proctoring stop warning: {exc}")

    # Enforce the server-side deadline so the client-side timer cannot be bypassed.
    deadline = (exam_row.get('StartedAt') or time.time()) + EXAM_DURATION_SECONDS + EXAM_SUBMIT_GRACE_SECONDS
    if time.time() > deadline:
        answers = []

    penalty = storage.get_penalty(exam_row['Id'])
    trust_score = max(0.0, 100.0 - penalty)
    total_mark = _grade_answers(answers)

    if trust_score < 70:
        status = 'Fail(Cheating)'
        link = 'showResultFail'
    elif total_mark < 50:
        status = 'Fail'
        link = 'showResultFail'
    else:
        status = 'Pass'
        link = 'showResultPass'

    if not storage.finalize_exam(exam_row['Id'], total_mark, penalty, trust_score, status):
        return jsonify({'error': 'Exam already submitted.'}), 409

    return jsonify({
        'output': f"{student['Name']};{total_mark};{status}",
        'link': link,
        'id': exam_row['Id'],
        'status': status,
        'total_mark': total_mark,
        'trust_score': trust_score,
    })


# ---------- Result pages ----------
@app.route('/showResultPass/<int:result_id>')
@login_required
def showResultPass(result_id):
    result = storage.get_result_by_id(result_id)
    if not result:
        abort(404)
    if _session_role() == 'STUDENT' and result['StId'] != session['studentInfo'].get('Id'):
        abort(403)
    if result['Status'] != 'Pass':
        return redirect(url_for('showResultFail', result_id=result_id))
    return render_template('ExamResultPass.html', result=result)


@app.route('/showResultFail/<int:result_id>')
@login_required
def showResultFail(result_id):
    result = storage.get_result_by_id(result_id)
    if not result:
        abort(404)
    if _session_role() == 'STUDENT' and result['StId'] != session['studentInfo'].get('Id'):
        abort(403)
    if result['Status'] == 'Pass':
        return redirect(url_for('showResultPass', result_id=result_id))
    return render_template('ExamResultFail.html', result=result)


# ---------- Admin ----------
@app.route('/adminResults')
@admin_required
def adminResults():
    results = storage.get_results()
    return render_template('Results.html', results=results)


@app.route('/adminResultDetails/<int:resultId>')
@admin_required
def adminResultDetails(resultId):
    details = storage.get_result_details(resultId)
    if not details['Result']:
        flash('Result record not found.', 'error')
        return redirect(url_for('adminResults'))
    return render_template('ResultDetails.html', resultDetials=details)


_EVIDENCE_RE = re.compile(r'^[A-Za-z0-9_.-]+$')


@app.route('/adminResultDetailsVideo/<path:videoInfo>')
@admin_required
def adminResultDetailsVideo(videoInfo):
    parts = videoInfo.split(';')
    if len(parts) != 2:
        flash('Invalid evidence reference.', 'error')
        return redirect(url_for('adminResults'))
    raw_filename, raw_result_id = parts
    if os.path.basename(raw_filename) != raw_filename or not _EVIDENCE_RE.match(raw_filename):
        flash('Invalid evidence filename.', 'error')
        return redirect(url_for('adminResults'))
    try:
        result_id = int(raw_result_id)
    except (TypeError, ValueError):
        flash('Invalid result reference.', 'error')
        return redirect(url_for('adminResults'))
    if not storage.violation_exists(result_id, raw_filename):
        flash(f'Evidence file {raw_filename} is not linked to this result.', 'error')
        return redirect(url_for('adminResultDetails', resultId=result_id))

    folder = 'OutputAudios' if raw_filename.lower().endswith('.wav') else 'OutputVideos'
    target_dir = os.path.join(app.static_folder, folder)
    target_path = os.path.join(target_dir, raw_filename)
    if not os.path.exists(target_path):
        flash(f'Evidence file {raw_filename} is not found on disk.', 'error')
        return redirect(url_for('adminResultDetails', resultId=result_id))

    media_path = url_for('static', filename=f'{folder}/{raw_filename}')
    return render_template(
        'ResultDetailsVideo.html',
        mediaPath=media_path,
        filename=raw_filename,
        resultId=result_id,
    )


@app.route('/adminStudents')
@admin_required
def adminStudents():
    db = get_db()
    data = db.execute(
        "SELECT id, name, email, password, role, exam_status FROM students WHERE role='STUDENT'"
    ).fetchall()
    return render_template('Students.html', students=data)


@app.route('/insertStudent', methods=['POST'])
@admin_required
def insertStudent():
    name = request.form.get('username', '').strip()
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '').strip()
    if not name or not email or not password:
        flash('All fields are required.', 'error')
        return redirect(url_for('adminStudents'))
    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        flash('Please enter a valid email address.', 'error')
        return redirect(url_for('adminStudents'))
    policy_error = _validate_password(password)
    if policy_error:
        flash(policy_error, 'error')
        return redirect(url_for('adminStudents'))
    try:
        db = get_db()
        db.execute(
            "INSERT INTO students (name, email, password, role, exam_status) "
            "VALUES (?, ?, ?, 'STUDENT', 'not given')",
            (name, email, generate_password_hash(password)),
        )
        db.commit()
        flash('Student added successfully.', 'success')
    except sqlite3.IntegrityError:
        flash('A student with this email already exists.', 'error')
    except Exception as exc:
        print(f'Error adding student: {exc}')
        flash('Could not add student due to a server error.', 'error')
    return redirect(url_for('adminStudents'))


@app.route('/deleteStudent/<int:stdId>', methods=['POST'])
@admin_required
def deleteStudent(stdId):
    try:
        try:
            utils.stop_session_for_student(stdId)
        except Exception:
            pass
        db = get_db()
        cur = db.execute("DELETE FROM students WHERE id=? AND role='STUDENT'", (stdId,))
        db.commit()
        if cur.rowcount > 0:
            _remove_profile_files(stdId)
            links = storage.delete_student_exam_data(stdId)
            for link in links:
                name = os.path.basename(str(link))
                for sub in ('OutputVideos', 'OutputAudios'):
                    path = os.path.join(app.static_folder, sub, name)
                    try:
                        if name and os.path.isfile(path):
                            os.remove(path)
                    except OSError:
                        pass
            flash('Record Has Been Deleted Successfully', 'success')
        else:
            flash('Student not found or cannot be deleted.', 'error')
    except Exception as exc:
        print(f'Error deleting student: {exc}')
        flash('Could not delete student due to a server error.', 'error')
    return redirect(url_for('adminStudents'))


@app.route('/updateStudent', methods=['POST'])
@admin_required
def updateStudent():
    id_data = request.form.get('id', '').strip()
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '').strip()
    if not id_data or not name or not email:
        flash('Name, email, and student ID are required.', 'error')
        return redirect(url_for('adminStudents'))
    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        flash('Please enter a valid email address.', 'error')
        return redirect(url_for('adminStudents'))
    try:
        std_id = int(id_data)
    except ValueError:
        flash('Invalid student ID.', 'error')
        return redirect(url_for('adminStudents'))
    if password:
        policy_error = _validate_password(password)
        if policy_error:
            flash(policy_error, 'error')
            return redirect(url_for('adminStudents'))
    try:
        db = get_db()
        if password:
            cur = db.execute(
                "UPDATE students SET name=?, email=?, password=? "
                "WHERE id=? AND role='STUDENT'",
                (name, email, generate_password_hash(password), std_id),
            )
        else:
            cur = db.execute(
                "UPDATE students SET name=?, email=? WHERE id=? AND role='STUDENT'",
                (name, email, std_id),
            )
        db.commit()
        if cur.rowcount > 0:
            flash('Student updated successfully.', 'success')
        else:
            flash('Student not found.', 'error')
    except sqlite3.IntegrityError:
        flash('Email already belongs to another user.', 'error')
    except Exception as exc:
        print(f'Error updating student: {exc}')
        flash('Could not update student due to a server error.', 'error')
    return redirect(url_for('adminStudents'))


if __name__ == '__main__':
    app.run(
        host=os.getenv('HOST', '127.0.0.1'),
        port=int(os.getenv('PORT', '5000')),
        debug=False,
    )
