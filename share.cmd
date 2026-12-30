@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    call setup.cmd auto
    if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" scripts\share.py
if errorlevel 1 (
    pause
    exit /b 1
)
pause
