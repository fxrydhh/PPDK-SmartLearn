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
    call :free_port
    if errorlevel 1 (
        pause
        exit /b 1
    )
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

:free_port
rem shortcut: global python app.py without repo path matches by filename, tighten if another global Flask app uses port 5000
set "SL_ROOT=%~dp0"
set "PS=$r=$env:SL_ROOT.TrimEnd('\');"
set "PS=%PS% $p=Get-NetTCPConnection -LocalPort 5000 -State Listen -EA 0 | Select -Exp OwningProcess -Unique;"
set "PS=%PS% foreach($id in $p){"
set "PS=%PS%   $w=Get-CimInstance Win32_Process -Filter ('ProcessId='+$id);"
set "PS=%PS%   if(!$w){continue};"
set "PS=%PS%   $isPy=$w.Name -match '^(pythonw?|flask)\.exe$';"
set "PS=%PS%   $inRepo=($w.ExecutablePath -like ($r+'*')) -or ($w.CommandLine -like ('*'+$r+'*'));"
set "PS=%PS%   $isApp=$inRepo -or (($w.CommandLine -match '(?i)(app\.py|flask)') -and ($w.ExecutablePath -notmatch 'venv'));"
set "PS=%PS%   if($isPy -and $isApp){"
set "PS=%PS%     Write-Host ('Restarting existing SmartLearn server (PID '+$id+')...');"
set "PS=%PS%     $par=Get-CimInstance Win32_Process -Filter ('ProcessId='+$w.ParentProcessId);"
set "PS=%PS%     if($par -and $par.Name -match '^(pythonw?|flask)\.exe$'){Stop-Process -Id $par.ProcessId -Force -EA 0};"
set "PS=%PS%     Stop-Process -Id $id -Force -EA 0"
set "PS=%PS%   } else {"
set "PS=%PS%     Write-Host ('Port 5000 is in use by '+$w.Name+' (PID '+$id+'). Close it first.');"
set "PS=%PS%     exit 2"
set "PS=%PS%   }"
set "PS=%PS% };"
set "PS=%PS% for($i=0;$i -lt 10;$i++){"
set "PS=%PS%   if(!(Get-NetTCPConnection -LocalPort 5000 -State Listen -EA 0)){exit 0};"
set "PS=%PS%   Start-Sleep -Milliseconds 300"
set "PS=%PS% };"
set "PS=%PS% Write-Host 'Could not stop the process on port 5000. Close it manually.'; exit 2"
powershell -NoProfile -Command "%PS%"
exit /b %errorlevel%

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
