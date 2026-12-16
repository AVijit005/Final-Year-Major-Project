import collections
import datetime
import importlib
import math
import os
import re
import shutil
import struct
import threading
import time
import uuid
import wave

import cv2
import numpy as np

import storage

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _dir in (
    os.path.join(BASE_DIR, 'static', 'Profiles'),
    os.path.join(BASE_DIR, 'static', 'OutputVideos'),
    os.path.join(BASE_DIR, 'static', 'OutputAudios'),
):
    os.makedirs(_dir, exist_ok=True)


def _optional_import(name):
    try:
        return importlib.import_module(name)
    except Exception as exc:
        print(f"Optional dependency '{name}' unavailable: {exc}")
        return None


mp = _optional_import('mediapipe')
keyboard = _optional_import('keyboard')
pyautogui = _optional_import('pyautogui')
gw = _optional_import('pygetwindow')
face_recognition = _optional_import('face_recognition')
pyaudio = _optional_import('pyaudio')

CANONICAL_FACE_3D = np.array([
    [0.0, 0.0, 0.0],           # Nose tip (1)
    [0.0, 330.0, -65.0],       # Chin (152)
    [-225.0, -170.0, -135.0],  # Left eye outer corner (33)
    [225.0, -170.0, -135.0],   # Right eye outer corner (263)
    [-150.0, 150.0, -125.0],   # Left mouth corner (61)
    [150.0, 150.0, -125.0],    # Right mouth corner (291)
], dtype=np.float64)
POSE_LANDMARKS = (1, 152, 33, 263, 61, 291)

TRIGGER_RMS = 15
RATE = 16000
TIMEOUT_SECS = 0.5
FRAME_SECS = 0.25
CUSHION_SECS = 1
SHORT_NORMALIZE = 1.0 / 32768.0
FORMAT = pyaudio.paInt16 if pyaudio else 2
CHANNELS = 1
SHORT_WIDTH = 2
CHUNK = int(RATE * FRAME_SECS)
CUSHION_FRAMES = int(CUSHION_SECS / FRAME_SECS)
MIN_SOUND_SECONDS = 0.75
ELECTRONIC_DEVICE_CLASSES = ('cell phone', 'remote')
_BROWSER_TITLE_RE = re.compile(r'\b(chrome|firefox|edge|brave|opera)\b')
_EXAM_TITLE_RE = re.compile(r'\bexam\b')

# Face-input camera helpers. The exam engine owns its own VideoSource instance.
cap = None
camera_lock = threading.Lock()

HAAR_PATH = os.path.join(BASE_DIR, 'Haarcascades', 'haarcascade_frontalface_default.xml')
_haar_detector = None
if hasattr(cv2, 'CascadeClassifier') and os.path.exists(HAAR_PATH):
    try:
        _d = cv2.CascadeClassifier(HAAR_PATH)
        if hasattr(_d, 'empty') and not _d.empty():
            _haar_detector = _d
    except Exception:
        _haar_detector = None

_mp_face_detection = None
if mp is not None:
    try:
        _mp_face_detection = mp.solutions.face_detection.FaceDetection(
            model_selection=1, min_detection_confidence=0.35
        )
    except Exception:
        _mp_face_detection = None

_yolo_model = None
_yolo_loaded = False
_yolo_lock = threading.Lock()


def get_yolo_model():
    global _yolo_model, _yolo_loaded
    if _yolo_loaded:
        return _yolo_model
    with _yolo_lock:
        if _yolo_loaded:
            return _yolo_model
        _yolo_loaded = True
        try:
            from ultralytics import YOLO
            weights = os.path.join(BASE_DIR, 'yolov8n.pt')
            _yolo_model = YOLO(weights)
        except Exception as exc:
            print(f"Warning: YOLOv8 model loading failed: {exc}")
            _yolo_model = None
        return _yolo_model


def open_camera():
    for idx in (0, 1, 2):
        for backend in (cv2.CAP_DSHOW, None):
            try:
                c = cv2.VideoCapture(idx, backend) if backend is not None else cv2.VideoCapture(idx)
                if c is not None and c.isOpened():
                    ok, frame = c.read()
                    if ok and frame is not None:
                        return c
                if c is not None:
                    c.release()
            except Exception:
                pass
    return None


