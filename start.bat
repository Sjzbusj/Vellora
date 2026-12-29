@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Vellora - Cross-border Selection Workbench - local startup
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python was not found in PATH. Please install Python 3.11+ first.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/5] Creating virtual environment .venv ...
  python -m venv .venv || goto :fail
) else (
  echo [1/5] Virtual environment found.
)

echo [2/5] Installing dependencies ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail

echo [3/5] Building import template ...
".venv\Scripts\python.exe" scripts\build_assets.py || goto :fail

echo [4/5] Seeding demo data (skipped when database already has products) ...
".venv\Scripts\python.exe" scripts\seed_demo.py || goto :fail

echo [5/5] Starting Vellora (browser opens automatically) ...
echo       Press Ctrl+C to stop.  Optional:  start.bat --lan   (phones on the same Wi-Fi can connect)
".venv\Scripts\python.exe" run.py %*
goto :eof

:fail
echo.
echo [ERROR] Startup failed. Please read the messages above.
pause
exit /b 1
