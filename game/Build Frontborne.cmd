@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-Frontborne.ps1"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo BUILD FAILED (exit code %RC%).
endlocal & exit /b %RC%
