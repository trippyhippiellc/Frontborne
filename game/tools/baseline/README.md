# Phase 1 baseline tools

Two real protocol clients (`protocol_harness.cpp`) connect to a real `FrontborneServer`, using
the game's own networking and protocol code. The harness checks: connect, dev-ticket sign-in,
channel join, room create, room join, ready, match start, map load, spawn, movement, shooting,
death, respawn, empty-magazine rejection, reload and leaving the room.

## Linux (tested)

From a prepared game tree (after the Get-Source steps):

```bash
FB_DATA=/path/to/synthetic-or-real-data bash tools/baseline/build_and_run_linux.sh
```

The script compiles the real server core and the harness with `g++`, starts
`FrontborneServer --offline` on UDP 27240 in a temporary folder and runs the harness. It prints
one PASS/FAIL line per check and exits 0 only when every check passes. If `FB_DATA` has no
`area/area_900.sff`, it runs `tools/mapgen.py --all --install` first.

## Windows (not run by the Linux pass)

Build the game once as usual (`Build Frontborne.cmd`), then from `game\`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\baseline\run_baseline_windows.ps1
```

The script configures CMake with `-DFRONTBORNE_BASELINE_HARNESS=ON`, builds
`bin\FrontborneBaselineHarness.exe`, starts `bin\FrontborneServer.exe --offline` in a temporary
folder with `data` linked to `bin\data`, runs the harness and prints its result. The harness
uses the built game data (real maps) on Windows. If a port is busy, pass `-Port`.

The harness runs two dev profiles (`frontborne-dev:Alpha` and `frontborne-dev:Bravo`) and plays
Single Battle (solo, respawns) on brickyard in Free Channel 10.
