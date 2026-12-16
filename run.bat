@echo off
cd /d "%~dp0"
chcp 65001 > nul
title AI-Based Anti-Spoofing Online Exam Proctoring System
echo =====================================================================
echo   [AI Proctoring] Online Exam Proctoring System
echo =====================================================================
echo.

rem Prefer the Python 3.10 launcher (project requires 3.10; dlib/mediapipe wheels target it).
set "PYLAUNCH="
py -3.10 --version >nul 2>&1
if %errorlevel% equ 0 set "PYLAUNCH=py -3.10"

if "%PYLAUNCH%"=="" (
    python --version >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Python 3.10 is not installed!
        echo Please install Python 3.10 (64-bit) from: https://www.python.org/downloads/
        pause
        exit /b 1
    )
    set "PYLAUNCH=python"
)

%PYLAUNCH% --version
for /f "tokens=2" %%v in ('%PYLAUNCH% --version 2^>^&1') do set "PYVER=%%v"
echo %PYVER% | findstr /b /c:"3.10" >nul 2>&1
if %errorlevel% neq 0 (
    echo [WARNING] Detected Python %PYVER%. This project is tested with Python 3.10.
    echo          If dependency install fails, install 3.10 and delete the 'venv' folder.
)

if not exist "venv\Scripts\activate.bat" (
    echo [*] Step 1/3: Creating virtual environment 'venv'...
    %PYLAUNCH% -m venv venv
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to create virtual environment!
        pause
        exit /b 1
    )
) else (
    echo [OK] Existing virtual environment found.
)

call venv\Scripts\activate.bat
if %errorlevel% neq 0 (
    echo [ERROR] Failed to activate virtual environment!
    pause
    exit /b 1
)

python -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage" >nul 2>&1

if %errorlevel% neq 0 (
    echo.
    echo [*] Step 2/3: Installing required dependencies from requirements.txt...
    python -m pip install --upgrade pip >nul 2>&1
    pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo [ERROR] Dependency installation failed. Fix the error above and retry.
        pause
        exit /b 1
    )
    rem face-recognition needs dlib, which has no Windows wheels; dlib-bin provides it.
    pip install --no-deps face-recognition==1.3.0
    if %errorlevel% neq 0 (
        echo [ERROR] face-recognition installation failed.
        pause
        exit /b 1
    )
    python -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage" >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Core dependency verification failed.
        pause
        exit /b 1
    )
    echo 1 > venv\.installed
    echo [OK] Dependencies installed successfully.
) else (
    echo [OK] Dependencies already installed.
)

echo [*] Step 3/3: Launching AI Proctoring Server...
echo ---------------------------------------------------------------------
echo   Server running at: http://localhost:5000
echo   Default Student:   student@test.com   /  123456
echo   Demo Student 2:    student2@test.com  /  123456
echo   Default Admin:     admin@test.com     /  admin123
echo   Set a strong SECRET_KEY in .env before production use.
echo ---------------------------------------------------------------------
echo.

netstat -ano | findstr /R /C:":5000 " >nul 2>&1
if %errorlevel% equ 0 (
    echo [WARNING] Port 5000 is occupied by a lingering process.
    echo [*] Freeing port 5000 to prevent crash...
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":5000 "') do (
        taskkill /F /PID %%a >nul 2>&1
    )
    timeout /t 1 /nobreak >nul
)

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:5000"
python app.py
pause
