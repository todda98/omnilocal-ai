@echo off
chcp 65001 >nul
echo Avvio manuale llama-server (usa .\bin\llama-server.exe se presente)...
set "LLAMA_BIN=%~dp0bin\llama-server.exe"
if not exist "%LLAMA_BIN%" set "LLAMA_BIN=llama-server.exe"
if "%~1"=="" (
    echo Uso: run_llama.bat "percorso\al\modello.gguf"
    exit /b 1
)
"%LLAMA_BIN%" -m "%~1" --host 127.0.0.1 --port 8080 -ngl 99 -c 8192