def release_face_camera():
    global cap
    with camera_lock:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
            cap = None


def detect_face_in_frame(frame):
    """Return True/False if a detector is available, otherwise None."""
    if frame is None:
        return None
    if face_recognition is not None:
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            small = cv2.resize(rgb, (0, 0), fx=0.5, fy=0.5)
            return len(face_recognition.face_locations(small)) > 0
        except Exception:
            pass
    if _mp_face_detection is not None:
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = _mp_face_detection.process(rgb)
            return bool(res.detections)
        except Exception:
            pass
    if _haar_detector is not None:
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = _haar_detector.detectMultiScale(gray, 1.2, 4)
            return len(faces) > 0
        except Exception:
            pass
    return None


def encode_face_from_image(path):
    if face_recognition is None or not path or not os.path.exists(path):
        return None
    try:
        image = face_recognition.load_image_file(path)
        encodings = face_recognition.face_encodings(image)
        if encodings:
            return encodings[0]
    except Exception as exc:
        print(f"Could not encode profile image {path}: {exc}")
    return None


class VideoSource:
    """Single camera reader that publishes the latest frame to all workers."""

    def __init__(self):
        self.cap = open_camera()
        if self.cap is None or not self.cap.isOpened():
            if self.cap is not None:
                try:
                    self.cap.release()
                except Exception:
                    pass
            raise RuntimeError('Webcam could not be opened')
        self._cond = threading.Condition()
        self._latest = None
        self._seq = 0
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            try:
                ok, frame = self.cap.read()
            except Exception:
                ok, frame = False, None
            if ok and frame is not None:
                with self._cond:
                    self._latest = frame
                    self._seq += 1
                    self._cond.notify_all()
                time.sleep(0.01)
            else:
                time.sleep(0.05)

    def get_frame(self, last_seq, timeout=0.5):
        with self._cond:
            if self._seq == last_seq and self._running:
                self._cond.wait(timeout)
            if self._seq > last_seq and self._latest is not None:
                return self._latest.copy(), self._seq
            return None, last_seq

    def release(self):
        self._running = False
        with self._cond:
            self._cond.notify_all()
        self._thread.join(timeout=2)
        try:
            self.cap.release()
        except Exception:
            pass


