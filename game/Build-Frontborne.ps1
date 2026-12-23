# Build-Frontborne.ps1
# Builds Frontborne.exe (the game) and FrontborneServer.exe (dedicated server) for Windows x64.
# Needs: Visual Studio 2022 or 2026 with the Desktop C++ workload (MSVC C++23), CMake 3.28 or newer,
# Python Launcher (py) on PATH. Run it by double-clicking "Build Frontborne.cmd".
# Windows PowerShell 5.1 compatible. The build output goes to bin\ beside this script.
#
# First run calls Get-Source.ps1: it downloads the pinned OpenSF base commit and applies the
# Frontborne fork layer (fork\patches). No Team Vanilla account is needed.

$ErrorActionPreference = 'Stop'

$Root = $PSScriptRoot
Set-Location -LiteralPath $Root

function Stop-Build([string]$Message) {
    Write-Host ''
    Write-Host 'BUILD ERROR: ' $Message -ForegroundColor Red
    Write-Host ''
    exit 1
}

try {
    Write-Host 'Frontborne first build - offline dev profile' -ForegroundColor Cyan
    Write-Host "Game folder: $Root"
    Write-Host ''

    # 1. Tools.
    Write-Host '[1/4] Checking tools...'
    $cmake = Get-Command 'cmake' -ErrorAction SilentlyContinue
    if (-not $cmake) {
        throw 'cmake was not found on PATH. Install CMake 3.28 or newer from https://cmake.org/download/ and tick "Add CMake to the system PATH", then open a new window and run Build Frontborne.cmd again.'
    }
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
        throw 'Python 3 was not found on PATH (tried "py -3" and "python"). Install Python 3 from https://www.python.org/downloads/windows/, then open a new window and run Build Frontborne.cmd again.'
    }
    $cmakeLine = (& cmake --version | Select-Object -First 1)
    Write-Host $cmakeLine
    if ($cmakeLine -match 'cmake version ([0-9]+)\.([0-9]+)') {
        $cmVer = [int]$Matches[1] * 100 + [int]$Matches[2]
        if ($cmVer -lt 328) {
            throw "CMake 3.28 or newer is required (found: $cmakeLine). Install a newer CMake from https://cmake.org/download/ and open a new window."
        }
    }

    # 2. Pinned upstream source + Frontborne fork + vendor/. Get-Source.ps1 is idempotent: it
    # exits at once when the tree and its patch stamp are current, and re-applies the fork when
    # the patch set changed.
    $firstSetup = -not (Test-Path -LiteralPath (Join-Path $Root 'fork\.ready'))
    if ($firstSetup) {
        Write-Host '[2/4] Preparing the pinned OpenSF source tree and build dependencies (first run, one download)...'
    } else {
        Write-Host '[2/4] Checking the pinned OpenSF source tree and fork patches...'
    }
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'Get-Source.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Get-Source.ps1 failed. Read the message above (check the internet connection).' }

    # 3. Configure and build. Visual Studio 2022 (generator 17) and 2026 (generator 18) are both
    # found with vswhere; the cached generator is checked and a mismatched build folder removed.
    Write-Host ''
    $vswhere = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (-not (Test-Path -LiteralPath $vswhere)) {
        $vsCmd = Get-Command 'vswhere' -ErrorAction SilentlyContinue
        if ($vsCmd) { $vswhere = $vsCmd.Source }
    }
    $vsGen = $null
    $vsWhereShown = $null
    if (Test-Path -LiteralPath $vswhere) {
        $vsVer = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion 2>$null
        $vsWhereShown = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null
        $ver = if ($vsVer) { [string](@($vsVer)[0]).Trim() } else { '' }
        if ($ver -match '^18\.') { $vsGen = 'Visual Studio 18 2026' }
        elseif ($ver -match '^17\.') { $vsGen = 'Visual Studio 17 2022' }
    }
    if (-not $vsGen) {
        Write-Host 'vswhere found no Visual Studio with the C++ workload; trying the known generators.' -ForegroundColor Yellow
    } else {
        Write-Host "Visual Studio found: $vsGen ($([string](@($vsWhereShown)[0]).Trim()))"
    }
    $generators = @()
    if ($vsGen) { $generators += $vsGen }
    foreach ($g in @('Visual Studio 17 2022', 'Visual Studio 18 2026')) { if ($generators -notcontains $g) { $generators += $g } }
    $buildDir = Join-Path $Root 'build'
    $cache = Join-Path $buildDir 'CMakeCache.txt'
    $configured = $false
    foreach ($gen in $generators) {
        if (Test-Path -LiteralPath $cache) {
            $cachedGen = (Select-String -LiteralPath $cache -Pattern '^CMAKE_GENERATOR:INTERNAL=(.+)$' | Select-Object -First 1)
            if ($cachedGen -and ($cachedGen.Matches[0].Groups[1].Value.Trim() -ne $gen)) {
                Write-Host "Removing build folder: cached generator '$($cachedGen.Matches[0].Groups[1].Value.Trim())' does not match '$gen'."
                Remove-Item -LiteralPath $buildDir -Recurse -Force
            }
        }
        Write-Host "[3/4] Configuring with $gen (x64, Release)..."
        & cmake -S $Root -B $buildDir -G $gen -A x64 -DFRONTBORNE_DEV_BYPASS=ON
        if ($LASTEXITCODE -eq 0) { $configured = $true; $vsGen = $gen; break }
        Write-Host "CMake configure with $gen did not work; trying the next Visual Studio generator..." -ForegroundColor Yellow
        if (Test-Path -LiteralPath $buildDir) { Remove-Item -LiteralPath $buildDir -Recurse -Force }
    }
    if (-not $configured) {
        throw 'CMake configure failed. Install Visual Studio 2022 or 2026 with the "Desktop development with C++" workload (MSVC C++23 tools, Windows SDK 10.0.26100.0). See game\README.md for the full list.'
    }

    Write-Host 'Building Frontborne.exe...'
    & cmake --build (Join-Path $Root 'build') --config Release --target Frontborne
    if ($LASTEXITCODE -ne 0) { throw 'The game build failed. Read the first error above.' }

    Write-Host 'Building FrontborneServer.exe (dedicated server)...'
    & cmake --build (Join-Path $Root 'build') --config Release --target FrontborneServer
    if ($LASTEXITCODE -ne 0) { throw 'The dedicated server build failed. Read the first error above.' }

    $Exe = Join-Path $Root 'bin\Frontborne.exe'
    $ServerExe = Join-Path $Root 'bin\FrontborneServer.exe'
    if (-not (Test-Path -LiteralPath $Exe)) { throw 'The build finished but bin\Frontborne.exe was not found.' }
    if (-not (Test-Path -LiteralPath $ServerExe)) { throw 'The build finished but bin\FrontborneServer.exe was not found.' }

    # 4. Game data: use the data the play kit already put on this PC.
    Write-Host ''
    Write-Host '[4/4] Checking the Soldier Front game data...'
    $Bin = Join-Path $Root 'bin'
    $BinData = Join-Path $Bin 'data'
    $PlayData = Join-Path (Split-Path -Parent $Root) 'play-soldier-front\data'
    if (Test-Path -LiteralPath (Join-Path $BinData 'weapon')) {
        Write-Host 'Game data found in bin\data.'
    } elseif (Test-Path -LiteralPath (Join-Path $PlayData 'weapon')) {
        New-Item -ItemType Junction -Path $BinData -Target $PlayData | Out-Null
        Write-Host 'Linked bin\data to play-soldier-front\data (no second copy, saves disk space).'
    } else {
        Write-Host 'WARNING: game data was not found.' -ForegroundColor Yellow
        Write-Host 'Run play-soldier-front\Play Soldier Front.cmd once to download the data (about 1.3 GB),'
        Write-Host 'then run Build Frontborne.cmd again, or copy the data folder to bin\data yourself.'
    }

    # Optional content packs (maps, pack guns, soldier looks) go into the same data folder.
    # A failed or skipped pack never hides the build result.
    if (Test-Path -LiteralPath (Join-Path $BinData 'weapon')) {
        Write-Host ''
        Write-Host 'Installing optional content packs (maps, guns, soldier looks)...'
        $installFailed = $false
        try {
            $installScript = Join-Path $Root 'tools\install_all.py'
            if ($pyArgs.Count -gt 0) { & $pyExe @pyArgs $installScript }
            else { & $pyExe $installScript }
            if ($LASTEXITCODE -ne 0) { $installFailed = $true }
        } catch {
            $installFailed = $true
            Write-Host ('install_all.py could not run: ' + $_.Exception.Message) -ForegroundColor Yellow
        }
        if ($installFailed) {
            Write-Host ''
            Write-Host 'WARNING: optional content install did not finish. The game build itself is OK.' -ForegroundColor Yellow
            Write-Host 'Run Build Frontborne.cmd again, or run from game\:  py -3 tools\install_all.py'
        } else {
            Write-Host 'Optional content packs are installed.'
        }
    }

    Write-Host ''
    Write-Host 'BUILD OK.' -ForegroundColor Green
    Write-Host 'Start the launcher with "Play Frontborne.cmd" in this folder.'
    Write-Host 'No online account or registration is needed for this first build.'
    exit 0
} catch {
    Stop-Build $_.Exception.Message
}
