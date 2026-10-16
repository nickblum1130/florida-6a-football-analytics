@echo off
rem ==============================================================================
rem Florida Class 6A Football Analytics - 1-Click Windows Launcher
rem Double-click this file in Windows Explorer to launch the application.
rem ==============================================================================

cd /d "%~dp0"
title Florida Class 6A Football Analytics

echo ==================================================================
echo   Florida Class 6A Football Analytics ^& Scouting Platform
echo ==================================================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    where py >nul 2>nul
    if %errorlevel% neq 0 (
        echo [ERROR] Python was not found on your Windows computer.
        echo Please install Python from https://www.python.org/downloads/
        echo (Make sure to check "Add Python to PATH" during installation)
        echo.
        pause
        exit /b 1
    ) else (
        set PYTHON_CMD=py
    )
) else (
    set PYTHON_CMD=python
)

if not exist ".venv" (
    echo [INFO] Creating Python virtual environment (.venv)...
    %PYTHON_CMD% -m venv .venv
)

if exist ".venv\Scripts\python.exe" (
    set VENV_PYTHON=.venv\Scripts\python.exe
    set VENV_PIP=.venv\Scripts\pip.exe
) else (
    set VENV_PYTHON=%PYTHON_CMD%
    set VENV_PIP=pip
)

%VENV_PYTHON% -c "import fastapi, uvicorn, pandas" >nul 2>nul
if %errorlevel% neq 0 (
    echo [INFO] Installing required packages (one-time setup)...
    %VENV_PIP% install -r requirements.txt
    %VENV_PIP% install pywebview
)

echo.
echo [STARTING] Launching Florida 6A Football Analytics...
echo.

%VENV_PYTHON% desktop_app.py

if %errorlevel% neq 0 (
    echo.
    echo [NOTICE] Application closed or exited with code %errorlevel%.
    pause
)
