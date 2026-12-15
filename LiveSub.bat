@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m livesub
    exit /b 0
)

where pythonw >nul 2>nul
if errorlevel 1 (
    echo [LiveSub] Python was not found. Run setup.bat first.
    pause
    exit /b 1
)
start "" pythonw -m livesub
endlocal
