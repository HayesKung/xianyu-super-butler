@echo off
cd /d "%~dp0"
echo ============================================
echo   Xianyu Super Butler - Background Launcher
echo ============================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check_running.ps1" >nul 2>&1
if errorlevel 1 (
    echo [OK] Butler is already running in background.
    echo      You can close this window safely.
    echo      Web: http://127.0.0.1:8082
    echo.
    pause
    exit /b 0
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_bg.ps1"
echo [OK] Butler launched in background.
echo      You can close this window; the service keeps running.
echo      Web: http://127.0.0.1:8082
echo      Log: logs\xianyu_YYYY-MM-DD.log
echo.
pause
