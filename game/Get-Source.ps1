# Get-Source.ps1
# Prepares this game folder from the pinned OpenSF upstream commit:
#   1. downloads the pinned OpenSF-Client archive (source, vendor/, Content/fidelity),
#   2. extracts the source tree and the build dependencies here in game\,
#   3. applies Frontborne's fork patches from fork\patches (Home.cpp is joined from fork\home parts),
#   4. writes the Frontborne target names into CMake and checks that all targets exist.
# No Team Vanilla account is needed and no game data or game executable is downloaded.
# Windows PowerShell 5.1 compatible. Run by Build-Frontborne.ps1, or by hand.
#
# Upstream record: fork\UPSTREAM.txt
#   https://github.com/TsyVM/OpenSF-Client/archive/9c3c278dea08123c8a09a86f727b7e836c855f57.zip

$ErrorActionPreference = 'Stop'

$Root = $PSScriptRoot
Set-Location -LiteralPath $Root

$ClientCommit = '9c3c278dea08123c8a09a86f727b7e836c855f57'
$ZipUrl = "https://github.com/TsyVM/OpenSF-Client/archive/$ClientCommit.zip"
$ZipRoot = "OpenSF-Client-$ClientCommit"
$Zip = Join-Path $env:TEMP "Frontborne-OpenSF-$ClientCommit.zip"

function Test-SourceReady {
    $checks = @(
        'Shared\Game\Protocol.hpp',
        'Shared\Game\LanDiscovery.hpp',
        'Server\Source\Server.cpp',
        'CMakeLists.txt',
        'Client\Source\Game\Screens\Home.cpp',
        'Client\PC\legacysf.ico',
        'Client\Content\fidelity',
        'vendor\VanGUI\cmake',
        'audio\manifest.json',
        'audio\menu_theme.wav',
        'audio\music_manifest.json',
        'audio\music\music_menu.wav',
        'fork\.ready'
    )
    foreach ($c in $checks) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $c))) { return $false }
    }
    return $true
}

function Move-Dir([string]$From, [string]$To) {
    if (Test-Path -LiteralPath $To) { Remove-Item -LiteralPath $To -Recurse -Force }
    $parent = Split-Path -Parent $To
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    try {
        Move-Item -LiteralPath $From -Destination $To -Force
    } catch {
        # Works when TEMP and the game folder are on different drives.
        Copy-Item -LiteralPath $From -Destination $To -Recurse -Force
        Remove-Item -LiteralPath $From -Recurse -Force
    }
}

if (Test-SourceReady) {
    Write-Host 'Frontborne source tree and build dependencies are already prepared.'
    exit 0
}

# Setup is about to run: drop any old ready marker so a failed run never looks finished.
Remove-Item -LiteralPath (Join-Path $Root 'fork\.ready') -Force -ErrorAction SilentlyContinue

$py = Get-Command 'py' -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host 'ERROR: py (Python Launcher) was not found on PATH.' -ForegroundColor Red
    Write-Host 'Install Python 3 from https://www.python.org/downloads/windows/ with the "py launcher" option.'
    exit 1
}

Write-Host "Frontborne fork setup: pinned OpenSF base $ClientCommit"
if (-not (Test-Path -LiteralPath $Zip)) {
    Write-Host 'Downloading the pinned upstream source archive...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri $ZipUrl -OutFile $Zip -UseBasicParsing
}
if (-not (Test-Path -LiteralPath $Zip) -or ((Get-Item -LiteralPath $Zip).Length -lt 1000000)) {
    Write-Host 'ERROR: the source archive download failed or is too small.' -ForegroundColor Red
    Write-Host "Download it by hand from $ZipUrl and save it as $Zip, then run this script again."
    exit 1
}

$Stage = Join-Path $env:TEMP ("frontborne-stage-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $Stage -Force | Out-Null
try {
    Write-Host 'ExtractingUXY05ource...'
    Y00s.cource...'