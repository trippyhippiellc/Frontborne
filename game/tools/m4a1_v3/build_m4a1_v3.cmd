@echo off
rem Frontborne M4A1 V3 export for Windows (Blender 5.1.1 required).
rem Usage: build_m4a1_v3.cmd "C:\path\to\test1.blend"
rem The reference is opened read-only; the script checks its SHA-256 before and after.
setlocal
if "%~1"=="" (
  echo Usage: build_m4a1_v3.cmd "C:\path\to\test1.blend"
  exit /b 2
)
if "%BLENDER%"=="" set "BLENDER=C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
if not exist "%BLENDER%" (
  echo Blender 5.1.1 not found. Set BLENDER to blender.exe.
  exit /b 2
)
set "REF=%~1"
set "HERE=%~dp0"
set "REPO=%HERE%..\..\.."
for %%I in ("%REF%") do set "REF_SIZE=%%~zI"
if not "%REF_SIZE%"=="580564" (
  echo Reference size is %REF_SIZE% bytes, expected 580564. Stop.
  exit /b 3
)
for /f "usebackq delims=" %%H in (`powershell -NoProfile -Command "(Get-FileHash -Algorithm SHA256 -LiteralPath '%REF%').Hash"`) do set "REF_HASH=%%H"
set "REF_HASH=%REF_HASH: =%"
if /i not "%REF_HASH%"=="8150e62c30e8f9501cf10faafd741068ea389605084ccfc0b5a6635f67925cf0" (
  echo Reference SHA-256 is %REF_HASH%, expected 8150e62c30e8f9501cf10faafd741068ea389605084ccfc0b5a6635f67925cf0. Stop.
  exit /b 3
)
"%BLENDER%" --version | findstr /b "Blender 5.1.1" >nul
if errorlevel 1 (
  echo Blender 5.1.1 is required.
  exit /b 4
)
if not exist "%REPO%\game\assets\m4a1_v3\out" mkdir "%REPO%\game\assets\m4a1_v3\out"
if not exist "%REPO%\docs\evidence\m4a1_v3" mkdir "%REPO%\docs\evidence\m4a1_v3"
"%BLENDER%" -b --factory-startup --python-exit-code 1 -P "%HERE%m4v3_export.py" -- --src "%REF%" --out "%REPO%\game\assets\m4a1_v3\out" --evidence "%REPO%\docs\evidence\m4a1_v3" --render
if errorlevel 1 (
  echo Export failed. The reference file was not modified.
  exit /b 1
)
python "%HERE%m4v3_gunsmith.py" --manifest "%REPO%\game\assets\m4a1_v3\out\m4a1_v3_manifest.json" --data "%REPO%\game\data" --out "%REPO%\game\data\gunsmith_parts_v3.json"
if errorlevel 1 (
  echo Gunsmith mapping failed.
  exit /b 1
)
python "%REPO%\game\tools\gunsmith\gen_gunsmith.py"
if errorlevel 1 (
  echo Gunsmith header generation failed.
  exit /b 1
)
rem Composed-model checks: 17 modules at their sockets, one part per slot, mesh log.
rem Fails the build on a placement defect or two parts in one slot.
python "%HERE%v3_compose_check.py" --manifest "%REPO%\game\assets\m4a1_v3\out\m4a1_v3_manifest.json" --data "%REPO%\game\data\gunsmith_parts_v3.json" --header "%REPO%\game\fork\devcontent\GunsmithParts.hpp"
if errorlevel 1 (
  echo V3 compose check failed: placement defect or two parts share a slot. Stop.
  exit /b 1
)
rem Render the five evidence PNGs from the composed modules (1440x810 RGB PNG).
if not "%M4V3_SKIP_RENDER%"=="1" (
  "%BLENDER%" -b --factory-startup --python-exit-code 1 -P "%HERE%m4v3_render_composed.py" -- --src "%REF%" --manifest "%REPO%\game\assets\m4a1_v3\out\m4a1_v3_manifest.json" --out "%REPO%\docs\evidence\m4a1_v3" --samples 24
  if errorlevel 1 (
    echo Composed render failed. Stop.
    exit /b 1
  )
)
echo M4A1 V3 export done. Output: %REPO%\game\assets\m4a1_v3\out
exit /b 0
