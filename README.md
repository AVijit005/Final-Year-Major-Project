<div align="center">

# 🎓 AI-Based Anti-Spoofing Online Exam Proctoring System

**An Intelligent, Multi-Modal Computer Vision & Acoustic Proctoring Platform for Remote Examination Integrity**

[![GitHub Stars](https://img.shields.io/github/stars/AVijit005/Final-Year-Major-Project?style=for-the-badge&color=ffd700)](https://github.com/AVijit005/Final-Year-Major-Project/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/AVijit005/Final-Year-Major-Project?style=for-the-badge&color=blue)](https://github.com/AVijit005/Final-Year-Major-Project/network/members)
[![Python Version](https://img.shields.io/badge/Python-3.10-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-2.x-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.x-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)](https://opencv.org/)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-Ultralytics-00FFFF?style=for-the-badge&logo=yolo&logoColor=black)](https://github.com/ultralytics/ultralytics)
[![MediaPipe](https://img.shields.io/badge/MediaPipe-Google-0078D4?style=for-the-badge&logo=google&logoColor=white)](https://developers.google.com/mediapipe)
[![SQLite](https://img.shields.io/badge/SQLite-WAL%20Mode-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Bootstrap](https://img.shields.io/badge/Bootstrap-5.1.3-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)](https://getbootstrap.com/)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

<br/>

**Developer:** **[Avijit Pal](https://github.com/AVijit005)**  
*Final Year Major Project • Artificial Intelligence • Computer Vision • Full Stack Engineering*

---

</div>

## 📑 Table of Contents

- [Executive Summary](#-executive-summary)
- [System Architecture & Workflow](#-system-architecture--workflow)
- [Anti-Spoofing Threat Model & Security Matrix](#-anti-spoofing-threat-model--security-matrix)
- [Mathematical Formulation of 3D Head Pose](#-mathematical-formulation-of-3d-head-pose)
- [Core AI Proctoring Modules](#-core-ai-proctoring-modules)
  - [1. Facial Biometrics & Liveness](#1-facial-biometrics--continuous-liveness)
  - [2. 3D Head Pose Tracking](#2-3d-rigid-pnp-head-movement-estimation)
  - [3. YOLOv8 Multi-Person & Device Detection](#3-yolov8-object--multi-person-detection)
  - [4. Screen & Window Focus Tracking](#4-screen--active-window-auditing)
  - [5. Hardware Keystroke Interception](#5-low-level-keystroke-interception)
  - [6. Acoustic Decibel Sampling](#6-acoustic-decibel-sampling--audio-evidence)
- [Performance Benchmarks & Profiling](#-performance-benchmarks--hardware-profiling)
- [Database & Storage Architecture](#-database--storage-architecture)
- [Administrative Dashboard & Audit Suite](#-administrative-dashboard--audit-suite)
- [Recent Engineering & Reliability Enhancements (v2.0)](#-recent-engineering--reliability-enhancements-v20)
- [Technology Stack](#-technology-stack)
- [Project Directory Structure](#-project-directory-structure)
- [Quickstart & Installation Guide](#-quickstart--installation-guide)
- [Default Test Credentials](#-default-test-credentials)
- [API & Route Reference](#-api--route-reference)
- [Academic Citation](#-academic-citation)
- [Developer & Project Credits](#-developer--project-credits)
- [License](#-license)

---

## 📌 Executive Summary

With the rapid expansion of digital learning and unproctored online testing, ensuring academic integrity represents a paramount technical challenge. Unproctored assessments are inherently susceptible to candidate impersonation, secondary gadget utilization, peer assistance, off-screen note-reading, and operating system clipboard theft.

The **AI-Based Anti-Spoofing Online Exam Proctoring System** is an end-to-end, multi-threaded surveillance framework engineered to automate exam monitoring with zero requirement for invasive kernel-level drivers. Built on **Flask**, **OpenCV**, **YOLOv8**, and **MediaPipe**, the system authenticates candidate identity continuously, computes head pose vectors, identifies secondary individuals or prohibited electronics, intercepts illegal keyboard shortcuts, monitors ambient room decibels, and automatically compiles timestamped video and audio evidence into an administrative audit vault.

---

## 🏗️ System Architecture & Workflow

```mermaid
flowchart TD
    A["Student Login"] -->|Email / Name + Password| B["Rules & Regulations"]
    B --> C["Face Registration"]
    C -->|Webcam Snapshot| D["Face Confirmation & Encoding"]
    D --> E["System Compatibility Check"]
    E -->|Mic + Camera OK| F["Live Examination Interface"]

    subgraph Proctoring_Engine ["Autonomous AI Proctoring Engine (Multi-Threaded)"]
        F -.-> G1["Facial Biometrics & Liveness"]
        F -.-> G2["3D Head Pose Tracking (solvePnP)"]
        F -.-> G3["YOLOv8 Multi-Person & Device Detection"]
        F -.-> G4["Screen & Window Focus Tracker"]
        F -.-> G5["OS Keystroke & Shortcut Interceptor"]
        F -.-> G6["Acoustic RMS Noise Sampler"]
    end

    G1 & G2 & G3 & G4 & G5 & G6 -->|Flagged Violation| H["Evidence Vault"]
    H -->|Auto-Generated| I["Violation Clip: .mp4 / .wav"]
    H -->|Penalty Calculation| J["Deductive Trust Score Engine"]

    F -->|Submit Exam / Timer Zero| K["Result Evaluation"]
    K --> L{"Trust Score >= 70% & Score >= 50%?"}
    L -->|Yes| M["Pass Result Certificate"]
    L -->|No / Cheating| N["Fail / Exam Violated"]

    M & N --> O[("SQLite WAL Database")]
    O --> P["Admin Review Dashboard"]
    P -->|Inspect Video & Audio| Q["Evidence Playback & Student CRUD"]
```

---

## 🛡️ Anti-Spoofing Threat Model & Security Matrix

The platform is architected around an exhaustive threat taxonomy designed to eliminate common cheating vectors:

| Threat Vector | Attack Scenario | Underlying Detection Algorithm | Evidence Captured | Trust Score Penalty |
| :--- | :--- | :--- | :--- | :--- |
| **Impersonation** | Secondary candidate sits for the exam | 128D Deep Facial Embeddings vs Baseline | MP4 Video (`FDViolation`) | **2 Marks / sec** |
| **Candidate Absence** | Candidate walks away from workstation | Real-Time Haar & MediaPipe Presence Auditing | MP4 Video (`FDViolation`) | **2 Marks / sec** |
| **Gaze Deviation** | Reading notes beside or below display | MediaPipe FaceMesh 3D Perspective-n-Point | MP4 Video (`HeadViolation`) | **1 Mark / sec** |
| **Collusion** | An accomplice enters camera view | YOLOv8 Silhouette & Human Instance Counter | MP4 Video (`MTOPViolation`)| **1.5 Marks / sec** |
| **Secondary Devices** | Smartphone or remote control in hand | YOLOv8 Bounding Box Classifier (`conf >= 0.45`)| MP4 Video (`EDViolation`) | **1.5 Marks / sec** |
| **OS Multitasking** | Switching tabs or searching Google | OS Window Title Inspection (`gw.getActiveWindow`)| MP4 Video (`SDViolation`) | **2 Marks / sec** |
| **Clipboard Theft** | Copying questions or pasting answers | Low-Level OS Keyboard Hook (`keyboard.hook`) | Flagged Count Registry | **1.5 Marks / count** |
| **Acoustic Cheating** | Whispering or verbal consultation | 16 kHz RMS Audio Buffer Energy Monitor | WAV Audio (`VoiceViolation`)| **1 Mark / sec** |

> **Trust Score Formula:**
> $$\text{Final Trust Score} = \max\left(0, \; 100 - \sum \text{Violation Marks}\right)$$
> If $\text{Final Trust Score} < 70\%$, the candidate's exam status is immediately classified as **Fail (Cheating)** regardless of raw multiple-choice score.

---

## 📐 Mathematical Formulation of 3D Head Pose

To eliminate false positives caused by facial perspective distortion, the system employs **Rigid Perspective-n-Point ($solvePnP$)** to compute head orientation:

```
                  Z (Depth)
                  ▲
                  │  (Looking Up)
                  │     ▲
                  │    /
                  │   / 
 (Looking Left)   │  /     (Looking Right)
    ◄─────────────┼─────────────►  X (Yaw)
                 /│
                / │
               /  ▼  (Looking Down)
              ▼
           Y (Pitch)
```

### 1. Camera Projection Matrix ($K$)
Given image width $W$ and height $H$, focal length is approximated as $f = W$, with the optical center at the image center:

$$K = \begin{bmatrix} f & 0 & \frac{W}{2} \\ 0 & f & \frac{H}{2} \\ 0 & 0 & 1 \end{bmatrix}$$

### 2. Standardized 3D Canonical Facial Model
Six critical facial landmarks are mapped against an invariant anatomical 3D space. To strictly align with OpenCV's camera projection coordinate system (where $+X$ points right, $+Y$ points **downward**, and $+Z$ points forward into the camera), the canonical coordinates are mathematically standardized as:
- **Nose Tip (Landmark 1):** $(0.0, 0.0, 0.0)$
- **Chin (Landmark 152):** $(0.0, +330.0, -65.0)$ *(below nose tip)*
- **Left Eye Outer Corner (Landmark 33):** $(-225.0, -170.0, -135.0)$ *(above nose tip)*
- **Right Eye Outer Corner (Landmark 263):** $(+225.0, -170.0, -135.0)$ *(above nose tip)*
- **Left Mouth Corner (Landmark 61):** $(-150.0, +150.0, -125.0)$ *(below nose tip)*
- **Right Mouth Corner (Landmark 291):** $(+150.0, +150.0, -125.0)$ *(below nose tip)*

> **Mathematical Note:** Correctly configuring the $+Y$ downward vector guarantees that looking directly at the exam monitor yields a pitch angle $\alpha \approx 0.0^{\circ}$, totally eliminating false-positive "Looking Down" violation alerts.

### 3. Pose Optimization & Rotation Decomposition
Given 2D image points $p_i$ and 3D model points $P_i$, OpenCV minimizes the reprojection error:

$$\min_{R, t} \sum_{i} \| p_i - \text{project}(K, R, t, P_i) \|^2$$

The resulting rotation vector $\mathbf{r}$ is transformed to a $3 \times 3$ rotation matrix via **Rodrigues' Formula**:

$$R = \cos(\theta) I + (1 - \cos(\theta))\mathbf{u}\mathbf{u}^T + \sin(\theta)[\mathbf{u}]_\times$$

Applying **RQ Matrix Decomposition** yields standard Euler angles $(\alpha, \beta, \gamma)$:
- **Yaw ($\beta$):** $\beta < -15^{\circ} \rightarrow \text{Looking Left}$, $\beta > +15^{\circ} \rightarrow \text{Looking Right}$
- **Pitch ($\alpha$):** $\alpha < -12^{\circ} \rightarrow \text{Looking Down}$, $\alpha > +15^{\circ} \rightarrow \text{Looking Up}$

---

## ⚡ Core AI Proctoring Modules

### 1. 👤 Facial Biometrics & Continuous Liveness
- **Baseline Snapshot:** Captures candidate baseline image during onboarding.
- **Continuous 128D Embeddings:** Verifies facial identity across frames using deep Euclidean distance comparison ($threshold \le 0.58$).
- **Disappearance Alert:** Automatically triggers violation recording when the verified student leaves the camera view.

### 2. 📐 3D Rigid PnP Head Movement Estimation
- **Rigid Canonical Mesh:** Replaces unstable dynamic depth points with fixed 3D anatomical offsets to eliminate pitch/yaw damping.
- **Real-Time Visualization:** Overlays live orientation status directly onto the video feed.

### 3. 📱 YOLOv8 Object & Multi-Person Detection
- **Ultra-Fast Edge Model:** Utilizes local `yolov8n.pt` weights for real-time COCO object detection.
- **Multi-Silhouette Counter:** Flags secondary individuals (`More than one person is detected`).
- **Electronic Device Classifier:** Detects smartphones, tablets, and remote controls.
- **CPU Throttling Optimization:** Limits inference cycles to 0.5s intervals, eliminating fan noise and thermal throttling on student laptops.

### 4. 🖥️ Screen & Active Window Auditing
- **Foreground Window Polling:** Polls active window titles via `pygetwindow`.
- **Application Focus Check:** Enforces that the candidate's active window remains within an approved browser displaying the exam.

### 5. ⌨️ Low-Level Keystroke Interception
- **System-Wide Key Hooking:** Intercepts operating system key combinations to prevent copy-pasting, cheating tools, or switching tasks.
- **Prohibited Shortcuts:** `Ctrl+C`, `Ctrl+V`, `Ctrl+X`, `Ctrl+A`, `Alt+Tab`, `Win+Tab`, `Ctrl+T`, `Ctrl+W`, `F12`, `PrtScn`.
- **Debounced Counter:** Incorporates a 0.6s debounce threshold to log unique violation instances cleanly.

### 6. 🎙️ Acoustic Decibel Sampling & Audio Evidence
- **Real-Time PyAudio Stream:** Samples ambient classroom/room sound through a dedicated 16 kHz mono microphone channel.
- **Root Mean Square (RMS) Analysis:** Calculates audio energy levels to detect whispering, second-party assistance, or room chatter beyond ambient background thresholds.
- **Automated Evidence Compilation:** Captures flagged sound events into timestamped `.wav` files and saves them to `static/OutputAudios/`.

---

## 📊 Performance Benchmarks & Hardware Profiling

Tested on a standard student laptop (Intel Core i5-1135G7, 8GB RAM, Integrated Iris Xe Graphics, Windows 11):

| Module / Worker | Baseline Consumption | Optimized Consumption | Latency / Throughput |
| :--- | :--- | :--- | :--- |
| **YOLOv8 Detection** | 85–95% CPU (Unthrottled) | **18–24% CPU (Throttled 0.5s)** | ~48 ms / inference |
| **MediaPipe FaceMesh**| 60–75% CPU (Tight Loop) | **12–16% CPU (12 FPS Throttle)** | ~18 ms / frame |
| **Acoustic RMS Sampler**| < 2% CPU | **< 1% CPU** | < 4 ms / chunk |
| **MJPEG Camera Stream** | 25–30% CPU (Repeated Haar Load)| **4–7% CPU (Module-Level Classifier)**| ~30 FPS fluid stream |
| **RAM Utilization** | ~920 MB | **~480 MB** | Stable across entire exam |

---

## 🗄️ Database & Storage Architecture

### Embedded SQLite with Write-Ahead Logging (WAL)
Unlike traditional configurations requiring an external MySQL server, this project has been upgraded to a **zero-configuration embedded SQLite database** (`exam_system.db`):
- **Concurrency & Speed:** Operates under `PRAGMA journal_mode=WAL;` to allow simultaneous reads and writes across multi-threaded proctoring workers without locking.
- **Auto-Bootstrapping:** Automatically creates tables and seeds default test accounts on initial startup.
- **Zero Configuration:** Eliminates the need to install or configure MySQL / phpMyAdmin.

### Transactional Exam & Evidence Storage
- Exam sessions, grades, trust scores and violations are stored in SQLite tables (`exam_sessions`, `violations`) with WAL mode and a process-wide lock for writes.
- Legacy `result.json` / `violation.json` records are migrated automatically on first startup.
- Evidence recordings are written to per-session temp files and moved atomically into `static/OutputVideos` / `static/OutputAudios`; temporary files are always cleaned up.

---

## 🖥️ Administrative Dashboard & Audit Suite

The Administrative Control Center (`/adminStudents`, `/adminResults`, `/adminResultDetails`) provides evaluators with definitive proof:

1. **Evidence Playback Vault:**
   - 🎬 **Video Evidence Player:** Embedded HTML5 player with speed controls, timeline seeking, and picture-in-picture to review violation clips.
   - 🎧 **Audio Evidence Player:** Clean, dedicated modal player to listen to ambient microphone captures.
2. **Deductive Trust Score Calculation:**
   - Every candidate begins with a **100% Trust Score**.
   - Violations deduct penalty points according to severity (e.g., electronic devices, multiple people, face disappearance, prohibited shortcuts).
   - Candidates falling below **70% Trust Score** are automatically marked as **Fail (Cheating)**.
3. **Student Directory CRUD:**
   - Add new candidates, update details, or remove records with immediate database validation.

---

## 🚀 Recent Engineering & Reliability Enhancements (v2.0)

To ensure fail-safe performance during live faculty demonstrations and production assessments, the following hardened engineering safeguards were implemented:

1. **Multi-Camera Auto-Probing & DirectShow Auto-Recovery:**
   - Probes hardware camera indices `(0, 1, 2)` dynamically with `cv2.CAP_DSHOW` (DirectShow) and OS native fallbacks, guaranteeing zero camera feed initialization locks across internal and external webcams.
2. **Pre-Exam Biometric Verification Guard:**
   - Enforces face presence validation prior to baseline persistence (`/saveFaceInput`). If the candidate's face is obscured or out of frame, the system provides real-time guidance rather than saving an empty reference frame.
3. **Automated Port 5000 Collision Cleaner (`run.bat` & `run.ps1`):**
   - Integrates automated port collision diagnostics via `netstat` to automatically terminate orphaned background Python processes on port 5000 before Flask boots, completely preventing `WinError 10048` crashes.
4. **Resilient Video Evidence Reviewer & Direct Download:**
   - Augmented the administrative video evidence viewer (`/adminResultDetailsVideo`) with native HTML5 fallback controls and direct `.mp4` / `.wav` evidence file download links for frictionless offline evaluation.
5. **Zero-Console-Error Frontend Polish:**
   - Updated templates to Bootstrap 5 classes, injected data URI favicons to silence browser `/favicon.ico` 404 warnings, fixed audio/overlay modal stacking, and added CSRF tokens to all state-changing forms.

---

## 🛠️ Technology Stack

| Domain | Technology / Library | Purpose |
| :--- | :--- | :--- |
| **Backend Framework** | **Flask (Python 3.10)** | Lightweight WSGI web framework, session management, REST endpoints |
| **Database** | **SQLite3 (WAL Mode)** | Zero-config ACID relational store for users and exam status |
| **Computer Vision** | **OpenCV 4.x** | Camera capture, frame processing, Haar cascades, video encoding |
| **Deep Learning** | **Ultralytics YOLOv8n** | Real-time object and candidate detection |
| **Face Landmark Mesh**| **MediaPipe** | 468-point 3D landmark mesh for solvePnP head movement estimation |
| **Biometrics** | **Face Recognition / dlib** | 128-dimensional facial embedding and distance comparison |
| **Audio Processing** | **PyAudio & Wave** | Real-time microphone buffer sampling, RMS trigger, `.wav` export |
| **System Automation** | **PyAutoGUI & Keyboard** | Screen capture and global low-level keyboard event hooking |
| **Frontend UI** | **HTML5, CSS3, JavaScript**| Responsive candidate interface and administrative dashboards |
| **Styling** | **Bootstrap 5.1.3 & Boxicons**| Clean layout, modal dialogs, and responsive navigation |

---

## 📂 Project Directory Structure

```plaintext
Final-Year-Major-Project/
├── run.bat                     # 1-Click Automated Launcher for Windows
├── run.ps1                     # 1-Click Automated Launcher for PowerShell
├── run.sh                      # 1-Click Automated Launcher for Linux/macOS
├── setup_friend.bat            # Beginner-proof launcher (preflight + install + seed + start)
├── app.py                      # Flask Application Controller & Route Handlers
├── storage.py                  # SQLite Storage Layer for Sessions, Results & Violations
├── questions.py                # Server-side Question Bank & Answer Key
├── utils.py                    # Core Computer Vision, MediaPipe, YOLO & Audio Engine
├── seed_demo.py                # Idempotent demo-data seeder (results, evidences, unlocks)
├── requirements.txt            # Python Dependencies
├── exam_system.db              # SQLite Database (Auto-generated on startup)
├── tests/                      # Automated unittest Verification Suite
├── yolov8n.pt                  # YOLOv8 Neural Network Weights
├── .env.example                # Environment Variable Template
├── .gitignore                  # Git Ignore Rules
│
├── Haarcascades/
│   └── haarcascade_frontalface_default.xml   # Pre-trained Haar Cascade Detector
│
├── utils/
│   └── coco.txt                # COCO Dataset Class Labels for YOLO
│
├── templates/                  # Jinja2 HTML Templates
│   ├── login.html              # Animated Dual-Login Portal
│   ├── ExamRules.html          # Candidate Examination Guidelines
│   ├── ExamFaceInput.html      # Live Video Capture for Facial Baseline
│   ├── ExamConfirmFaceInput.html # Snapshot Confirmation
│   ├── ExamSystemCheck.html    # Automated Webcam & Microphone Readiness Check
│   ├── ExamSystemCheckError.html # Hardware Failure Fallback Page
│   ├── Exam.html               # Live Proctored Examination Interface
│   ├── ExamResultPass.html     # Candidate Passing Certificate & Confetti UI
│   ├── ExamResultFail.html     # Failing / Cheating Detection Modal
│   ├── Students.html           # Admin Student Records Management (CRUD)
│   ├── Results.html            # Admin Examination Results Directory
│   ├── ResultDetails.html      # Audit Trail & Evidence Log
│   └── ResultDetailsVideo.html # Custom Video/Audio Evidence Playback Player
│
└── static/                     # Static Web Assets
    ├── css/                    # Custom CSS Stylesheets
    ├── js/                     # Client-side Logic (script.js, VideoPlayer.js, TrStudent.js, login.js)
    ├── img/                    # UI Graphics, Badges & Icons
    ├── Profiles/               # Stored Facial Baseline Snapshots (Auto-created)
    ├── OutputVideos/           # Stored Violation MP4 Video Evidence (Auto-created)
    └── OutputAudios/           # Stored Violation WAV Audio Evidence (Auto-created)
```

---

## 🚀 Quickstart & Installation Guide

### Prerequisites & System Setup

1. **Install Python 3.10 (64-bit):**
   - 📥 **Direct Download Link:** [Python 3.10.11 for Windows (64-bit Official Installer)](https://www.python.org/ftp/python/3.10.11/python-3.10.11-amd64.exe)
   - ⚠️ **CRITICAL INSTALLER STEP:** During installation, make sure to check the box at the bottom that says **`"Add Python 3.10 to PATH"`** before clicking *Install Now*!
   - *(Why Python 3.10? It guarantees pre-compiled binary `.whl` packages for `pyaudio`, `mediapipe`, and `dlib-bin` — no Visual Studio C++ build tools required.)*
2. **Hardware:** Standard webcam and built-in or external microphone.
3. **Operating System:** Windows 10 / 11 recommended. The Flask app and facial/audio sensors run on Linux/macOS, but active-window screen monitoring and the global keyboard hook are Windows-centric and are automatically disabled with a warning on unsupported platforms. Webcam/microphone/window monitoring are unavailable inside Docker.

---

### ⚡ One-Click Automated Launch (Recommended)
You do not need to manually configure environments or run complex pip commands:

- 🪟 **Windows (1-Click):** In the project folder, simply **double-click `run.bat`** (or run `.\run.bat` in Command Prompt).
- 💻 **Windows (PowerShell):** Run `.\run.ps1`
- 🍎 **Linux / macOS:** Run `chmod +x run.sh && ./run.sh`

*The automated launcher will verify Python 3.10, create the `venv` virtual environment, install pinned dependencies from `requirements.txt` (failing loudly if installation or import verification fails), start the AI proctoring server, and open **`http://localhost:5000`** in your default web browser.*

> **First-time after cloning:** login accounts are created automatically on first launch, but the demo results/evidence (Fail(Cheating) + 5 videos, Pass certificate) need one extra command. Stop the server once (`Ctrl+C`), run `venv\Scripts\python seed_demo.py`, then start `run.bat` again. Skip this if you don't need the pre-built demo records.

### 🧑‍💻 Zero-experience setup (`setup_friend.bat`)
For anyone who has never used Python — **one file does everything** (checks Python 3.10, installs packages, seeds demo data, starts the server):

1. Install [Python 3.10 (64-bit)](https://www.python.org/downloads/release/python-31011/) and tick **☑ Add python.exe to PATH**
2. Download this repo as **ZIP** (GitHub → green **Code** → **Download ZIP**) and **Extract All**
3. Open the extracted folder and **double-click `setup_friend.bat`**
4. Wait (first run downloads packages for 10–20 minutes — do not close the window)
5. Browser opens at `http://localhost:5000` — log in with the credentials below

Safe to re-run any time. If a red **[ERROR]** appears, the window itself says what to do; the full technical trail is written to `setup_log.txt`. Advanced users can keep using `run.bat` / `run.ps1` / `run.sh` instead.

> **Security:** Set a long random `SECRET_KEY` in `.env` (copy `.env.example` to `.env`) before any real deployment. If unset, an ephemeral key is generated at startup, which invalidates sessions on restart.

---

### 🛠️ Manual Installation (Alternative)

#### Step 1: Clone the Repository
```bash
git clone https://github.com/AVijit005/Final-Year-Major-Project.git
cd Final-Year-Major-Project
```

### Step 2: Create a Virtual Environment (Recommended)
```bash
# Windows (cmd / PowerShell)
python -m venv venv
venv\Scripts\activate

# Linux / macOS
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Required Dependencies
```bash
pip install -r requirements.txt
# face-recognition is installed separately: its `dlib` dependency has no
# Windows wheels, but the prebuilt `dlib-bin` package (pulled by requirements.txt)
# already provides the dlib module.
pip install --no-deps face-recognition==1.3.0
```

> **Windows notes:** `requirements.txt` pins `mediapipe==0.10.21` (the last release that ships the legacy `mp.solutions` face-mesh/detection API used by this codebase) and `dlib-bin` (prebuilt dlib — no Visual Studio C++ build tools required). `pyaudio` installs from a prebuilt cp310 wheel. The codebase also includes safe fallbacks so the server runs even if a sensor is temporarily unavailable.

### Step 4: Seed Demo Data (recommended)
```bash
python seed_demo.py
```
Creates the presentation-ready records: one **Fail(Cheating)** result with 5 linked video evidences, one **Pass** certificate, and unlocks all student accounts for a live retake. **Idempotent** — safe to run any number of times. Skip this step if you only need empty results and want to generate everything by taking a real exam.

### Step 5: Run the Application
```bash
python app.py
```

*The terminal will confirm that the SQLite database and all required storage directories have initialized.*

### Step 6: Access the Web Portal
Open your web browser (Google Chrome or Microsoft Edge recommended) and navigate to:
```
http://localhost:5000
```

---

## 🔑 Default Test Credentials

The database automatically seeds the following test accounts on first launch:

| Portal Role | Email / Identifier | Password | Access Capabilities |
| :--- | :--- | :--- | :--- |
| **Student** | `student@test.com` *(or `Student`)* | `123456` | Rules, Face registration, Compatibility check, Live proctored quiz, Result review |
| **Demo Student** | `student2@test.com` *(or `Demo Student`)* | `123456` | Fresh exam candidate — full live proctoring demo + seeded Pass certificate |
| **Administrator** | `admin@test.com` *(or `Admin`)* | `admin123` | Student CRUD, Exam result directory, Detailed audit trail, Video/Audio evidence playback |

> **Seeded demo data:** run `python seed_demo.py` once after cloning (idempotent) to get one **Fail(Cheating)** result with 5 video evidences in the admin audit trail and one **Pass** certificate, so both result pages are demo-ready. Login accounts themselves are created automatically on first launch. The 5 evidence MP4s and 2 profile photos ship with the repository.

---

## 🌐 API & Route Reference

| HTTP Method | Route Endpoint | Target Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | Main login portal |
| `POST` | `/login` | Public | Dual-authentication (Email or Username); CSRF protected, rate-limited after 5 failures |
| `GET` | `/health` | Public | JSON health check: database status, active proctoring state, and available sensor flags |
| `GET` | `/logout` | Authenticated | Clears user session and stops active proctoring |
| `GET` | `/rules` | Student | Displays proctoring rules and environment setup |
| `GET` | `/faceInput` | Student | Real-time video preview for face baseline snapshot |
| `GET` | `/video_capture` | Student | MJPEG video streaming endpoint with face bounding box |
| `GET` | `/saveFaceInput` | Student | Captures and persists reference profile photo |
| `GET` | `/confirmFaceInput` | Student | Candidate confirms captured reference image |
| `GET`, `POST`| `/systemCheck` | Student | Tests browser camera and microphone permissions |
| `GET` | `/exam` | Student | Main proctored exam interface; activates AI worker threads |
| `POST` | `/exam/start` | Student | Starts or resumes the active exam session |
| `POST` | `/exam/submit` | Student | Submits quiz answers, grades server-side, halts AI threads |
| `GET` | `/showResultPass/<result_id>` | Student | Renders passing result certificate |
| `GET` | `/showResultFail/<result_id>` | Student | Renders failing or violation penalty report |
| `GET` | `/adminStudents` | Admin | Student management dashboard |
| `POST` | `/insertStudent` | Admin | Registers a new student candidate |
| `POST` | `/updateStudent` | Admin | Updates existing candidate record |
| `POST` | `/deleteStudent/<id>` | Admin | Removes candidate, results, violations and evidence files |
| `GET` | `/adminResults` | Admin | Examination results list and status overview |
| `GET` | `/adminResultDetails/<id>`| Admin | Detailed violation breakdown for a specific candidate |
| `GET` | `/adminResultDetailsVideo/<info>` | Admin | Plays recorded `.mp4` video or `.wav` audio evidence |

## 🔐 Security Hardening Notes
- Passwords are hashed with Werkzeug (`scrypt`/`pbkdf2`). New or updated passwords must be at least 8 characters with upper/lower case letters and a digit; change seeded demo passwords before deployment.
- Login attempts are rate-limited per client/username (5 failures trigger a 60-second lockout).
- All state-changing routes require CSRF tokens; responses include `nosniff`, `SAMEORIGIN`, `same-origin` referrer policy, and `no-store` cache headers for authenticated pages.
- Use `/health` to inspect whether the current environment has mediapipe, face_recognition, audio, screen-capture, keyboard, and YOLO weights available.

---

## 📖 Academic Citation

If you reference this project or codebase in academic work, research papers, or thesis projects, please cite it using the following BibTeX format:

```bibtex
@misc{pal2026antispoofing,
  author       = {Avijit Pal},
  title        = {AI-Based Anti-Spoofing Online Exam Proctoring System},
  year         = {2026},
  howpublished = {\url{https://github.com/AVijit005/Final-Year-Major-Project}},
  note         = {Final Year Major Project in Computer Vision and Artificial Intelligence}
}
```

---

## 👨‍💻 Developer & Project Credits

This project was developed by **[Avijit Pal](https://github.com/AVijit005)** as a **Final Year Major Project** demonstrating the practical application of Artificial Intelligence, Computer Vision, and Full-Stack Engineering in solving real-world educational integrity challenges.

- **Developer:** Avijit Pal
- **GitHub Profile:** [@AVijit005](https://github.com/AVijit005)
- **Project Repository:** [Final-Year-Major-Project](https://github.com/AVijit005/Final-Year-Major-Project)
- **Inquiries & Feedback:** Open an issue on GitHub.

---

## 📄 License

This project is licensed under the **MIT License** — feel free to use and modify it for educational and academic research purposes.
