@echo off
chcp 65001 >nul
title OmniLocal AI Studio - Server
cd /d "%~dp0\backend"

echo ===================================================================
echo               OmniLocal AI - Edge-to-Server Studio
echo               Supporto Ibrido: Dispositivo Locale + Server GPU
echo ===================================================================
echo.

set "PY_EXE=python"
if exist "..\.venv\Scripts\python.exe" set "PY_EXE=..\.venv\Scripts\python.exe"
if exist "..\venv\Scripts\python.exe" set "PY_EXE=..\venv\Scripts\python.exe"
if exist "%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
)

echo [1/2] Rilevamento ambiente Python... (%PY_EXE%)
echo [2/2] Avvio OmniLocal Server su http://0.0.0.0:8000 ...
echo.

"%PY_EXE%" -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
pause
