@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
chcp 65001 > nul
title Setup and Launch - AI Exam Proctoring - beginner friendly

set "LOG=%~dp0setup_log.txt"
> "%LOG%" echo [%date% %time%] setup_friend.bat started
>> "%LOG%" echo Working directory: %~dp0

echo ======================================================================
echo   AI Exam Proctoring - Setup and Launch
echo   Safe to run this file any time
echo ======================================================================
echo.

rem ==================================================================
rem [1/5] Check Python 3.10
rem ==================================================================
echo [1/5] Checking Python 3.10...
set "PYEXE="

py -3.10 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    for /f "delims=" %%p in ('py -3.10 -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%p"
)

if not defined PYEXE (
    if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
)
if not defined PYEXE (
    if exist "C:\Python310\python.exe" set "PYEXE=C:\Python310\python.exe"
)
if not defined PYEXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        for /f "delims=" %%p in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%p"
    )
)

if not defined PYEXE goto FAIL_PYTHON_MISSING

"%PYEXE%" -c "import sys; raise SystemExit(0 if sys.version_info[:2]==(3,10) else 1)" >nul 2>&1
if errorlevel 1 (
    set "BADVER="
    for /f "delims=" %%v in ('"%PYEXE%" --version 2^>^&1') do set "BADVER=%%v"
    goto FAIL_PYTHON_WRONG
)

for /f "delims=" %%v in ('"%PYEXE%" --version 2^>^&1') do set "PYVER=%%v"
echo       [OK] !PYVER!
>> "%LOG%" echo Python OK: !PYEXE! !PYVER!

rem ==================================================================
rem [2/5] Check project files
rem ==================================================================
echo [2/5] Checking project files...
set "MISSING="
for %%f in (app.py requirements.txt seed_demo.py storage.py) do (
    if not exist "%%f" set "MISSING=!MISSING! %%f"
)
if not exist "static\OutputVideos" set "MISSING=!MISSING! static\OutputVideos"
if not exist "static\Profiles" set "MISSING=!MISSING! static\Profiles"
if defined MISSING goto FAIL_WRONG_FOLDER
echo       [OK] Project files found

rem ==================================================================
rem [2b/5] Path sanity warning - non-blocking
rem ==================================================================
echo %~dp0 | findstr /r /c:"[^\x00-\x7F]" >nul 2>&1
if not errorlevel 1 (
    echo       [WARNING] Folder path contains special characters.
    echo                 If install fails later, move this folder to C:\proctor
    >> "%LOG%" echo WARN: non-ASCII path: %~dp0
)

rem ==================================================================
rem [3/5] Disk space + internet
rem ==================================================================
echo [3/5] Checking disk space and internet...

for %%d in ("%~dp0.") do set "DRIVE=%%~dd"
set "FREE_MB="
for /f "tokens=3" %%s in ('wmic logicaldisk where "DeviceID='!DRIVE!'" get FreeSpace /value 2^>nul ^| find "="') do set "FREE_MB=%%s"
if defined FREE_MB (
    set /a "FREE_GB=!FREE_MB!/1048576" 2>nul
    if !FREE_GB! LSS 2 goto FAIL_DISK_FULL
    echo       [OK] Disk space: !FREE_GB! GB free
) else (
    echo       [OK] Disk space check skipped
)

powershell -NoProfile -Command "try { $null = Invoke-WebRequest -Uri 'https://pypi.org' -UseBasicParsing -TimeoutSec 5; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 goto FAIL_NO_INTERNET
echo       [OK] Internet connected

rem ==================================================================
rem [4/5] Create venv + install packages only if needed
rem ==================================================================
echo [4/5] Preparing Python environment...
if exist "venv\Scripts\python.exe" (
    echo       [OK] Existing environment found
) else (
    echo       Creating virtual environment - first time only
    "%PYEXE%" -m venv venv >> "%LOG%" 2>&1
    if errorlevel 1 (
        >> "%LOG%" echo ERROR: python -m venv failed
        goto FAIL_GENERIC
    )
)

set "VPY=%~dp0venv\Scripts\python.exe"
if not exist "!VPY!" (
    >> "%LOG%" echo ERROR: venv python missing after create
    goto FAIL_GENERIC
)

echo       Checking if packages are installed...
"!VPY!" -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage" >nul 2>&1
if not errorlevel 1 (
    echo       [OK] Packages already installed
    goto PACKAGES_DONE
)

echo       Packages not installed yet - downloading now.
echo       This can take 10 to 20 minutes the first time.
echo       Do NOT close this window.
echo       ---------------------------------------------------------------------
>> "%LOG%" echo Installing requirements...
"!VPY!" -m pip install --upgrade pip >> "%LOG%" 2>&1
"!VPY!" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
    >> "%LOG%" echo ERROR: pip install -r requirements.txt failed
    goto FAIL_INSTALL
)
"!VPY!" -m pip install --no-deps face-recognition==1.3.0 >> "%LOG%" 2>&1
if errorlevel 1 (
    >> "%LOG%" echo ERROR: face-recognition install failed
    goto FAIL_INSTALL
)
"!VPY!" -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage" >> "%LOG%" 2>&1
if errorlevel 1 (
    >> "%LOG%" echo ERROR: post-install import verification failed
    goto FAIL_INSTALL
)
echo       [OK] Packages installed
>> "%LOG%" echo Install OK

