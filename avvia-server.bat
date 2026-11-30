@echo off
chcp 65001 >nul
title OmniLocal AI Server
cd /d "%~dp0backend"
echo =======================================================
echo    Avvio OmniLocal AI Server (0.0.0.0:8000)
echo    PC Localhost: http://127.0.0.1:8000
echo    Rete Locale / Tailscale: rilevamento automatico
echo =======================================================

set "PY_EXE=python"
if exist "..\.venv\Scripts\python.exe" set "PY_EXE=..\.venv\Scripts\python.exe"
if exist "..\venv\Scripts\python.exe" set "PY_EXE=..\venv\Scripts\python.exe"
if exist "%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
) else if exist "%USERPROFILE%\.unsloth\studio\unsloth_studio\Scripts\python.exe" (
    set "PY_EXE=%USERPROFILE%\.unsloth\studio\unsloth_studio\Scripts\python.exe"
)

"%PY_EXE%" -m uvicorn main:app --host 0.0.0.0 --port 8000
pause
