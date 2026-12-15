@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m livesub %*
) else (
    python -m livesub %*
)
if errorlevel 1 pause
endlocal
