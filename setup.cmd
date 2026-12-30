@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto install
py -3.14 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    py -3.14 -m venv .venv
    if errorlevel 1 goto failed
    goto install
)
python -c "import sys; assert (3,12) <= sys.version_info[:2] <= (3,14)" >nul 2>&1
if errorlevel 1 (
    echo Install 64-bit Python 3.14 with the Python launcher or add Python to PATH.
    goto failed
)
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from app import create_app"
if errorlevel 1 goto failed
echo ready > ".venv\.ready"
echo Setup complete. Use start.cmd to launch.
if /i not "%~1"=="auto" pause
exit /b 0
:failed
echo Setup failed. Check the message above and rerun setup.cmd.
pause
exit /b 1
