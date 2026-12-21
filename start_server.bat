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

if "%PY_EXE%"=="python" (
    echo [Setup] Creazione ambiente .venv locale e installazione dipendenze server...
    python -m venv "..\.venv" && (if exist "requirements.lock" ("..\.venv\Scripts\python.exe" -m pip install --require-hashes -r requirements.lock) else ("..\.venv\Scripts\python.exe" -m pip install -r requirements.txt)) && set "PY_EXE=..\.venv\Scripts\python.exe"
)

echo [1/2] Rilevamento ambiente Python... (%PY_EXE%)
echo [2/2] Avvio OmniLocal Server su http://0.0.0.0:8000 ...
echo         (se il server e su LAN serve un token API: OMNILOCAL_API_TOKEN o "api_token" in config.json)
echo.

"%PY_EXE%" run_server.py --host 0.0.0.0 --port 8000 --reload
pause
