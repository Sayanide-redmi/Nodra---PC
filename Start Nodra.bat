@echo off
cd /d "%~dp0"
where pythonw.exe >nul 2>&1
if errorlevel 1 (
    echo Pythonw was not found. Starting with the diagnostic console.
    python run.py
    pause
    exit /b
)
start "" pythonw.exe "%~dp0run.py"
