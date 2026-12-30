@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\.ready" (
    call setup.cmd auto
    if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" run.py
if errorlevel 1 (
    echo Check that port 5055 is free. For dependency errors run setup.cmd.
    pause
    exit /b 1
)
