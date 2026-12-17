@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Get-SoldierFront.ps1"
echo.
pause
endlocal
