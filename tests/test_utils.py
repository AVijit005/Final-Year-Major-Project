import os
import tempfile
import threading
import time
import unittest
from unittest import mock

import numpy as np

import utils


class _FakeSession:
    def __init__(self, temp_dir, exam_id=1):
        self.temp_dir = temp_dir
        self.exam_id = exam_id
        self.evidence_lock = threading.Lock()


class ViolationTrackerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='exam_tracker_')
        self.session = _FakeSession(self.tmp)
        self.frame = np.zeros((120, 160, 3), dtype=np.uint8)

    def test_sustained_violation_saves_evidence_and_marks(self):
        tracker = utils.ViolationTracker(
            self.session, 'phone', 'Forward', 'PhoneViolation', 0.05,
            lambda d: d * 10.1, (160, 120), 10,
        )
        with mock.patch.object(utils, 'BASE_DIR', self.tmp), \
             mock.patch.object(utils.storage, 'add_violation') as add:
            tracker.observe('Using Phone', self.frame)
            time.sleep(0.07)
            tracker.observe('Using Phone', self.frame)
            tracker.observe('Forward')
            self.assertEqual(add.call_count, 1)
            args = add.call_args[0]
            self.assertEqual(args[0], 1)
            self.assertEqual(args[1], 'Using Phone')
            self.assertGreaterEqual(args[4], 10.1)
            self.assertTrue(args[5])
            evidence = os.path.join(self.tmp, 'static', 'OutputVideos', args[5])
            self.assertTrue(os.path.exists(evidence))
            # Temporary evidence file must be cleaned up after moving.
            self.assertEqual(os.listdir(self.tmp), ['static'])

    def test_short_violation_is_not_reported_and_leaves_no_temp_files(self):
        tracker = utils.ViolationTracker(
            self.session, 'phone', 'Forward', 'PhoneViolation', 1.0,
            lambda d: d * 10.1, (160, 120), 10,
        )
        with mock.patch.object(utils, 'BASE_DIR', self.tmp), \
             mock.patch.object(utils.storage, 'add_violation') as add:
            tracker.observe('Using Phone', self.frame)
            tracker.observe('Forward')
            add.assert_not_called()
            self.assertEqual(os.listdir(self.tmp), [])


class AudioAndSessionTests(unittest.TestCase):
    def test_short_audio_blip_is_ignored(self):
        import datetime
        session = mock.MagicMock()
        session.stop_event = threading.Event()
        recorder = utils.Recorder(session)
        with mock.patch.object(recorder, 'write') as write:
            begin = datetime.datetime.now()
            recorder._finish_sound([b'\x00' * 100], begin)
            write.assert_not_called()
            begin_old = begin - datetime.timedelta(seconds=2)
            recorder._finish_sound([b'\x00' * 100], begin_old)
            write.assert_called_once()

    def test_second_exam_is_rejected_while_camera_busy(self):
        class FakeSession:
            def __init__(self, exam_id, student_id, name, path):
                self.exam_id = exam_id
                self.student_id = student_id
                self._stopped = False
                self.started = False
            def start(self):
                self.started = True
            def stop(self):
                self._stopped = True
        with mock.patch.object(utils, 'ProctoringSession', FakeSession):
            utils._active_session = None
            s1 = utils.start_session(1, 10, 'A', 'p')
            self.assertTrue(s1.started)
            self.assertIs(utils.start_session(1, 10, 'A', 'p'), s1)
            with self.assertRaises(RuntimeError):
                utils.start_session(2, 20, 'B', 'p')
            self.assertFalse(s1._stopped)
            utils.stop_session_for_student(10)
            self.assertTrue(s1._stopped)
            self.assertIsNone(utils.get_active_session())
            utils._active_session = None


if __name__ == '__main__':
    unittest.main()
