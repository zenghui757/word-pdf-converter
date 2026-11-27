@echo off
chcp 65001 >nul
rem Word PDF Converter launcher (double-click to start)
setlocal
cd /d "%~dp0"

if not exist "%~dp0app.py" (
    echo [ERROR] app.py not found in this folder.
    pause
    exit /b 1
)

rem Prefer python; fall back to the official Windows py launcher
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo [ERROR] Python not found. Please install Python 3.10+ from
    echo         https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" in the setup wizard.
    pause
    exit /b 1
)

%PY% "%~dp0app.py"
if errorlevel 1 pause
exit /b 0
