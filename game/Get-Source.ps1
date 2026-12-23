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
$ClientArchiveSha256 = '82bee671b2fd21f49def8a03ee20a8d0bde34f633e603b24e288013480c37124'
$ZipUrl = "https://github.com/TsyVM/OpenSF-Client/archive/$ClientCommit.zip"
$ZipRoot = "OpenSF-Client-$ClientCommit"
$Zip = Join-Path $env:TEMP "Frontborne-OpenSF-$ClientCommit.zip"

# Fingerprint of the whole patch set. A new or changed patch makes the ready marker stale, so
# Get-Source.ps1 runs the copy and patch steps again and the fix reaches an existing game tree.
function Get-PatchStamp {
    $list = @()
    foreach ($f in (Get-ChildItem -LiteralPath (Join-Path $Root 'fork\patches') -Filter '*.patch' | Sort-Object Name)) {
        $list += $f.Name
        $list += (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
    }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes(($list -join "`n"))
        return 'stamp=' + (([BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', '').ToLower())
    } finally {
        $sha.Dispose()
    }
}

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
        'fork\patches',
        'fork\.ready',
        'fork\.applied'
    )
    foreach ($c in $checks) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $c))) { return $false }
    }
    $readyFile = Join-Path $Root 'fork\.ready'
    $readyText = [System.IO.File]::ReadAllText($readyFile).Trim()
    if ($readyText -ne (Get-PatchStamp)) { return $false }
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

# Setup is about to run: drop the ready marker so a failed run never looks finished. The applied
# manifest (fork\.applied) is kept: Apply-Fork.py uses it to skip fork-layer files that the
# upstream copy does not reset (launcher, fork self-tests) when the patch set changed.
Remove-Item -LiteralPath (Join-Path $Root 'fork\.ready') -Force -ErrorAction SilentlyContinue

$pyExe = $null
$pyArgs = @()
$pyLauncher = Get-Command 'py' -ErrorAction SilentlyContinue
if ($pyLauncher) {
    & $pyLauncher.Source -3 --version *> $null
    if ($LASTEXITCODE -eq 0) { $pyExe = $pyLauncher.Source; $pyArgs = @('-3') }
}
if (-not $pyExe) {
    $pythonCmd = Get-Command 'python' -ErrorAction SilentlyContinue
    if ($pythonCmd) {
        & $pythonCmd.Source --version *> $null
        if ($LASTEXITCODE -eq 0) { $pyExe = $pythonCmd.Source; $pyArgs = @() }
    }
}
if (-not $pyExe) {
    Write-Host 'ERROR: Python 3 was not found on PATH (tried "py -3" and "python").' -ForegroundColor Red
    Write-Host 'Install Python 3 from https://www.python.org/downloads/windows/.'
    exit 1
}

