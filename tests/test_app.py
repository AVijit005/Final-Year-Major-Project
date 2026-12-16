import os
import re
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

_TMP_DIR = tempfile.mkdtemp(prefix='exam_test_')
os.environ['DATABASE_PATH'] = os.path.join(_TMP_DIR, 'test.db')
os.environ['SECRET_KEY'] = 'test-secret-key-for-automated-tests-only'

import app as app_module
from questions import QUESTIONS
import storage
import utils


class AppTestCase(unittest.TestCase):
    def setUp(self):
        conn = sqlite3.connect(app_module.DATABASE)
        for table in ('violations', 'exam_sessions', 'students'):
            try:
                conn.execute(f'DELETE FROM {table}')
            except sqlite3.OperationalError:
                pass
        try:
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('students','exam_sessions','violations')")
        except sqlite3.OperationalError:
            pass
        conn.commit()
        conn.close()
        app_module.init_db()
        app_module._login_attempts.clear()
        self.client = app_module.app.test_client()
        self.client.testing = True
        self._profile_ids = []

    def tearDown(self):
        for sid in self._profile_ids:
            app_module._remove_profile_files(sid)

    def _csrf_from(self, html):
        m = re.search(r'name="_csrf_token" value="([^"]+)"', html)
        if not m:
            m = re.search(r'name="csrf-token" content="([^"]+)"', html)
        self.assertIsNotNone(m)
        return m.group(1)

    def _from_html_csrf(self, html):
        m = re.search(r'name="csrf-token" content="([^"]+)"', html)
        self.assertIsNotNone(m)
        return m.group(1)

    def _page_csrf(self, path='/'):
        rv = self.client.get(path)
        self.assertEqual(rv.status_code, 200)
        return self._csrf_from(rv.get_data(as_text=True))

    def login(self, username, password):
        token = self._page_csrf('/')
        return self.client.post('/login', data={
            'username': username, 'password': password, '_csrf_token': token
        })

    def logout(self):
        self.client.get('/logout')

    def make_profile(self, student_id):
        profiles_dir = os.path.join(app_module.app.static_folder, 'Profiles')
        os.makedirs(profiles_dir, exist_ok=True)
        path = os.path.join(profiles_dir, f'{student_id}_profile.jpg')
        with open(path, 'wb') as f:
            f.write(b'\xff\xd8\xff\xd9')
        self._profile_ids.append(student_id)
        return os.path.basename(path)

    def prepare_student_exam(self, username='student@test.com', password='123456'):
        rv = self.login(username, password)
        self.assertEqual(rv.status_code, 302)
        with self.client.session_transaction() as sess:
            sid = sess['studentInfo']['Id']
            sess['systemCheckPassed'] = True
            sess['profileName'] = self.make_profile(sid)
        return sid

    def start_exam_with_patch(self):
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            self.assertEqual(rv.status_code, 200)
            html = rv.get_data(as_text=True)
            token = self._from_html_csrf(html)
            return html, token

    def test_csrf_required_for_login(self):
        rv = self.client.post('/login', data={'username': 'student@test.com', 'password': '123456'})
        self.assertEqual(rv.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertNotIn('studentInfo', sess)

    def test_login_and_role_separation(self):
        rv = self.login('student@test.com', '123456')
        self.assertEqual(rv.status_code, 302)
        self.assertIn('/rules', rv.headers['Location'])
        self.assertEqual(self.client.get('/adminStudents').status_code, 302)
        self.logout()
        self.client.get('/logout')
        rv = self.login('admin@test.com', 'admin123')
        self.assertIn('/adminStudents', rv.headers['Location'])
        self.assertEqual(self.client.get('/rules').status_code, 302)
        self.assertEqual(self.client.get('/exam').status_code, 302)

    def test_login_already_given_does_not_create_session(self):
        conn = sqlite3.connect(app_module.DATABASE)
        conn.execute("UPDATE students SET exam_status='given' WHERE email='student@test.com'")
        conn.commit()
        conn.close()
        rv = self.login('student@test.com', '123456')
        self.assertEqual(rv.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertNotIn('studentInfo', sess)

    def test_passwords_are_hashed(self):
        conn = sqlite3.connect(app_module.DATABASE)
        rows = conn.execute("SELECT password FROM students").fetchall()
        conn.close()
        self.assertTrue(rows)
        for (pwd,) in rows:
            self.assertTrue(pwd.startswith(('scrypt:', 'pbkdf2:')), pwd)

    def test_unauth_routes_redirect(self):
        for route in ['/rules', '/faceInput', '/video_capture',
                      '/confirmFaceInput', '/systemCheck', '/exam',
                      '/adminStudents', '/adminResults']:
            rv = self.client.get(route)
            self.assertEqual(rv.status_code, 302, route)
        # State-changing face capture is POST-only and CSRF-protected.
        self.assertEqual(self.client.get('/saveFaceInput').status_code, 405)

    def test_admin_crud_and_protection(self):
        self.login('admin@test.com', 'admin123')
        token = self._page_csrf('/adminStudents')
        rv = self.client.post('/insertStudent', data={
            'username': 'Alice', 'email': 'alice@example.com', 'password': 'Passw0rd1',
            '_csrf_token': token,
        })
        self.assertEqual(rv.status_code, 302)
        conn = sqlite3.connect(app_module.DATABASE)
        row = conn.execute(
            "SELECT id, password, role FROM students WHERE email='alice@example.com'"
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertTrue(row[1].startswith(('scrypt:', 'pbkdf2:')))
        alice_id = row[0]
        self.client.post('/updateStudent', data={
            'id': '1', 'name': 'Hacked', 'email': 'hacked@example.com', 'password': '',
            '_csrf_token': token,
        })
        admin = conn.execute("SELECT name FROM students WHERE id=1").fetchone()
        self.assertEqual(admin[0], 'Admin')
        old_hash = row[1]
        self.client.post('/updateStudent', data={
            'id': str(alice_id), 'name': 'Alice Updated', 'email': 'alice@example.com',
            'password': '', '_csrf_token': token,
        })
        new_hash = conn.execute("SELECT password FROM students WHERE id=?", (alice_id,)).fetchone()[0]
        self.assertEqual(old_hash, new_hash)
        self.client.post(f'/deleteStudent/{alice_id}', data={'_csrf_token': token})
        self.assertIsNone(conn.execute("SELECT id FROM students WHERE id=?", (alice_id,)).fetchone())
        conn.close()

    def test_system_check_rejects_unavailable(self):
        self.login('student@test.com', '123456')
        token = self._page_csrf('/systemCheck')
        rv = self.client.post('/systemCheck', json={'input': '✖ Not available;✔ Available'},
                              headers={'X-CSRFToken': token})
        self.assertEqual(rv.status_code, 200)
        self.assertEqual(rv.get_json()['output'], 'systemCheckError')
        rv = self.client.post('/systemCheck', json={'input': '✔ Available;✔ Available'},
                              headers={'X-CSRFToken': token})
        self.assertEqual(rv.get_json()['output'], 'exam')

    def test_exam_questions_do_not_leak_answers_and_submit_grades(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            html, token = self.start_exam_with_patch()
            self.assertIn(QUESTIONS[0]['title'], html)
            self.assertNotIn('answer_index', html)
            rv = self.client.post('/exam/start', json={}, headers={'X-CSRFToken': token})
            self.assertEqual(rv.status_code, 200)
            exam_id = rv.get_json()['exam_id']
            answers = [q['answer_index'] for q in QUESTIONS]
            rv = self.client.post('/exam/submit', json={'answers': answers},
                                  headers={'X-CSRFToken': token})
            self.assertEqual(rv.status_code, 200)
            data = rv.get_json()
            self.assertEqual(data['status'], 'Pass')
            self.assertEqual(data['total_mark'], 100)
            self.assertEqual(data['id'], exam_id)
            rv2 = self.client.post('/exam/submit', json={'answers': answers},
                                   headers={'X-CSRFToken': token})
            self.assertEqual(rv2.status_code, 409)
            rv = self.client.get(f'/showResultPass/{exam_id}')
            self.assertEqual(rv.status_code, 200)
            self.assertIn('Congratulations', rv.get_data(as_text=True))
            conn = sqlite3.connect(app_module.DATABASE)
            status = conn.execute("SELECT exam_status FROM students WHERE id=?", (sid,)).fetchone()[0]
            conn.close()
            self.assertEqual(status, 'given')

    def test_submit_requires_csrf_and_active_exam(self):
        self.prepare_student_exam()
        rv = self.client.post('/exam/submit', json={'answers': []})
        self.assertEqual(rv.status_code, 400)
        token = self._page_csrf('/systemCheck')
        rv = self.client.post('/exam/submit', json={'answers': []},
                              headers={'X-CSRFToken': token})
        self.assertEqual(rv.status_code, 409)

    def test_trust_threshold_boundary(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        exam_id = storage.get_active_exam(sid)['Id']
        storage.add_violation(exam_id, 'Test', 'now', '1 seconds', 30, '')
        answers = [q['answer_index'] for q in QUESTIONS]
        rv = self.client.post('/exam/submit', json={'answers': answers},
                              headers={'X-CSRFToken': token})
        data = rv.get_json()
        self.assertEqual(data['trust_score'], 70)
        self.assertEqual(data['status'], 'Pass')

    def test_cheating_threshold_and_score_fail(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        exam_id = storage.get_active_exam(sid)['Id']
        storage.add_violation(exam_id, 'Test', 'now', '1 seconds', 30.1, '')
        answers = [q['answer_index'] for q in QUESTIONS]
        rv = self.client.post('/exam/submit', json={'answers': answers},
                              headers={'X-CSRFToken': token})
        data = rv.get_json()
        self.assertEqual(data['status'], 'Fail(Cheating)')
        rv = self.client.get(f'/showResultFail/{exam_id}')
        self.assertEqual(rv.status_code, 200)
        self.assertIn('Exam Violated', rv.get_data(as_text=True))

    def test_wrong_answers_fail(self):
        self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        rv = self.client.post('/exam/submit', json={'answers': [999] * 15},
                              headers={'X-CSRFToken': token})
        data = rv.get_json()
        self.assertEqual(data['total_mark'], 0)
        self.assertEqual(data['status'], 'Fail')


    def test_delete_student_cascades_sessions_violations_and_evidence(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()),              mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        answers = [q['answer_index'] for q in QUESTIONS]
        rv = self.client.post('/exam/submit', json={'answers': answers},
                              headers={'X-CSRFToken': token})
        exam_id = rv.get_json()['id']
        out_dir = os.path.join(app_module.app.static_folder, 'OutputVideos')
        os.makedirs(out_dir, exist_ok=True)
        evidence_name = f'PhoneViolation_{exam_id}_testevidence.mp4'
        evidence_path = os.path.join(out_dir, evidence_name)
        with open(evidence_path, 'wb') as f:
            f.write(b'fake-video')
        try:
            storage.add_violation(exam_id, 'Using Phone', 'now', '2 seconds', 20.1, evidence_name)
            self.logout()
            self.login('admin@test.com', 'admin123')
            token = self._page_csrf('/adminStudents')
            rv = self.client.post(f'/deleteStudent/{sid}', data={'_csrf_token': token})
            self.assertEqual(rv.status_code, 302)
            self.assertFalse(os.path.exists(evidence_path))
            self.assertIsNone(storage.get_result_by_id(exam_id))
            conn = sqlite3.connect(app_module.DATABASE)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM students WHERE id=?', (sid,)).fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM exam_sessions WHERE student_id=?', (sid,)).fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM violations WHERE exam_id=?', (exam_id,)).fetchone()[0], 0)
            conn.close()
        finally:
            if os.path.exists(evidence_path):
                os.remove(evidence_path)

    def test_exam_start_requires_system_check(self):
        rv = self.login('student@test.com', '123456')
        self.assertEqual(rv.status_code, 302)
        with self.client.session_transaction() as sess:
            sid = sess['studentInfo']['Id']
            sess['profileName'] = self.make_profile(sid)
            sess.pop('systemCheckPassed', None)
        token = self._page_csrf('/')
        rv = self.client.post('/exam/start', headers={'X-CSRFToken': token})
        self.assertEqual(rv.status_code, 403)


    def test_face_input_retake_clears_old_profile_and_save_requires_csrf(self):
        rv = self.login('student@test.com', '123456')
        self.assertEqual(rv.status_code, 302)
        with self.client.session_transaction() as sess:
            sid = sess['studentInfo']['Id']
        profile_name = self.make_profile(sid)
        with self.client.session_transaction() as sess:
            sess['profileName'] = profile_name
            sess['systemCheckPassed'] = True
        profiles_dir = os.path.join(app_module.app.static_folder, 'Profiles')
        profile_path = os.path.join(profiles_dir, profile_name)
        self.assertTrue(os.path.exists(profile_path))
        rv = self.client.get('/faceInput')
        self.assertEqual(rv.status_code, 200)
        self.assertFalse(os.path.exists(profile_path))
        with self.client.session_transaction() as sess:
            self.assertNotIn('profileName', sess)
            self.assertNotIn('systemCheckPassed', sess)
        token = self._csrf_from(rv.get_data(as_text=True))
        self.assertEqual(self.client.post('/saveFaceInput').status_code, 302)

    def test_system_check_rejects_forged_status_text(self):
        self.login('student@test.com', '123456')
        token = self._page_csrf('/systemCheck')
        rv = self.client.post('/systemCheck', json={'input': 'Available;Available'},
                              headers={'X-CSRFToken': token})
        self.assertEqual(rv.get_json()['output'], 'systemCheckError')

    def test_late_submission_is_graded_zero(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        exam_id = storage.get_active_exam(sid)['Id']
        conn = sqlite3.connect(app_module.DATABASE)
        conn.execute('UPDATE exam_sessions SET started_at=? WHERE id=?',
                     (time.time() - 3600, exam_id))
        conn.commit()
        conn.close()
        answers = [q['answer_index'] for q in QUESTIONS]
        rv = self.client.post('/exam/submit', json={'answers': answers},
                              headers={'X-CSRFToken': token})
        data = rv.get_json()
        self.assertEqual(data['total_mark'], 0)
        self.assertEqual(data['status'], 'Fail')

    def test_result_page_is_generated_with_valid_evidence_refs(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        exam_id = storage.get_active_exam(sid)['Id']
        out_dir = os.path.join(app_module.app.static_folder, 'OutputVideos')
        os.makedirs(out_dir, exist_ok=True)
        evidence_name = f'PhoneViolation_{exam_id}_reftest.mp4'
        evidence_path = os.path.join(out_dir, evidence_name)
        with open(evidence_path, 'wb') as f:
            f.write(b'fake')
        try:
            storage.add_violation(exam_id, 'Using Phone', 'now', '2 seconds', 20, evidence_name)
            answers = [q['answer_index'] for q in QUESTIONS]
            self.client.post('/exam/submit', json={'answers': answers},
                             headers={'X-CSRFToken': token})
            self.logout()
            self.login('admin@test.com', 'admin123')
            rv = self.client.get(f'/adminResultDetails/{exam_id}')
            self.assertEqual(rv.status_code, 200)
            href = re.search(r'/adminResultDetailsVideo/[^"\']+', rv.get_data(as_text=True))
            self.assertIsNotNone(href)
            rv = self.client.get(href.group(0))
            self.assertEqual(rv.status_code, 200)
            self.assertIn('VideoPlayer.js', rv.get_data(as_text=True))
        finally:
            if os.path.exists(evidence_path):
                os.remove(evidence_path)

    def test_failed_proctoring_start_does_not_leave_active_session(self):
        sid = self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session',
                               side_effect=RuntimeError('Webcam could not be opened')):
            rv = self.client.get('/exam')
        self.assertEqual(rv.status_code, 302)
        self.assertIsNone(storage.get_active_exam(sid))

    def test_health_endpoint_reports_database_and_sensors(self):
        rv = self.client.get('/health')
        self.assertEqual(rv.status_code, 200)
        data = rv.get_json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['database'], 'ok')
        self.assertIn('face_recognition', data['sensors'])
        self.assertIn('audio', data['sensors'])
        self.assertEqual(rv.headers.get('X-Content-Type-Options'), 'nosniff')
        self.assertEqual(rv.headers.get('X-Frame-Options'), 'SAMEORIGIN')

    def test_login_rate_limiting_after_repeated_failures(self):
        for _ in range(app_module.LOGIN_MAX_FAILURES):
            self.login('student@test.com', 'wrong-password')
        rv = self.login('student@test.com', '123456')
        self.assertEqual(rv.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertNotIn('studentInfo', sess)

    def test_weak_password_rejected_on_insert(self):
        self.login('admin@test.com', 'admin123')
        token = self._page_csrf('/adminStudents')
        rv = self.client.post('/insertStudent', data={
            'username': 'Weak', 'email': 'weak@example.com', 'password': 'weak',
            '_csrf_token': token,
        })
        self.assertEqual(rv.status_code, 302)
        conn = sqlite3.connect(app_module.DATABASE)
        self.assertIsNone(conn.execute("SELECT id FROM students WHERE email='weak@example.com'").fetchone())
        conn.close()

    def test_admin_results_and_path_traversal(self):
        self.prepare_student_exam()
        with mock.patch.object(utils, 'start_session', return_value=object()), \
             mock.patch.object(utils, 'stop_session', return_value=None):
            rv = self.client.get('/exam')
            token = self._from_html_csrf(rv.get_data(as_text=True))
        answers = [q['answer_index'] for q in QUESTIONS]
        rv = self.client.post('/exam/submit', json={'answers': answers},
                              headers={'X-CSRFToken': token})
        exam_id = rv.get_json()['id']
        self.logout()
        self.login('admin@test.com', 'admin123')
        rv = self.client.get('/adminResults')
        self.assertEqual(rv.status_code, 200)
        html = rv.get_data(as_text=True)
        self.assertNotIn('System Initializer', html)
        self.assertIn('Student', html)
        rv = self.client.get('/adminResultDetails/%d' % exam_id)
        self.assertEqual(rv.status_code, 200)
        rv = self.client.get(f'/adminResultDetailsVideo/..%2F..%2F.env;{exam_id}')
        self.assertEqual(rv.status_code, 302)
        self.logout()
        self.prepare_student_exam('student2@test.com', '123456')
        rv = self.client.get(f'/showResultPass/{exam_id}')
        self.assertEqual(rv.status_code, 403)


if __name__ == '__main__':
    unittest.main()