:PACKAGES_DONE
rem ==================================================================
rem [5/5] Seed demo data + launch
rem ==================================================================
echo [5/5] Loading demo data...
"!VPY!" seed_demo.py >> "%LOG%" 2>&1
if errorlevel 1 (
    echo       [WARNING] Demo data seed failed - Results page may be empty.
    echo                 Server will still start.
    >> "%LOG%" echo WARN: seed_demo.py failed
) else (
    echo       [OK] Demo data ready - Fail videos and Pass certificate loaded
)

echo.
echo ======================================================================
echo   Starting the server...
echo   Browser will open at: http://localhost:5000
echo.
echo   Logins:
echo     Admin:   admin@test.com    / admin123
echo     Student: student@test.com  / 123456
echo     Demo:    student2@test.com / 123456
echo.
echo   To STOP: close this black window.
echo   To START again: double-click setup_friend.bat
echo ======================================================================
echo.

netstat -ano | findstr /R /C:":5000 " >nul 2>&1
if not errorlevel 1 (
    echo       Freeing port 5000 if something is already using it...
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":5000 "') do (
        taskkill /F /PID %%a >nul 2>&1
    )
    timeout /t 1 /nobreak >nul
)

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:5000"
>> "%LOG%" echo Launching app.py
"!VPY!" app.py
echo.
echo Server stopped.
pause
exit /b 0

rem ==================================================================
rem Error handlers - plain English, always pause, always stop
rem ==================================================================

:FAIL_PYTHON_MISSING
echo.
echo [ERROR] Python 3.10 is not installed on this computer.
echo.
echo   Do this now:
echo     1. A browser page is opening for you
echo     2. Scroll to Files and download
echo        Windows installer 64-bit
echo     3. Run the installer
echo     4. IMPORTANT: tick the box next to
echo        Add python.exe to PATH
echo     5. Click Install Now, then Close
echo     6. Run setup_friend.bat again
echo.
>> "%LOG%" echo ERROR: Python 3.10 not found
start "" "https://www.python.org/downloads/release/python-31011/"
goto ASK_HELP

:FAIL_PYTHON_WRONG
echo.
echo [ERROR] Wrong Python version found: !BADVER!
echo         This project needs Python 3.10 exactly.
echo.
echo   Do this now:
echo     1. A browser page is opening for you
echo     2. Download Windows installer 64-bit for 3.10
echo     3. Run it, tick Add python.exe to PATH
echo     4. When finished, DELETE the venv folder in this project
echo     5. Run setup_friend.bat again
echo.
>> "%LOG%" echo ERROR: wrong Python version: !BADVER! via !PYEXE!
start "" "https://www.python.org/downloads/release/python-31011/"
goto ASK_HELP

:FAIL_WRONG_FOLDER
echo.
echo [ERROR] This does not look like the project folder.
echo         Missing:!MISSING!
echo.
echo   Do this now:
echo     1. Extract the ZIP fully - right-click ZIP, then Extract All
echo     2. Open the extracted folder
echo     3. Double-click setup_friend.bat from inside that folder
echo.
>> "%LOG%" echo ERROR: wrong folder, missing:!MISSING!
goto ASK_HELP

:FAIL_DISK_FULL
echo.
echo [ERROR] Not enough free disk space on !DRIVE!.
echo         Only !FREE_GB! GB free - at least 2 GB is needed.
echo         Free up space, then run this file again.
echo.
>> "%LOG%" echo ERROR: low disk space !FREE_GB!GB on !DRIVE!
goto ASK_HELP

:FAIL_NO_INTERNET
echo.
echo [ERROR] No internet connection or pypi.org is blocked.
echo         This setup must download packages the first time.
echo.
echo   Do this now:
echo     1. Connect to Wi-Fi
echo     2. Run setup_friend.bat again
echo.
>> "%LOG%" echo ERROR: no internet / pypi unreachable
goto ASK_HELP

:FAIL_INSTALL
echo.
echo   The detailed error was written to:
echo     setup_log.txt  - in this folder
echo.
echo   Most likely causes:
echo     A. Internet dropped during download - reconnect Wi-Fi, run this file again
echo     B. Missing Microsoft C++ component
echo        A browser page is opening for that - install it, run this file again
echo.
start "" "https://aka.ms/vs/17/release/vc_redist.x64.exe"
goto ASK_HELP

:FAIL_GENERIC
echo.
echo [ERROR] Something went wrong during setup.
echo         The technical details are in setup_log.txt
echo.
>> "%LOG%" echo ERROR: generic failure
goto ASK_HELP

:ASK_HELP
echo ---------------------------------------------------------------------
echo   TAKE A PHOTO OF THIS WINDOW AND SEND IT TO VIJIT.
echo   Do not try to fix it yourself.
echo ---------------------------------------------------------------------
echo.
echo   Advanced users: full details are in setup_log.txt
pause
exit /b 1
