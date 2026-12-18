@echo off
setlocal
rem Frontborne Dev Console: starts the local tool (Python 3.12 via "py -3") and opens it in the browser.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.12 was not found. Install Python 3.12 with the "py" launcher and run this again.
  pause
  exit /b 1
)
py -3 "%~dp0devconsole\app.py" %*
if errorlevel 1 pause
endlocal
