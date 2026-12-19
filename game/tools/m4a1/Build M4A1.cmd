@echo off
rem Frontborne M4A1 asset builder for Windows.
rem Run it from anywhere. It finds Blender and the repo itself.
rem Usage: Build M4A1.cmd [path\to\blender.exe] [path\to\game data]
setlocal
set "HERE=%~dp0"
for %%I in ("%HERE%..\..\..") do set "ROOT=%%~fI"
set "ASSETS=%ROOT%\game\assets\m4a1"
set "LOG=%ASSETS%\build_log.txt"
set "BLENDER=%~1"
set "DATA=%~2"

if "%BLENDER%"=="" if defined BLENDER_EXE set "BLENDER=%BLENDER_EXE%"
if "%BLENDER%"=="" for /d %%D in ("C:\Program Files\Blender Foundation\Blender*") do set "BLENDER=%%~fD\blender.exe"
if "%BLENDER%"=="" for /d %%D in ("C:\Program Files\Blender*") do set "BLENDER=%%~fD\blender.exe"
if not exist "%BLENDER%" (
  echo Could not find blender.exe. Pass it as the first argument.
  exit /b 2
)

if "%DATA%"=="" if exist "%ROOT%\game\bin\data" set "DATA=%ROOT%\game\bin\data"
if "%DATA%"=="" if exist "%ROOT%\play-soldier-front\data" set "DATA=%ROOT%\play-soldier-front\data"

if not exist "%ASSETS%" mkdir "%ASSETS%"
echo Frontborne M4A1 build > "%LOG%"
echo Blender: %BLENDER% >> "%LOG%"
"%BLENDER%" --version >> "%LOG%" 2>&1

echo [1/3] geometry
echo [1/3] geometry >> "%LOG%"
"%BLENDER%" -b --factory-startup -P "%HERE%m4_build.py" -- >> "%LOG%" 2>&1
if errorlevel 1 goto failed

echo [2/3] materials, textures, rig, export
echo [2/3] materials, textures, rig, export >> "%LOG%"
"%BLENDER%" -b --factory-startup -P "%HERE%m4_finish.py" >> "%LOG%" 2>&1
if errorlevel 1 goto failed

echo [3/3] install
echo [3/3] install >> "%LOG%"
if "%DATA%"=="" (
  echo No game data folder found. Pass it as the second argument.
  echo Build finished. Files are in %ASSETS%
  exit /b 0
)
py -3 "%HERE%install_m4a1.py" --data "%DATA%" >> "%LOG%" 2>&1
py -3 "%HERE%install_m4a1.py" --data "%DATA%" --check >> "%LOG%" 2>&1
echo Done. Log: %LOG%
exit /b 0

:failed
echo Build failed. Send this log to your Freebuff chat: %LOG%
exit /b 1
