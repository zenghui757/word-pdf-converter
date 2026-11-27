@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist "%~dp0installer.py" (
    echo [ERROR] installer.py not found in this folder.
    pause
    exit /b 1
)

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo [ERROR] No Python found.
    echo         Please install Python 3.10+ from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" in the setup wizard.
    pause
    exit /b 1
)

%PY% "%~dp0installer.py" install %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo [OK] Done. See the Chinese log above.
) else (
    echo [WARN] Some steps did not finish, check the log above.
)
pause
exit /b %RC%
