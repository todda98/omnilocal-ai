@echo off
chcp 65001 >nul
title OmniLocal AI - Server Standalone
echo ========================================================
echo   Avvio OmniLocal AI Server (Autonomo / Standalone)
echo   Download automatico llama.cpp al primo avvio
echo ========================================================

set "PY_EXE=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY_EXE=%~dp0.venv\Scripts\python.exe"
if exist "%~dp0venv\Scripts\python.exe" set "PY_EXE=%~dp0venv\Scripts\python.exe"
if exist "%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
)

cd /d "%~dp0backend"
echo Avvio FastAPI Backend su http://0.0.0.0:8000 ...
"%PY_EXE%" -m uvicorn main:app --host 0.0.0.0 --port 8000
pause
