# Get-SoldierFront.ps1
# Downloads the real Soldier Front Legacy game and its game data to this folder,
# then starts the game. Works in Windows PowerShell 5.1.
# The game and data belong to TeamVanilla and Dragonfly. They are not stored in this repo.

$ErrorActionPreference = 'Stop'

$WinUrl = 'https://sf.teamvanilla.dev/files/SoldierFrontLegacy-Windows.zip'
$ApkUrl = 'https://sf.teamvanilla.dev/files/SoldierFrontLegacy-Android.apk'

function Stop-WithMessage {
    param([string]$Message)
    Write-Host ''
    Write-Host 'ERROR: ' $Message -ForegroundColor Red
    Write-Host ''
    Read-Host 'Press Enter to close'
    exit 1
}

function Invoke-Curl {
    param([string[]]$Arguments)
    & curl.exe @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "curl.exe failed with exit code $LASTEXITCODE."
    }
}

try {
    # Work in the folder that holds this script.
    $Root = $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($Root)) {
        $Root = Split-Path -Parent $MyInvocation.MyCommand.Path
    }
    Set-Location -LiteralPath $Root

    $ExePath = Join-Path $Root 'legacysf.exe'
    $DataPath = Join-Path $Root 'data'
    $WeaponPath = Join-Path $DataPath 'weapon'

    Write-Host 'Frontborne - Soldier Front Legacy play kit' -ForegroundColor Cyan
    Write-Host "Folder: $Root"
    Write-Host ''

    # Already installed? Skip the downloads and start the game.
    if ((Test-Path -LiteralPath $ExePath) -and (Test-Path -LiteralPath $WeaponPath)) {
        Write-Host 'Soldier Front Legacy and its data are already here. Starting the game...'
        Start-Process -FilePath $ExePath -WorkingDirectory $Root
        exit 0
    }

    # Check the tools that Windows 10 should already have.
    if (-not (Get-Command 'curl.exe' -ErrorAction SilentlyContinue)) {
        throw 'curl.exe was not found. It comes with Windows 10 version 1803 and newer. Please update Windows or install curl.'
    }

    $CurlProgress = '--progress-bar'
    # ---- Step 1: Windows game -------------------------------------------------
    Write-Host '[1/4] Downloading the Soldier Front Legacy Windows game (about 6.6 MB)...'
    $ZipPath = Join-Path $env:TEMP 'sflegacy-windows.zip'
    if (Test-Path -LiteralPath $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force
    }
    Invoke-Curl -Arguments @('-L', '--fail', '--retry', '3', $CurlProgress, '-o', $ZipPath, $WinUrl)
    if (-not (Test-Path -LiteralPath $ZipPath) -or ((Get-Item -LiteralPath $ZipPath).Length -le 0)) {
        throw 'The Windows game download is empty.'
    }

    Write-Host 'Extracting the Windows game...'
    # Keep our own kit README if the game zip also contains a README.md.
    $KitReadme = Join-Path $Root 'README.md'
    $KitReadmeBackup = Join-Path $env:TEMP 'sf-kit-README.md'
    $HadKitReadme = Test-Path -LiteralPath $KitReadme
    if ($HadKitReadme) {
        Copy-Item -LiteralPath $KitReadme -Destination $KitReadmeBackup -Force
    }
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $Root -Force
    if ($HadKitReadme) {
        Copy-Item -LiteralPath $KitReadmeBackup -Destination $KitReadme -Force
        Remove-Item -LiteralPath $KitReadmeBackup -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue

    if (-not (Test-Path -LiteralPath $ExePath)) {
        throw "legacysf.exe was not found after extracting the game zip. Check that the download is complete."
    }

    # ---- Step 2: Android package (holds the game data) -----------------------
    Write-Host ''
    Write-Host '[2/4] Downloading the game data package (about 1.3 GB).' -ForegroundColor Yellow
    Write-Host '      This can take a few minutes. Keep this window open.'
    $ApkPath = Join-Path $env:TEMP 'sflegacy.apk'
    if (Test-Path -LiteralPath $ApkPath) {
        Remove-Item -LiteralPath $ApkPath -Force
    }
    Invoke-Curl -Arguments @('-L', '--fail', '--retry', '3', $CurlProgress, '-o', $ApkPath, $ApkUrl)
    if (-not (Test-Path -LiteralPath $ApkPath) -or ((Get-Item -LiteralPath $ApkPath).Length -le 0)) {
        throw 'The game data download is empty.'
    }

    # ---- Step 3: Extract assets/data from the APK ----------------------------
    Write-Host ''
    Write-Host '[3/4] Extracting the game data (maps, weapons, sounds, menus)...' -ForegroundColor Yellow
    $Stage = Join-Path $env:TEMP 'sflegacy-data'
    if (Test-Path -LiteralPath $Stage) {
        Remove-Item -LiteralPath $Stage -Recurse -Force
    }
    New-Item -ItemType Directory -Path $Stage -Force | Out-Null

    $Extracted = $false
    $TarExe = Join-Path $env:SystemRoot 'System32\tar.exe'
    if (Test-Path -LiteralPath $TarExe) {
        Write-Host 'Using Windows tar.exe...'
        & $TarExe -xf $ApkPath -C $Stage 'assets/data'
        if (($LASTEXITCODE -eq 0) -and (Test-Path -LiteralPath (Join-Path $Stage 'assets\data\weapon'))) {
            $Extracted = $true
        } else {
            Write-Host 'tar.exe could not extract the data. Trying the backup method...' -ForegroundColor Yellow
            if (Test-Path -LiteralPath $Stage) {
                Remove-Item -LiteralPath $Stage -Recurse -Force
            }
            New-Item -ItemType Directory -Path $Stage -Force | Out-Null
        }
    } else {
        Write-Host 'tar.exe was not found. Using the backup method...' -ForegroundColor Yellow
    }

    if (-not $Extracted) {
        # Fallback: Expand-Archive needs a .zip file name. Copy the APK, then unpack it.
        $ApkZip = Join-Path $env:TEMP 'sflegacy-apk.zip'
        Copy-Item -LiteralPath $ApkPath -Destination $ApkZip -Force
        try {
            Expand-Archive -LiteralPath $ApkZip -DestinationPath $Stage -Force
        } finally {
            if (Test-Path -LiteralPath $ApkZip) {
                Remove-Item -LiteralPath $ApkZip -Force -ErrorAction SilentlyContinue
            }
        }
        if (Test-Path -LiteralPath (Join-Path $Stage 'assets\data\weapon')) {
            $Extracted = $true
        }
    }

    if (-not $Extracted) {
        throw 'The game data (assets\data) was not found inside the downloaded package. The download may be incomplete. Run this script again.'
    }

    # ---- Step 4: Move data beside legacysf.exe and start --------------------
    Write-Host 'Installing the data folder beside legacysf.exe...'
    $SourceData = Join-Path $Stage 'assets\data'
    if (Test-Path -LiteralPath $DataPath) {
        Remove-Item -LiteralPath $DataPath -Recurse -Force
    }
    try {
        Move-Item -LiteralPath $SourceData -Destination $DataPath -Force
    } catch {
        # Works even when TEMP and the game folder are on different drives.
        Copy-Item -LiteralPath $SourceData -Destination $DataPath -Recurse -Force
        Remove-Item -LiteralPath $SourceData -Recurse -Force
    }

    # Delete the temp APK and staging folder to save disk space.
    if (Test-Path -LiteralPath $ApkPath) {
        Remove-Item -LiteralPath $ApkPath -Force
    }
    if (Test-Path -LiteralPath $Stage) {
        Remove-Item -LiteralPath $Stage -Recurse -Force
    }

    if (-not (Test-Path -LiteralPath $WeaponPath)) {
        throw 'The data folder was moved, but data\weapon is missing. Run this script again.'
    }

    Write-Host ''
    Write-Host '[4/4] Starting Soldier Front Legacy...' -ForegroundColor Green
    Write-Host 'In the game: sign in > create account > make soldier > This PC (play and host here).'
    Write-Host 'Pick Training Room, then New Room to play solo against bots.'
    Write-Host ''
    Start-Process -FilePath $ExePath -WorkingDirectory $Root
    exit 0
} catch {
    Stop-WithMessage $_.Exception.Message
}
