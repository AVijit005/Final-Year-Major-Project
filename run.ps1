# AI-Based Anti-Spoofing Online Exam Proctoring System Launcher

Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
Set-Location -Path $PSScriptRoot

$Host.UI.RawUI.WindowTitle = "AI-Based Anti-Spoofing Online Exam Proctoring System"
Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host "  [AI Proctoring] Online Exam Proctoring System" -ForegroundColor Green
Write-Host "=====================================================================`n" -ForegroundColor Cyan

# Prefer the Python 3.10 launcher (project requires 3.10; dlib/mediapipe wheels target it).
$pyLauncher = $null
try {
    $ver310 = & py -3.10 --version 2>&1
    if ($LASTEXITCODE -eq 0 -and "$ver310" -match "3\.10") {
        $pyLauncher = "py"
        $pyArgs = @("-3.10")
        Write-Host "[OK] Detected: $ver310 (py -3.10)" -ForegroundColor Green
    }
} catch { }

if (-not $pyLauncher) {
    try {
        $pythonVersion = python --version 2>&1
        Write-Host "[OK] Detected: $pythonVersion" -ForegroundColor Green
        if ("$pythonVersion" -notmatch "3\.10") {
            Write-Host "[WARNING] Python 3.10 is recommended. If install fails, install 3.10 and delete the 'venv' folder." -ForegroundColor Yellow
        }
        $pyLauncher = "python"
        $pyArgs = @()
    } catch {
        Write-Host "[ERROR] Python is not installed or not in PATH!" -ForegroundColor Red
        Write-Host "Please install Python 3.10 from https://www.python.org/downloads/" -ForegroundColor Yellow
        Read-Host "Press Enter to exit..."
        exit 1
    }
}

if (-not (Test-Path "venv\Scripts\Activate.ps1")) {
    Write-Host "[*] Step 1/3: Creating virtual environment 'venv'..." -ForegroundColor Cyan
    & $pyLauncher @pyArgs -m venv venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to create virtual environment!" -ForegroundColor Red
        Read-Host "Press Enter to exit..."
        exit 1
    }
} else {
    Write-Host "[OK] Existing virtual environment found." -ForegroundColor Green
}

& ".\venv\Scripts\Activate.ps1"

python -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "`n[*] Step 2/3: Installing required dependencies from requirements.txt..." -ForegroundColor Cyan
    python -m pip install --upgrade pip | Out-Null
    pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Dependency installation failed. Fix the error above and retry." -ForegroundColor Red
        Read-Host "Press Enter to exit..."
        exit 1
    }
    # face-recognition needs dlib, which has no Windows wheels; dlib-bin provides it.
    pip install --no-deps face-recognition==1.3.0
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] face-recognition installation failed." -ForegroundColor Red
        Read-Host "Press Enter to exit..."
        exit 1
    }
    python -c "import flask, cv2, numpy, mediapipe, face_recognition, pyaudio, ultralytics, storage"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Core dependency verification failed." -ForegroundColor Red
        Read-Host "Press Enter to exit..."
        exit 1
    }
    Set-Content -Path "venv\.installed" -Value "1"
    Write-Host "[OK] Dependencies installed successfully." -ForegroundColor Green
} else {
    Write-Host "[OK] Dependencies already installed." -ForegroundColor Green
}

Write-Host "`n[*] Step 3/3: Launching AI Proctoring Server..." -ForegroundColor Cyan
Write-Host "---------------------------------------------------------------------" -ForegroundColor Yellow
Write-Host "  Server URL:      http://localhost:5000" -ForegroundColor White
Write-Host "  Default Student: student@test.com   /  123456" -ForegroundColor White
Write-Host "  Demo Student 2:  student2@test.com  /  123456" -ForegroundColor White
Write-Host "  Default Admin:   admin@test.com     /  admin123" -ForegroundColor White
Write-Host "---------------------------------------------------------------------`n" -ForegroundColor Yellow

$port5000 = Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue
if ($port5000) {
    Write-Host "[WARNING] Port 5000 is already in use by PID $($port5000.OwningProcess)." -ForegroundColor Yellow
    Stop-Process -Id $port5000.OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}

Start-Job -ScriptBlock { Start-Sleep -Seconds 2; Start-Process "http://localhost:5000" } | Out-Null
try {
    python app.py
} finally {
    Write-Host "`nServer terminated." -ForegroundColor Cyan
    Read-Host "Press Enter to exit..."
}
