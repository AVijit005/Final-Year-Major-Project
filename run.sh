#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "====================================================================="
echo "  [AI Proctoring] Online Exam Proctoring System"
echo "====================================================================="
echo ""

if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 could not be found. Please install Python 3.10+."
    exit 1
fi

if [ ! -d "venv" ]; then
    echo "[*] Step 1/3: Creating virtual environment 'venv'..."
    python3 -m venv venv
fi

source venv/bin/activate

if [ ! -f "venv/.installed" ] || ! python -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage" >/dev/null 2>&1; then
    echo "[*] Step 2/3: Installing dependencies from requirements.txt..."
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    # face-recognition needs dlib, which has no prebuilt wheels everywhere;
    # on Linux pip builds dlib from source (needs cmake/g++); dlib-bin is the Windows path.
    pip install --no-deps face-recognition==1.3.0 || pip install face-recognition==1.3.0
    python -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage"
    touch venv/.installed
    echo "[OK] Dependencies installed."
else
    echo "[OK] Dependencies already installed."
fi

echo ""
echo "[*] Step 3/3: Launching AI Proctoring Server..."
echo "---------------------------------------------------------------------"
echo "  Server running at: http://localhost:5000"
echo "  Default Student:   student@test.com  /  123456"
echo "  Demo Student 2:    student2@test.com /  123456"
echo "  Default Admin:     admin@test.com    /  admin123"
echo "---------------------------------------------------------------------"
echo ""

if which xdg-open > /dev/null 2>&1; then
    (sleep 2 && xdg-open http://localhost:5000) &
elif which open > /dev/null 2>&1; then
    (sleep 2 && open http://localhost:5000) &
fi

python app.py
