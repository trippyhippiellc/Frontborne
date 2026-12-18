@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-Frontborne.ps1"
echo.
pause
endlocal
