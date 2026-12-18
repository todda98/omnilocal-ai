@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0build_exe.ps1"
if errorlevel 1 (
  echo Build fallita.
  pause
  exit /b 1
)
echo.
echo OmniLocal.exe pronto nella cartella principale di omnilocal.ai!
pause
