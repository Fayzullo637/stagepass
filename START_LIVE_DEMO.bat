@echo off
title STAGEPASS — TTPU Live Defense Server
cd /d "%~dp0"

echo ============================================================================
echo   STAGEPASS — Live Defense Launcher (TTPU [SE-26-II] Databases)
echo ============================================================================
echo.
echo   1. Local Fast Demo App:     http://localhost:8000
echo   2. Live Render Backup:      https://stagepass-tashkent.onrender.com/
echo   3. Interactive Slides:      docs\STAGEPASS_Presentation_Web.html
echo   4. Defense Script & Logins: STAGEPASS_DEMO_CHEATSHEET.txt
echo.
echo   Starting Uvicorn on http://0.0.0.0:8000 ...
echo   (Close this window or press Ctrl+C to stop the server after defense)
echo ============================================================================
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:8000 & start "" "%~dp0docs\STAGEPASS_Presentation_Web.html""
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
