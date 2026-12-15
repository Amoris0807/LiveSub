@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LiveSub] Creating virtual environment...
    py -3.10 -m venv .venv 2>nul || python -m venv .venv
    if errorlevel 1 (
        echo [LiveSub] Could not create .venv. Install Python 3.10-3.12 and retry.
        pause
        exit /b 1
    )
)

set "PY=.venv\Scripts\python.exe"
echo [LiveSub] Installing dependencies...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if errorlevel 1 (
    echo [LiveSub] Mirror failed, trying the default package index...
    "%PY%" -m pip install --disable-pip-version-check -r requirements.txt
)
if errorlevel 1 (
    echo [LiveSub] Dependency installation failed. Check the network and retry.
    pause
    exit /b 1
)

echo.
echo [LiveSub] Setup complete. Double-click LiveSub.bat to start.
pause
endlocal
