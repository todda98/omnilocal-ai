@echo off
chcp 65001 >nul
title OmniLocal AI Server
cd /d "%~dp0backend"
echo =======================================================
echo    Avvio OmniLocal AI Server (0.0.0.0:8000)
echo    PC Localhost: http://127.0.0.1:8000
echo    Rete Locale / Tailscale: rilevamento automatico
echo    (su LAN serve un token API: OMNILOCAL_API_TOKEN o "api_token" in config.json)
echo =======================================================

set "PY_EXE=python"
if exist "..\.venv\Scripts\python.exe" set "PY_EXE=..\.venv\Scripts\python.exe"
if exist "..\venv\Scripts\python.exe" set "PY_EXE=..\venv\Scripts\python.exe"

if "%PY_EXE%"=="python" (
    echo [Setup] Creazione ambiente .venv locale e installazione dipendenze...
    python -m venv "..\.venv" && (if exist "requirements.lock" ("..\.venv\Scripts\python.exe" -m pip install --require-hashes -r requirements.lock) else ("..\.venv\Scripts\python.exe" -m pip install -r requirements.txt)) && set "PY_EXE=..\.venv\Scripts\python.exe"
)

"%PY_EXE%" run_server.py --host 0.0.0.0 --port 8000
pause