class ViolationTracker:
    def __init__(self, session, key, neutral, prefix, min_seconds, mark_fn, size, fps):
        self.session = session
        self.key = key
        self.neutral = neutral
        self.prefix = prefix
        self.min_seconds = min_seconds
        self.mark_fn = mark_fn
        self.size = size
        self.fps = fps
        self.current = neutral
        self.start = 0.0
        self.flagged = False
        self.writer = None
        self.temp_path = ''
        self._last_frame_ts = 0.0

    def _open_writer(self):
        os.makedirs(self.session.temp_dir, exist_ok=True)
        temp_path = os.path.join(self.session.temp_dir, f"{self.key}_{uuid.uuid4().hex}.mp4")
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        writer = cv2.VideoWriter(temp_path, fourcc, self.fps, self.size)
        if not writer.isOpened():
            try:
                writer.release()
            except Exception:
                pass
            print(f"Warning: could not open video writer for {self.key}")
            return None, ''
        self._last_frame_ts = 0.0
        return writer, temp_path

    def _write_frame(self, frame, now=None):
        if frame is None or self.writer is None:
            return
        try:
            if frame.shape[1] != self.size[0] or frame.shape[0] != self.size[1]:
                frame = cv2.resize(frame, self.size)
            now = time.monotonic() if now is None else now
            if not self._last_frame_ts:
                repeats = 1
            else:
                elapsed = max(0.0, now - self._last_frame_ts)
                repeats = max(1, min(int(round(elapsed * self.fps)), max(1, self.fps * 2)))
            self._last_frame_ts = now
            for _ in range(repeats):
                self.writer.write(frame)
        except Exception as exc:
            print(f"Video write error ({self.key}): {exc}")

    def observe(self, label, frame=None):
        with self.session.evidence_lock:
            now = time.monotonic()
            if label == self.neutral:
                if self.current != self.neutral:
                    self._finish(now)
                self.current = self.neutral
                return
            if self.current == self.neutral:
                self.current = label
                self.start = now
                self.flagged = False
                self.writer, self.temp_path = self._open_writer()
                self._write_frame(frame, now)
            elif label == self.current:
                self._write_frame(frame, now)
                if now - self.start >= self.min_seconds:
                    self.flagged = True
            else:
                self._finish(now)
                self.current = label
                self.start = now
                self.flagged = False
                self.writer, self.temp_path = self._open_writer()
                self._write_frame(frame, now)

    def _finish(self, now):
        if self.writer is not None:
            try:
                self.writer.release()
            except Exception:
                pass
            self.writer = None
        temp_path = self.temp_path
        self.temp_path = ''
        if self.flagged and self.current != self.neutral:
            duration = max(1, math.ceil(now - self.start))
            link = ''
            if temp_path and os.path.exists(temp_path) and os.path.getsize(temp_path) > 0:
                out_name = f"{self.prefix}{self.session.exam_id}_{uuid.uuid4().hex}.mp4"
                out_dir = os.path.join(BASE_DIR, 'static', 'OutputVideos')
                os.makedirs(out_dir, exist_ok=True)
                out_path = os.path.join(out_dir, out_name)
                try:
                    shutil.move(temp_path, out_path)
                    if os.path.exists(out_path):
                        link = out_name
                except Exception as exc:
                    print(f"Error moving evidence video: {exc}")
            wall_start = time.time() - max(0.0, now - self.start) if self.start else time.time()
            storage.add_violation(
                self.session.exam_id,
                self.current,
                time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(wall_start)),
                f"{duration} seconds",
                self.mark_fn(duration),
                link,
            )
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        self.current = self.neutral
        self.start = 0.0
        self.flagged = False

    def flush(self):
        with self.session.evidence_lock:
            if self.current != self.neutral:
                self._finish(time.monotonic())


class Recorder:
    def __init__(self, session):
        self.session = session
        self.p = None
        self.stream = None
        self.quiet = collections.deque(maxlen=CUSHION_FRAMES)
        self.timeout = 0.0
        self.initialized = False

    @staticmethod
    def rms(frame):
        if not frame:
            return 0.0
        count = len(frame) // SHORT_WIDTH
        if count == 0:
            return 0.0
        try:
            shorts = struct.unpack("%dh" % count, frame[:count * SHORT_WIDTH])
        except Exception:
            return 0.0
        sum_squares = sum((s * SHORT_NORMALIZE) ** 2 for s in shorts)
        return math.sqrt(sum_squares / count) * 1000

    def init_audio(self):
        if self.initialized and self.stream is not None:
            return True
        if pyaudio is None:
            return False
        try:
            self.p = pyaudio.PyAudio()
            if self.p.get_device_count() == 0:
                self._terminate_audio()
                return False
            self.stream = self.p.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=RATE,
                input=True,
                output=False,
                frames_per_buffer=CHUNK,
            )
            self.initialized = True
            return True
        except Exception as exc:
            print(f"Warning: Audio device could not be opened: {exc}")
            self._terminate_audio()
            return False

    def _terminate_audio(self):
        if self.p is not None:
            try:
                self.p.terminate()
            except Exception:
                pass
            self.p = None
        self.initialized = False

    def record(self):
        if not self.init_audio():
            print("Microphone not available, skipping audio proctoring.")
            return
        self.quiet.clear()
        self.timeout = 0.0
        sound = []
        begin_time = None
        try:
            while not self.session.stop_event.is_set():
                try:
                    data = self.stream.read(CHUNK, exception_on_overflow=False)
                except Exception:
                    time.sleep(0.05)
                    continue
                if self.inSound(data):
                    sound.append(data)
                    if begin_time is None:
                        begin_time = datetime.datetime.now()
                else:
                    if sound and begin_time is not None:
                        self._finish_sound(sound, begin_time)
                        sound = []
                        begin_time = None
                    else:
                        self.quiet.append(data)
                time.sleep(0.01)
        except Exception as exc:
            print("Error in audio recording loop:", exc)
        finally:
            if sound and begin_time is not None:
                try:
                    self._finish_sound(sound, begin_time)
                except Exception as exc:
                    print("Error flushing active audio buffer:", exc)
            self.close()

    def _finish_sound(self, sound, begin_time):
        elapsed = (datetime.datetime.now() - begin_time).total_seconds()
        if elapsed < MIN_SOUND_SECONDS:
            return  # ignore short blips/clicks
        duration = max(1, math.floor(elapsed))
        self.write(sound, begin_time, duration)
        self.quiet.clear()

    def inSound(self, data):
        rms_val = self.rms(data)
        curr = time.time()
        if rms_val > TRIGGER_RMS:
            self.timeout = curr + TIMEOUT_SECS
            return True
        if curr < self.timeout:
            return True
        self.timeout = 0.0
        return False

    def write(self, sound, begin_time, duration):
        try:
            recording = b''.join(list(self.quiet) + sound)
            out_dir = os.path.join(BASE_DIR, 'static', 'OutputAudios')
            os.makedirs(out_dir, exist_ok=True)
            filename = f"{self.session.exam_id}_voice_{uuid.uuid4().hex}.wav"
            pathname = os.path.join(out_dir, filename)
            with wave.open(pathname, 'wb') as wf:
                wf.setnchannels(CHANNELS)
                sample_width = self.p.get_sample_size(FORMAT) if self.p else SHORT_WIDTH
                wf.setsampwidth(sample_width)
                wf.setframerate(RATE)
                wf.writeframes(recording)
            if os.path.exists(pathname) and os.path.getsize(pathname) > 0:
                storage.add_violation(
                    self.session.exam_id,
                    "Common Noise is detected.",
                    begin_time.strftime('%Y-%m-%d %H:%M:%S'),
                    f"{duration} seconds",
                    duration,
                    filename,
                )
                print(f"[+] Saved audio violation: {pathname}")
        except Exception as exc:
            print("Error saving audio file:", exc)

    def close(self):
        try:
            if self.stream is not None:
                self.stream.stop_stream()
                self.stream.close()
                self.stream = None
        except Exception:
            pass
        self._terminate_audio()


