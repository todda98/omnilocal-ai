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

if "%PY_EXE%"=="python" (
    echo [Setup] Creazione ambiente .venv locale e installazione dipendenze...
    python -m venv "%~dp0.venv" && (if exist "%~dp0backend\requirements.lock" ("%~dp0.venv\Scripts\python.exe" -m pip install --require-hashes -r "%~dp0backend\requirements.lock") else ("%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0backend\requirements.txt")) && set "PY_EXE=%~dp0.venv\Scripts\python.exe"
)

cd /d "%~dp0backend"
echo Avvio FastAPI Backend (passa --https per certificati Tailscale + WebGPU mobile)...
"%PY_EXE%" run_server.py --host 0.0.0.0 --port 8000 %*
pause