Write-Host "Frontborne fork setup: pinned OpenSF base $ClientCommit"
function Test-ZipHash {
    if (-not (Test-Path -LiteralPath $Zip)) { return $false }
    if ((Get-Item -LiteralPath $Zip).Length -lt 1000000) { return $false }
    $hash = (Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash.ToLower()
    return ($hash -eq $ClientArchiveSha256)
}
if (-not (Test-ZipHash)) {
    if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
    Write-Host 'Downloading the pinned upstream source archive...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri $ZipUrl -OutFile $Zip -UseBasicParsing
}
if (-not (Test-ZipHash)) {
    Write-Host 'ERROR: the source archive download failed, is too small, or does not match the pinned SHA-256.' -ForegroundColor Red
    Write-Host "Expected SHA-256: $ClientArchiveSha256"
    Write-Host "Download it by hand from $ZipUrl and save it as $Zip, then run this script again."
    exit 1
}

$Stage = Join-Path $env:TEMP ("frontborne-stage-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $Stage -Force | Out-Null
try {
    Write-Host 'Extracting the upstream source...'
    $TarExe = Join-Path $env:SystemRoot 'System32\tar.exe'
    $Extracted = $null
    if (Test-Path -LiteralPath $TarExe) {
        & $TarExe -xf $Zip -C $Stage
        if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath (Join-Path $Stage $ZipRoot))) {
            $Extracted = Join-Path $Stage $ZipRoot
        }
    }
    if (-not $Extracted) {
        if (Test-Path -LiteralPath (Join-Path $Stage $ZipRoot)) {
            $Extracted = Join-Path $Stage $ZipRoot
        } else {
            # Windows tar failed or is missing: use PowerShell's slower Expand-Archive.
            Expand-Archive -LiteralPath $Zip -DestinationPath $Stage -Force
            $Extracted = Join-Path $Stage $ZipRoot
        }
    }
    if (-not (Test-Path -LiteralPath $Extracted)) {
        throw 'The pinned source archive did not extract as expected.'
    }
    $ExtractedFull = (Resolve-Path -LiteralPath $Extracted).Path

    # Top-level names owned by the Frontborne fork layer: never overwrite them.
    $KeepTop = @(
        'README.md', '.gitignore', '.gitattributes',
        'Build Frontborne.cmd', 'Play Frontborne.cmd', 'Build-Frontborne.ps1',
        'Get-Source.ps1', 'fork', 'launcher', 'service', 'devconsole', 'Dev Console.cmd', 'data'
    )
    $SkipDirs = @('vendor', 'Client/Content')
    $copied = 0
    Write-Host 'Copying the pinned source tree into game\...'
    foreach ($f in Get-ChildItem -LiteralPath $Extracted -Recurse -File -Force) {
        $rel = $f.FullName.Substring($ExtractedFull.Length + 1).Replace('\', '/')
        $top = $rel.Split('/')[0]
        if ($KeepTop -contains $top) { continue }
        $skip = $false
        foreach ($d in $SkipDirs) {
            if ($rel -eq $d -or $rel.StartsWith($d + '/')) { $skip = $true; break }
        }
        if ($skip) { continue }
        $dest = Join-Path $Root ($rel.Replace('/', [string][char]92))
        $destDir = Split-Path -Parent $dest
        if (-not (Test-Path -LiteralPath $destDir)) { New-Item -ItemType Directory -Path $destDir -Force | Out-Null }
        Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
        $copied++
    }
    Write-Host "  copied $copied upstream files."

    # Build dependencies and the two fidelity art files.
    if (-not (Test-Path -LiteralPath (Join-Path $Root 'vendor\VanGUI\cmake'))) {
        Write-Host 'Installing vendor/ (prebuilt third-party SDKs, about 130 MB)...'
        Move-Dir (Join-Path $Extracted 'vendor') (Join-Path $Root 'vendor')
    }
    if (-not (Test-Path -LiteralPath (Join-Path $Root 'Client\Content\fidelity'))) {
        Write-Host 'Installing Client\Content\fidelity...'
        $contentSrc = Join-Path $Extracted 'Client\Content'
        if (Test-Path -LiteralPath (Join-Path $contentSrc 'fidelity')) {
            Move-Dir $contentSrc (Join-Path $Root 'Client\Content')
        }
    }

    # Home.cpp is kept in fork\home as three text parts; join them into place (always overwrite).
    $homeParts = @('fork\home\Home.cpp.1', 'fork\home\Home.cpp.2', 'fork\home\Home.cpp.3')
    $homeDest = Join-Path $Root 'Client\Source\Game\Screens\Home.cpp'
    $homeText = ''
    foreach ($part in $homeParts) {
        $partPath = Join-Path $Root $part
        if (-not (Test-Path -LiteralPath $partPath)) { throw ('Home.cpp part missing: ' + $part) }
        $homeText += [System.IO.File]::ReadAllText($partPath)
    }
    $homeDir = Split-Path -Parent $homeDest
    if (-not (Test-Path -LiteralPath $homeDir)) { New-Item -ItemType Directory -Path $homeDir -Force | Out-Null }
    [System.IO.File]::WriteAllText($homeDest, $homeText, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host '  wrote Client\Source\Game\Screens\Home.cpp from fork\home parts.'

    # New C++ sources kept with the fork layer (Round 10): copied into the tree before the patches.
    foreach ($f in @('DevContent.hpp', 'DevContent.cpp', 'SoldierHit.hpp', 'SoldierHit.cpp', 'Smoothness.hpp', 'ThirdPersonCamera.hpp', 'HudLayout.hpp', 'UiLayout.hpp', 'Attachments.hpp', 'GunsmithParts.hpp', 'V3Kits.hpp', 'Cosmetics.hpp', 'WeaponMotion.hpp', 'MatchRules.hpp', 'DeathCam.hpp', 'Combat.hpp', 'HudFeedback.hpp', 'Minimap.hpp', 'BotModes.hpp', 'BotNav.hpp', 'OptionsModel.hpp', 'Transitions.hpp', 'Frag.hpp', 'Throwables.hpp', 'Domination.hpp', 'KillConfirmed.hpp', 'GunGame.hpp', 'SearchDestroy.hpp', 'CaptureFlag.hpp')) {
        $src = Join-Path $Root ('fork\devcontent\' + $f)
        if (Test-Path -LiteralPath $src) {
            Copy-Item -LiteralPath $src -Destination (Join-Path $Root ('Shared\Game\' + $f)) -Force
            Write-Host "  wrote Shared\Game\$f from fork\devcontent."
        }
    }

    # Round 12 (real online multiplayer): new files for hosting, LAN discovery and the Servers screen.
    $onlineFiles = @(
        @('LanDiscovery.hpp', 'Shared\Game\LanDiscovery.hpp'),
        @('Hosting.hpp', 'Client\Source\Game\Net\Hosting.hpp'),
        @('Hosting.cpp', 'Client\Source\Game\Net\Hosting.cpp')
    )
    foreach ($pair in $onlineFiles) {
        $src = Join-Path $Root ('fork\online\' + $pair[0])
        $dst = Join-Path $Root $pair[1]
        if (-not (Test-Path -LiteralPath $src)) { throw ('fork\online\' + $pair[0] + ' is missing.') }
        $dstDir = Split-Path -Parent $dst
        if (-not (Test-Path -LiteralPath $dstDir)) { New-Item -ItemType Directory -Path $dstDir -Force | Out-Null }
        Copy-Item -LiteralPath $src -Destination $dst -Force
        Write-Host ('  wrote ' + $pair[1] + ' from fork\online.')
    }

    # The Servers screen is kept in fork\online as three text parts (each file stays small, same
    # idea as Home.cpp); join them into Client\Source\Game\Screens\Servers.cpp before the patches.
    $srvParts = @('fork\online\Servers.part1.inc', 'fork\online\Servers.part2.inc', 'fork\online\Servers.part3.inc')
    $srvText = ''
    foreach ($part in $srvParts) {
        $partPath = Join-Path $Root $part
        if (-not (Test-Path -LiteralPath $partPath)) { throw ('Servers.cpp part missing: ' + $part) }
        $srvText += [System.IO.File]::ReadAllText($partPath)
    }
    $srvDir = Join-Path $Root 'Client\Source\Game\Screens'
    if (-not (Test-Path -LiteralPath $srvDir)) { New-Item -ItemType Directory -Path $srvDir -Force | Out-Null }
    [System.IO.File]::WriteAllText((Join-Path $srvDir 'Servers.cpp'), $srvText, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host '  wrote Client\Source\Game\Screens\Servers.cpp from fork\online parts.'
    # Transitions round (patches 1740-1779): loading screen, fades, join loading screen, Home backdrop.
    Copy-Item -LiteralPath (Join-Path $Root 'fork\transitions\Transitions.cpp') -Destination (Join-Path $srvDir 'Transitions.cpp') -Force
    Write-Host '  wrote Client\Source\Game\Screens\Transitions.cpp from fork\transitions.'

    # Apply the Frontborne fork layer (patches against the pinned base).
    Write-Host 'Applying the Frontborne fork (dev bypass, launcher hooks, Home menu, server mode)...'
    $forkScript = Join-Path $Root 'fork\Apply-Fork.py'
    if ($pyArgs.Count -gt 0) { & $pyExe @pyArgs $forkScript $Root }
    else { & $pyExe $forkScript $Root }
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not apply the Frontborne fork patches to the pinned source.'
    }
    # Original audio (Round 13): game\audio\manifest.json is in the repo; the 26 small WAV cues are
    # written by the generator into game\audio (deterministic, about 4 s, standard library only).
    Write-Host 'Generating the original sound cues (game\audio)...'
    $audioScript = Join-Path $Root 'tools\gen_audio.py'
    if ($pyArgs.Count -gt 0) { & $pyExe @pyArgs $audioScript }
    else { & $pyExe $audioScript }
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not generate the original sound cues (game\audio).'
    }
    # Audio pass 2: music, per-map ambience and announcer (tools/audio_music.py writes
    # game\audio\music\*.wav and game\audio\music_manifest.json, deterministic, about 20 s).
    Write-Host 'Generating the music, per-map ambience and announcer cues (game\audio\music)...'
    $musicScript = Join-Path $Root 'tools\audio_music.py'
    if ($pyArgs.Count -gt 0) { & $pyExe @pyArgs $musicScript }
    else { & $pyExe $musicScript }
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not generate the music, ambience and announcer cues (game\audio).'
    }
    # Marker: only a complete setup (base copied, Home.cpp written, all patches applied) counts as ready.
    # The stamp ties readiness to the current patch set, so new patches re-run setup next time.
    [System.IO.File]::WriteAllText((Join-Path $Root 'fork\.ready'), (Get-PatchStamp) + "`r`n")

    if (-not (Test-SourceReady)) {
        throw 'The source tree is incomplete after setup (a required file is missing).'
    }
    Write-Host 'Frontborne source tree is ready.' -ForegroundColor Green
    exit 0
} catch {
    Write-Host ''
    Write-Host ('SETUP ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host ''
    exit 1
} finally {
    if (Test-Path -LiteralPath $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue }
}
