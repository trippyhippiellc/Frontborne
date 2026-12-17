# Frontborne

An original, modern, stylized tactical multiplayer FPS inspired by the early Soldier Front
(Special Force 1) era. Fresh C++20 project: SDL3 + OpenGL 3.3 client, authoritative UDP server.

## Status

Foundation build (v0.1): one original blockout map ("Relay"), one weapon (the fictional
VK-7 carbine), up to 8 players, free-for-all. Players can join, move, jump, shoot, hit
and kill each other, reload, die and respawn. Built and tested headlessly on Linux.
The Windows client build and the 3D rendering are **not yet verified on Windows or on a
real GPU** — see [docs/FOUNDATION.md](docs/FOUNDATION.md).

## Quick start (Windows, CMake + MSVC or MinGW)

Requirements: Windows 10/11 64-bit, Visual Studio 2022 (17.8+) with "Desktop development
with C++" or the VS 2022 Build Tools, CMake 3.20+. Internet access once, so CMake can
download SDL3 3.4.22 (or pass `-DSDL3_DIR=...` / `-DFRONTBORNE_SDL3_SOURCE=...`).

```bat
cmake -S . -B build
cmake --build build --config Release
```

Run four terminals (or two PCs):

```bat
build\Release\frontborne-server.exe
build\Release\frontborne-client.exe --name Rook
build\Release\frontborne-client.exe --name Vale
build\Release\frontborne-bot.exe --name Drone
```

A second PC connects with `--host <server-ip>` (UDP port 7777 by default; allow the
server through Windows Firewall on private networks).

Controls: `WASD` move, mouse look, `Space` jump, `Shift` walk, `LMB` fire, `R` reload,
`Esc` quit. Full instructions: [docs/FOUNDATION.md](docs/FOUNDATION.md).

## Documents

- [docs/FOUNDATION.md](docs/FOUNDATION.md) — foundation build: requirements, build, run, rules, limits
- [docs/RESEARCH.md](docs/RESEARCH.md) — research report (Phase 1-5)
- [docs/BUILD_AND_TEST_LOG.md](docs/BUILD_AND_TEST_LOG.md) — commands and test results
- [docs/evidence/](docs/evidence/) — raw logs

No third-party community source is included in this repository. No GitHub Actions, no paid
services, no API keys.
