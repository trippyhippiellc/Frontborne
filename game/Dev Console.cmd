@echo off
setlocal
title Frontborne Dev Console
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto nopython
py -3 "%~dp0devconsole\launcher.py" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo The Dev Console stopped with code %RC%.
endlocal & exit /b %RC%

:nopython
echo Python 3.12 was not found.
echo Install Python 3.12 from python.org with the "py" launcher, then run this again.
echo.
pause
endlocal & exit /b 1
