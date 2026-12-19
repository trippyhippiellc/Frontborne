@echo off
setlocal
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PY=python"
    )
)
if defined PY (
    %PY% "%~dp0tools\install_all.py" --check --quiet
    if errorlevel 1 echo WARNING: Some optional content (maps, guns or soldier looks) is missing. Run Build Frontborne.cmd or: py -3 tools\install_all.py
) else (
    echo WARNING: Python was not found. Optional content was not checked.
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\FrontborneLauncher.ps1"
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
