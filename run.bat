@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1 && set PY=py
if not defined PY where python >nul 2>&1 && set PY=python
if not defined PY where python3 >nul 2>&1 && set PY=python3
if not defined PY (
    echo Python not found. Run install.bat first.
    pause
    exit /b 1
)

:: Launch detached so this window closes immediately.
where pythonw >nul 2>&1 && (
    start "" pythonw main.py
) || (
    start "" %PY% main.py
)
