@echo off
echo ========================================
echo   OS Agent Start Script
echo ========================================
echo.

python --version >/dev/null 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found
    pause
    exit /b 1
)

echo [1/2] Starting Backend...
echo Backend URL: http://localhost:8000
echo API Docs: http://localhost:8000/docs
echo.
start "OS Agent Backend" cmd /k "cd /d E:\learning\LLM\os_agent\os_agent && python -m src.api.main"

echo [2/2] Starting Frontend...
timeout /t 3 >/dev/null
echo Frontend URL: http://localhost:5173
echo.
cd E:\learning\LLM\os_agent\os_agent\frontend
start "OS Agent Frontend" cmd /k "npm run dev"

echo.
echo ========================================
echo   Services Started!
echo ========================================
echo   Frontend: http://localhost:5173
echo   Backend:  http://localhost:8000
echo   API Docs: http://localhost:8000/docs
echo ========================================
echo.
pause
