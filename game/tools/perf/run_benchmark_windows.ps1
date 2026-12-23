# run_benchmark_windows.ps1
# Repeatable benchmark run for Frontborne.exe (patches 2600-2602). Build first with Build Frontborne.cmd.
# Runs an offline practice match on one map at a fixed window size with FRONTBORNE_PERF_LOG set,
# lets it warm up, stops it after the requested time, then summarizes the CSV log.
#
# Usage (from game\):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\perf\run_benchmark_windows.ps1
# Options:
#   -Map brickyard  -Seconds 300  -Warmup 30  -Width 1920 -Height 1080
#   -Renderer d3d11 | d3d12 | opengl   (default: the game's own pick)
#   -Settings <path>  (optional settings.cfg to use; its vsync / max fps / fidelity values apply)
#   -OutDir <folder>  (default: game\perf-out)
# Notes: the run uses --offline --profile Bench, so no account or service is needed. Check that
# the benchmark settings have vsync off and max_fps 0 or 144 before comparing runs.
param(
    [string]$Map = 'brickyard',
    [int]$Seconds = 300,
    [int]$Warmup = 30,
    [int]$Width = 1920,
    [int]$Height = 1080,
    [string]$Renderer = '',
    [string]$Settings = '',
    [string]$Profile = 'Bench',
    [string]$OutDir = ''
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Bin = Join-Path $Root 'bin'
$Exe = Join-Path $Bin 'Frontborne.exe'
if (-not (Test-Path -LiteralPath $Exe)) { throw 'bin\Frontborne.exe not found. Run Build Frontborne.cmd first.' }
if (-not (Test-Path -LiteralPath (Join-Path $Bin 'data\weapon'))) { throw 'Game data not found in bin\data. Run the play kit / Build Frontborne.cmd first.' }
if (-not $OutDir) { $OutDir = Join-Path $Root 'perf-out' }
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Csv = Join-Path $OutDir ("perf-$Map-$Stamp.csv")

$argList = @('--offline', '--profile', $Profile, '--map', $Map, '--size', "${Width}x${Height}")
if ($Settings) { $argList += @('--settings', $Settings) }
switch ($Renderer.ToLower()) {
    'd3d12' { $argList += '--d3d12' }
    'd3d11' { $argList += '--d3d11' }
    'opengl' { $argList += '--opengl' }
}
# Start-Process -ArgumentList joins the array with spaces after quoting nothing in Windows
# PowerShell 5.1, so build the command line with explicit quotes for paths that have spaces.
$argLine = ($argList | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' '

$oldLog = $env:FRONTBORNE_PERF_LOG
$env:FRONTBORNE_PERF_LOG = $Csv
Write-Host "Benchmark: map=$Map size=${Width}x${Height} warmup=${Warmup}s run=${Seconds}s"
Write-Host "CSV: $Csv"
$proc = Start-Process -FilePath $Exe -ArgumentList $argLine -WorkingDirectory $Bin -PassThru
try {
    Start-Sleep -Seconds ($Warmup + $Seconds)
    if ($proc.HasExited) { throw "Frontborne exited during the benchmark (exit code $($proc.ExitCode))." }
} finally {
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    if ($null -eq $oldLog) { Remove-Item Env:FRONTBORNE_PERF_LOG -ErrorAction SilentlyContinue } else { $env:FRONTBORNE_PERF_LOG = $oldLog }
}
if (-not (Test-Path -LiteralPath $Csv)) { throw 'The benchmark did not write a CSV log (check that the game reached a map).' }
py -3 (Join-Path $PSScriptRoot 'summarize_perf_csv.py') $Csv --warmup $Warmup
$rc = $LASTEXITCODE
if ($rc -ne 0) { throw 'The CSV summary failed (see above).' }
exit 0
