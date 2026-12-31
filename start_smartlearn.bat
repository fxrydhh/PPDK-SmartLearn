@echo off
setlocal
cd /d "%~dp0"

set "URL=http://127.0.0.1:5000"
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"

if "%~1"=="--wait-open" goto :wait_open

title PPDK SmartLearn

"%PYTHON%" --version >nul 2>&1
if errorlevel 1 (
    echo Could not find Python. Install Python or create .venv first.
    pause
    exit /b 1
)

"%PYTHON%" -c "import socket, sys; s = socket.socket(); s.settimeout(0.3); sys.exit(0 if s.connect_ex(('127.0.0.1', 5000)) == 0 else 1)" >nul 2>&1
if not errorlevel 1 (
    echo PPDK SmartLearn is already running. Opening %URL% ...
    start "" "%URL%"
    exit /b 0
)

echo Starting PPDK SmartLearn at %URL% ...
echo Keep this window open while using the app. Close it or press Ctrl+C to stop.
start "" /b cmd /c ""%~f0" --wait-open"

"%PYTHON%" app.py
if errorlevel 1 (
    echo.
    echo PPDK SmartLearn stopped with an error.
    pause
    exit /b 1
)
exit /b 0

:wait_open
for /l %%i in (1,1,30) do (
    "%PYTHON%" -c "import socket, sys; s = socket.socket(); s.settimeout(0.3); sys.exit(0 if s.connect_ex(('127.0.0.1', 5000)) == 0 else 1)" >nul 2>&1
    if not errorlevel 1 (
        start "" "%URL%"
        exit /b 0
    )
    ping -n 2 127.0.0.1 >nul
)
exit /b 0
