@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\FrontborneLauncher.ps1"
if errorlevel 1 pause
endlocal
