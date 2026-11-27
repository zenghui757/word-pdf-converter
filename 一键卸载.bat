@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo [WARN] No Python found. Removing shortcuts and registry entry only.
    reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\WordPDFConverter" /f >nul 2>nul
    for %%f in ("%USERPROFILE%\Desktop\Word PDF*.lnk") do del /q "%%f" >nul 2>nul
    for %%d in ("%APPDATA%\Microsoft\Windows\Start Menu\Programs\Word PDF*") do rmdir /s /q "%%d" >nul 2>nul
    echo [OK] Shortcuts and registry entry removed.
    echo [NOTE] Please delete the program folder and Python packages manually:
    echo        %~dp0
    pause
    exit /b 0
)

%PY% "%~dp0installer.py" uninstall %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo [OK] Done. See the Chinese log above.
) else (
    echo [WARN] Some steps did not finish, check the log above.
)
pause
exit /b %RC%
