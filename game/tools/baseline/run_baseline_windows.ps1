# run_baseline_windows.ps1
# Phase 1 baseline check on Windows: builds FrontborneBaselineHarness (the two-client protocol
# harness) against the already-built server core, starts FrontborneServer.exe offline in a
# temporary folder and runs the harness. Needs the normal build tools (Visual Studio C++ and
# CMake 3.28+) plus a built bin\FrontborneServer.exe and the game data in bin\data.
#
# Usage (from game\):  powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\baseline\run_baseline_windows.ps1
# Options: -Port 27240  -DataDir <path>  -NoBuild (use an existing bin\FrontborneBaselineHarness.exe)
param(
    [int]$Port = 27240,
    [string]$DataDir = '',
    [switch]$NoBuild
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Bin = Join-Path $Root 'bin'
$ServerExe = Join-Path $Bin 'FrontborneServer.exe'
$HarnessExe = Join-Path $Bin 'FrontborneBaselineHarness.exe'
if (-not $DataDir) { $DataDir = Join-Path $Bin 'data' }
if (-not (Test-Path -LiteralPath $ServerExe)) { throw "bin\FrontborneServer.exe not found. Run Build Frontborne.cmd first." }
if (-not (Test-Path -LiteralPath (Join-Path $DataDir 'weapon'))) { throw "Game data not found in $DataDir. Run play-soldier-front\Play Soldier Front.cmd once." }

if (-not $NoBuild -or -not (Test-Path -LiteralPath $HarnessExe)) {
    $cmake = Get-Command 'cmake' -ErrorAction SilentlyContinue
    if (-not $cmake) { throw 'cmake was not found on PATH (CMake 3.28 or newer).' }
    $buildDir = Join-Path $Root 'build'
    Write-Host 'Configuring and building FrontborneBaselineHarness...'
    & cmake -S $Root -B $buildDir -A x64 -DFRONTBORNE_DEV_BYPASS=ON -DFRONTBORNE_BASELINE_HARNESS=ON
    if ($LASTEXITCODE -ne 0) { throw 'CMake configure failed.' }
    & cmake --build $buildDir --config Release --target FrontborneBaselineHarness
    if ($LASTEXITCODE -ne 0) { throw 'Harness build failed.' }
    if (-not (Test-Path -LiteralPath $HarnessExe)) { throw 'bin\FrontborneBaselineHarness.exe was not found after the build.' }
}

$RunDir = Join-Path $Root ('baseline-run-' + [Guid]::NewGuid().ToString('N').Substring(0, 6))
New-Item -ItemType Directory -Path $RunDir -Force | Out-Null
[System.IO.File]::WriteAllText((Join-Path $RunDir 'server.cfg'), "name = Baseline Server`r`nport = $Port`r`n")
New-Item -ItemType Junction -Path (Join-Path $RunDir 'data') -Target $DataDir | Out-Null
# Quote arguments with spaces: Start-Process -ArgumentList joins an array with spaces and does
# not quote elements itself in Windows PowerShell 5.1, which breaks paths such as "My Games".
$serverArgs = '--dir "' + $RunDir + '" --offline'
$proc = Start-Process -FilePath $ServerExe -ArgumentList $serverArgs -PassThru -WindowStyle Hidden
try {
    Start-Sleep -Seconds 3
    if ($proc.HasExited) { throw "FrontborneServer exited at once (code $($proc.ExitCode)). Check logs in $RunDir\logs." }
    & $HarnessExe $Port
    $rc = $LASTEXITCODE
} finally {
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    Start-Sleep -Milliseconds 300
    & cmd /c rmdir (Join-Path $RunDir 'data') 2>$null | Out-Null
    Remove-Item -LiteralPath $RunDir -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host "Harness exit code: $rc"
exit $rc
