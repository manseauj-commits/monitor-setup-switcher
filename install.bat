@echo off
setlocal

echo Setup Switcher — installing dependencies
echo.

:: Try py launcher first (Windows Python Launcher), then python, then python3
where py >nul 2>&1 && set PY=py
if not defined PY where python >nul 2>&1 && set PY=python
if not defined PY where python3 >nul 2>&1 && set PY=python3
if not defined PY (
    echo ERROR: Python not found. Install from https://python.org and make sure
    echo        "Add Python to PATH" is checked during installation.
    pause
    exit /b 1
)

echo Using: %PY%
%PY% -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo.
    echo Install failed. See errors above.
    pause
    exit /b 1
)

echo.
echo Done! Launch with run.bat
pause
