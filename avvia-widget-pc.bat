@echo off
chcp 65001 >nul
title OmniLocal PC Agent
cd /d "%~dp0"
echo Avvio widget PC Agent... (lascia aperta questa finestra)
".venv\Scripts\python.exe" "backend\pc_agent_widget.py"
echo.
echo Widget terminato o errore. Premi un tasto per chiudere.
pause >nul