def process_head_frame(image, face_mesh):
    """Return (head_label, annotated_frame). Always returns a neutral label when no face."""
    if face_mesh is None or image is None:
        return "Forward", image
    try:
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        annotated = image.copy()
        rgb.flags.writeable = False
        results = face_mesh.process(rgb)
        rgb.flags.writeable = True
        if not results.multi_face_landmarks:
            return "Forward", annotated
        img_h, img_w = annotated.shape[:2]
        for face_landmarks in results.multi_face_landmarks:
            face_2d = []
            for idx in POSE_LANDMARKS:
                lm = face_landmarks.landmark[idx]
                face_2d.append([int(lm.x * img_w), int(lm.y * img_h)])
            face_2d = np.array(face_2d, dtype=np.float64)
            focal_length = 1.0 * img_w
            cam_matrix = np.array(
                [[focal_length, 0, img_w / 2.0],
                 [0, focal_length, img_h / 2.0],
                 [0, 0, 1.0]], dtype=np.float64
            )
            dist_matrix = np.zeros((4, 1), dtype=np.float64)
            success, rot_vec, _ = cv2.solvePnP(
                CANONICAL_FACE_3D, face_2d, cam_matrix, dist_matrix
            )
            if not success:
                return "Forward", annotated
            rmat, _ = cv2.Rodrigues(rot_vec)
            angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)
            x_deg, y_deg = float(angles[0]), float(angles[1])
            label = 'Forward'
            if y_deg < -15:
                label = "Looking Left"
            elif y_deg > 15:
                label = "Looking Right"
            elif x_deg < -15:
                label = "Looking Down"
            elif x_deg > 15:
                label = "Looking Up"
            cv2.putText(annotated, label, (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            return label, annotated
        return "Forward", annotated
    except Exception as exc:
        print(f"Head pose detection error: {exc}")
        return "Forward", image


_screen_warning_printed = False
_yolo_warning_printed = False


def screen_detection(session):
    global _screen_warning_printed
    if gw is None or pyautogui is None:
        if not _screen_warning_printed:
            print("Screen monitoring unavailable (pygetwindow/pyautogui missing).")
            _screen_warning_printed = True
        return "Stay in the Test", None
    try:
        new_active_window = gw.getActiveWindow()
        frame = capture_screen()
    except Exception as exc:
        print(f"Screen capture/window error: {exc}")
        return "Stay in the Test", None
    text_screen = "Stay in the Test"
    if new_active_window is not None and getattr(new_active_window, 'title', None):
        title = str(new_active_window.title).lower()
        if _BROWSER_TITLE_RE.search(title) and _EXAM_TITLE_RE.search(title):
            text_screen = "Stay in the Test"
        else:
            text_screen = "Move away from the Test"
    else:
        text_screen = "Move away from the Test"
    return text_screen, frame


def capture_screen():
    screenshot = pyautogui.screenshot()
    frame = np.array(screenshot)
    frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
    if frame.shape[1] > 1280 or frame.shape[0] > 720:
        frame = cv2.resize(frame, (1280, 720))
    return frame


def electronic_devices_detection(frame):
    """Return (mtop_label, ed_label, annotated_frame)."""
    global _yolo_warning_printed
    model = get_yolo_model()
    annotated = frame.copy()
    if model is None:
        if not _yolo_warning_printed:
            print("YOLO model unavailable; multi-person/device detection disabled.")
            _yolo_warning_printed = True
        return "Only one person is detected", "No Electronic Device Detected", annotated
    person_count = 0
    ed_flag = False
    try:
        results = model.predict(source=[frame], conf=0.45, save=False, verbose=False)
        for result in results:
            boxes = result.boxes.cpu().numpy()
            for box in boxes:
                detected_obj = result.names[int(box.cls[0])]
                if detected_obj == 'person':
                    person_count += 1
                if detected_obj in ELECTRONIC_DEVICE_CLASSES:
                    ed_flag = True
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 0, 255), 2)
                    cv2.putText(
                        annotated, detected_obj, (x1, max(y1 - 10, 20)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2
                    )
    except Exception as exc:
        print("YOLO detection error:", exc)
    mtop_label = "More than one person is detected" if person_count > 1 else "Only one person is detected"
    ed_label = "Electronic Device Detected" if ed_flag else "No Electronic Device Detected"
    return mtop_label, ed_label, annotated


class ProctoringSession:
    def __init__(self, exam_id, student_id, student_name, profile_path):
        self.exam_id = int(exam_id)
        self.student_id = int(student_id)
        self.student_name = student_name
        self.profile_path = profile_path
        self.stop_event = threading.Event()
        self.evidence_lock = threading.RLock()
        self.temp_dir = os.path.join(BASE_DIR, '.tmp_evidence', f"exam_{self.exam_id}_{uuid.uuid4().hex}")
        os.makedirs(self.temp_dir, exist_ok=True)
        self.source = None
        try:
            self._init_session(profile_path)
        except Exception:
            if self.source is not None:
                try:
                    self.source.release()
                except Exception:
                    pass
            shutil.rmtree(self.temp_dir, ignore_errors=True)
            raise

    def _init_session(self, profile_path):
        self.source = VideoSource()
        self.face_encoding = encode_face_from_image(profile_path)
        self.face_mesh = None
        if mp is not None:
            try:
                self.face_mesh = mp.solutions.face_mesh.FaceMesh(
                    min_detection_confidence=0.5, min_tracking_confidence=0.5
                )
            except Exception as exc:
                print(f"FaceMesh init warning: {exc}")
        self.trackers = {
            'face': ViolationTracker(self, 'face', 'Verified Student appeared', 'FDViolation', 1.0,
                                     lambda d: math.floor(2 * d), (640, 480), 20),
            'head': ViolationTracker(self, 'head', 'Forward', 'HeadViolation', 3.0,
                                     lambda d: d, (640, 480), 20),
            'mtop': ViolationTracker(self, 'mtop', 'Only one person is detected', 'MTOPViolation', 3.0,
                                     lambda d: math.floor(1.5 * d), (640, 480), 20),
            'screen': ViolationTracker(self, 'screen', 'Stay in the Test', 'SDViolation', 3.0,
                                       lambda d: 2 * d, (1280, 720), 15),
            'ed': ViolationTracker(self, 'ed', 'No Electronic Device Detected', 'EDViolation', 2.0,
                                   lambda d: math.floor(1.5 * d), (640, 480), 20),
        }
        self.recorder = Recorder(self)
        self.shortcuts = []
        self._shortcut_lock = threading.Lock()
        self._last_shortcut_time = 0.0
        self._threads = []
        self._started = False
        self._stopped = False
        self.started_at = time.time()

    def _shortcut_callback(self, event):
        if self.stop_event.is_set() or keyboard is None:
            return
        try:
            if event.event_type != keyboard.KEY_DOWN:
                return
            now = time.time()
            with self._shortcut_lock:
                if now - self._last_shortcut_time < 0.6:
                    return
                shortcut = ''
                if keyboard.is_pressed('ctrl') and keyboard.is_pressed('c'):
                    shortcut = 'Ctrl+C'
                elif keyboard.is_pressed('ctrl') and keyboard.is_pressed('v'):
                    shortcut = 'Ctrl+V'
                elif keyboard.is_pressed('ctrl') and keyboard.is_pressed('a'):
                    shortcut = 'Ctrl+A'
                elif keyboard.is_pressed('ctrl') and keyboard.is_pressed('x'):
                    shortcut = 'Ctrl+X'
                elif keyboard.is_pressed('alt') and keyboard.is_pressed('tab'):
                    shortcut = 'Alt+Tab'
                elif keyboard.is_pressed('win') and keyboard.is_pressed('tab'):
                    shortcut = 'Win+Tab'
                elif keyboard.is_pressed('ctrl') and keyboard.is_pressed('t'):
                    shortcut = 'Ctrl+T'
                elif keyboard.is_pressed('ctrl') and keyboard.is_pressed('w'):
                    shortcut = 'Ctrl+W'
                elif keyboard.is_pressed('ctrl') and keyboard.is_pressed('z'):
                    shortcut = 'Ctrl+Z'
                elif keyboard.is_pressed('f12'):
                    shortcut = 'F12'
                elif keyboard.is_pressed('print_screen'):
                    shortcut = 'Prt Scn'
                if shortcut:
                    self._last_shortcut_time = now
                    self.shortcuts.append(shortcut)
                    print("Prohibited shortcut detected:", shortcut)
        except Exception as exc:
            print(f"Shortcut handler error: {exc}")

    def start(self):
        if self._started:
            return
        self._started = True
        self._threads = [
            threading.Thread(target=self._worker_face, daemon=True),
            threading.Thread(target=self._worker_head, daemon=True),
            threading.Thread(target=self._worker_screen_yolo, daemon=True),
            threading.Thread(target=self.recorder.record, daemon=True),
        ]
        for t in self._threads:
            t.start()
        if keyboard is not None:
            try:
                keyboard.hook(self._shortcut_callback)
            except Exception as exc:
                print("Keyboard hook error:", exc)

    def _face_label(self, frame):
        # Identity check when face_recognition + enrollment encoding are available.
        if face_recognition is not None and self.face_encoding is not None:
            try:
                small = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
                rgb = np.ascontiguousarray(small[:, :, ::-1])
                locations = face_recognition.face_locations(rgb)
                if not locations:
                    return "Verified Student disappeared"
                encodings = face_recognition.face_encodings(rgb, locations)
                for enc in encodings:
                    dist = face_recognition.face_distance([self.face_encoding], enc)[0]
                    if float(dist) <= 0.58:
                        return "Verified Student appeared"
                return "Verified Student disappeared"
            except Exception as exc:
                print(f"Face recognition error: {exc}")
                return "Verified Student appeared"
        # Fallback: presence-only detection if any detector is available.
        presence = detect_face_in_frame(frame)
        if presence is None:
            return None
        return "Verified Student appeared" if presence else "Verified Student disappeared"

    def _worker_face(self):
        last_seq = 0
        while not self.stop_event.is_set():
            frame, last_seq = self.source.get_frame(last_seq, timeout=0.2)
            if frame is None:
                continue
            label = self._face_label(frame)
            if label is None:
                continue
            try:
                self.trackers['face'].observe(label, frame)
            except Exception as exc:
                print(f"Face worker error: {exc}")

    def _worker_head(self):
        last_seq = 0
        while not self.stop_event.is_set():
            frame, last_seq = self.source.get_frame(last_seq, timeout=0.2)
            if frame is None:
                continue
            label, annotated = process_head_frame(frame, self.face_mesh)
            try:
                self.trackers['head'].observe(label, annotated if label != 'Forward' else None)
            except Exception as exc:
                print(f"Head worker error: {exc}")

    def _worker_screen_yolo(self):
        last_seq = 0
        screen_timer = 0.0
        yolo_timer = 0.0
        while not self.stop_event.is_set():
            frame, last_seq = self.source.get_frame(last_seq, timeout=0.2)
            if frame is None:
                continue
            now = time.time()
            try:
                if now - yolo_timer > 0.5:
                    mtop_label, ed_label, annotated = electronic_devices_detection(frame)
                    self.trackers['mtop'].observe(mtop_label, annotated)
                    self.trackers['ed'].observe(ed_label, annotated)
                    yolo_timer = now
            except Exception as exc:
                print(f"YOLO worker error: {exc}")
                yolo_timer = now
            try:
                if now - screen_timer > 1.5:
                    screen_label, screen_frame = screen_detection(self)
                    self.trackers['screen'].observe(screen_label, screen_frame)
                    screen_timer = now
            except Exception as exc:
                print(f"Screen worker error: {exc}")
                screen_timer = now

    def stop(self):
        if self._stopped:
            return
        self._stopped = True
        self.stop_event.set()
        if keyboard is not None:
            try:
                keyboard.unhook_all()
            except Exception:
                pass
        for t in self._threads:
            if t.is_alive():
                t.join(timeout=4.0)
        try:
            self.recorder.close()
        except Exception:
            pass
        for tracker in self.trackers.values():
            try:
                tracker.flush()
            except Exception as exc:
                print(f"Flush error ({tracker.key}): {exc}")
        try:
            with self._shortcut_lock:
                shortcuts = list(self.shortcuts)
                self.shortcuts.clear()
            if shortcuts:
                unique = list(dict.fromkeys(shortcuts))
                storage.add_violation(
                    self.exam_id,
                    f"Prohibited Shortcuts ({','.join(unique)}) detected.",
                    f"{len(shortcuts)} Counts",
                    '',
                    min(15.0, 1.5 * len(shortcuts)),
                    '',
                )
        except Exception as exc:
            print(f"Shortcut violation save error: {exc}")
        try:
            self.source.release()
        except Exception:
            pass
        try:
            if self.face_mesh is not None and hasattr(self.face_mesh, 'close'):
                self.face_mesh.close()
        except Exception:
            pass
        try:
            if os.path.isdir(self.temp_dir):
                shutil.rmtree(self.temp_dir, ignore_errors=True)
        except Exception:
            pass


_manager_lock = threading.RLock()
_active_session = None


def start_session(exam_id, student_id, student_name, profile_path):
    global _active_session
    with _manager_lock:
        if _active_session is not None:
            if _active_session.exam_id == int(exam_id) and not _active_session._stopped:
                return _active_session
            if not _active_session._stopped:
                raise RuntimeError('Another exam session is currently active on this camera.')
            _active_session = None
        session = ProctoringSession(exam_id, student_id, student_name, profile_path)
        session.start()
        _active_session = session
        return session


def stop_session(exam_id=None):
    global _active_session
    with _manager_lock:
        session = _active_session
        if session is None:
            return
        if exam_id is not None and session.exam_id != int(exam_id):
            return
        _active_session = None
        session.stop()


def stop_session_for_student(student_id):
    global _active_session
    if student_id is None:
        return
    with _manager_lock:
        session = _active_session
        if session is None:
            return
        try:
            if int(session.student_id) != int(student_id):
                return
        except (TypeError, ValueError):
            return
        _active_session = None
        session.stop()


def get_active_session():
    return _active_session
