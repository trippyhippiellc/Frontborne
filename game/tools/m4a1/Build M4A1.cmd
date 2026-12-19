@echo off
rem Frontborne M4A1 asset builder for Windows.
rem Run it from anywhere. It finds Blender and the repo itself.
rem Usage: Build M4A1.cmd [path\to\blender.exe] [path\to\game data]
setlocal
set "HERE=%~dp0"
for %%I in ("%HERE%..\..\..") do set "ROOT=%%~fI"
set "ASSETS=%ROOT%\game\assets\m4a1"
set "EXPORT=%ASSETS%\export"
set "DDS=%EXPORT%\sf_a_g_m4a1_hi.dds"
set "BAKER=%HERE%..\m4a1_materials\build_final_dds.py"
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
if not exist "%BAKER%" (
  echo Missing %BAKER%. The repository is incomplete or the path is wrong.
  exit /b 2
)

if "%DATA%"=="" if exist "%ROOT%\game\bin\data" set "DATA=%ROOT%\game\bin\data"
if "%DATA%"=="" if exist "%ROOT%\play-soldier-front\data" set "DATA=%ROOT%\play-soldier-front\data"

if not exist "%ASSETS%" mkdir "%ASSETS%"
echo Frontborne M4A1 build > "%LOG%"
echo Blender: %BLENDER% >> "%LOG%"
"%BLENDER%" --version >> "%LOG%" 2>&1

echo [1/4] geometry
echo [1/4] geometry >> "%LOG%"
"%BLENDER%" -b --factory-startup --python-exit-code 1 -P "%HERE%m4_build.py" -- >> "%LOG%" 2>&1
if errorlevel 1 goto failed

echo [2/4] materials, textures, rig, export
echo [2/4] materials, textures, rig, export >> "%LOG%"
"%BLENDER%" -b --factory-startup --python-exit-code 1 -P "%HERE%m4_finish.py" >> "%LOG%" 2>&1
if errorlevel 1 goto failed

echo [3/4] model-bake diffuse atlas to DXT1 DDS
echo [3/4] model-bake diffuse atlas to DXT1 DDS >> "%LOG%"
if exist "%DDS%" del /q "%DDS%"
"%BLENDER%" -b --factory-startup --python-exit-code 1 -P "%BAKER%" >> "%LOG%" 2>&1
if errorlevel 1 goto failed
if not exist "%DDS%" goto nodds

echo [4/4] install
echo [4/4] install >> "%LOG%"
if "%DATA%"=="" (
  echo No game data folder found. Pass it as the second argument.
  echo Build finished. DDS atlas: %DDS%
  echo Build finished. Files are in %ASSETS%
  exit /b 0
)
py -3 "%HERE%install_m4a1.py" --data "%DATA%" --require-dds >> "%LOG%" 2>&1
if errorlevel 1 goto failed
py -3 "%HERE%install_m4a1.py" --data "%DATA%" --check --require-dds >> "%LOG%" 2>&1
if errorlevel 1 goto failed
echo Done. DDS atlas: %DDS%
echo Done. Log: %LOG%
exit /b 0

:nodds
echo Build failed: the model-bake DDS atlas was not created: %DDS% >> "%LOG%"
echo Build failed: the model-bake DDS atlas was not created: %DDS%
echo See the log: %LOG%
exit /b 1

:failed
echo Build failed. Send this log to your Freebuff chat: %LOG%
exit /b 1
