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
        'audio\music_manifest.json",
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
        # Works when TEMP and t