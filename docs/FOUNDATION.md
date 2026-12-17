# Frontborne Foundation (v0.1) — Build, Run, Limits

This is the first playable foundation. It is small on purpose: one original map, one
weapon, free-for-all, up to 8 players. It is our own code (C++20, SDL3, OpenGL 3.3,
custom UDP protocol). No OpenSF code, art, maps, UI or names are used.

## 1. What is in this build

| Part | Where | Notes |
|---|---|---|
| Shared rules | `src/common/` | math, map "Relay", AABB collision, movement, hit detection, wire protocol, UDP socket + reliability layer |
| Server | `src/server/` | authoritative, 60 Hz ticks, 30 Hz snapshots, validates movement, fire rate, ammo, hits, kills, respawn |
| Client | `src/client/` | SDL3 window + OpenGL 3.3 core renderer (colored boxes, 5x7 bitmap HUD font), own-movement prediction, remote player interpolation |
| Headless bot | `src/bot/` | joins as a normal client, walks and fires at players it sees |
| Tests | `tests/` | `test_core` (unit) and `test_match` (two real UDP clients + real server) |

### Gameplay rules

- Map **Relay**: 40 m x 40 m walled arena. Original blockout: a central crate stack, four
  pillars, two low walls, four corner crates, and a raised 1.2 m platform with three steps.
  Eight spawn points.
- Players: 1.8 m tall box body (0.7 m wide), eye height 1.62 m, 100 health.
- Movement: run 5.6 m/s, walk 2.8 m/s (`Shift`), jump 6.6 m/s (~1.09 m apex), gravity
  20 m/s^2, step-up 0.35 m (walks up the steps), no crouch yet.
- Weapon **VK-7** (fictional carbine): hitscan, 600 RPM (0.1 s between shots), 30-round
  magazine, 90 reserve, 2.0 s reload, 25 damage body, 50 damage head (top 0.35 m of the
  body box). No spread or recoil yet.
- Death and respawn: 3 s after death, at the next free spawn point, full health and ammo.
- Mode: free-for-all, score = kills. No rounds, timer or teams yet.

### Network

- UDP, port 7777 by default (server `--port N`).
- Packet header: magic `FBRN`, version, packet sequence, ack + 32 ack bits.
- Unreliable frames: `Hello` (repeated until `Welcome`), `Input` (60 Hz latest state),
  `Snapshot` (30 Hz full state).
- Reliable frames (resent every 100 ms until acked, deduplicated): `Welcome`,
  `Fire`, `Reload`, and all `Event`s (Joined, Left, Hit, Kill, Shot, Respawn).
- The server is authoritative: it runs the shared movement code with its own tick, checks
  fire rate, magazine, reload time and line of sight (map boxes block shots), applies damage.
  The client predicts its own movement with the same shared code and snaps to the server
  position when the error is above 0.75 m.

## 2. Requirements (Windows PC)

Tested toolchain **in this workspace**: Linux (Ubuntu 24.04), GCC 13.3.0, CMake 4.5.1,
SDL3 3.4.22 source built as a static library, headless SDL build (no windowing) — the
client compiles and links, but **cannot open a window here**.

Not tested on Windows. The intended Windows setup:

- Windows 10 or 11, 64-bit.
- **Visual Studio 2022, version 17.8 or newer** (Community, Professional, Enterprise) with
  the **"Desktop development with C++"** workload, or the standalone **Visual Studio 2022
  Build Tools** with the same workload. This gives MSVC v143, a Windows 10/11 SDK, and
  CMake 3.26+ (bundled). Older VS 2019 16.11 is not tested; C++20 is required.
- Or **MinGW-w64** (for example MSYS2 `mingw-w64-x86_64-gcc` 13 or newer) plus CMake 3.20+
  and `mingw-w64-x86_64-make` or Ninja. MinGW builds may need `libwinpthread-1.dll` next
  to the executables (or add `-static` to the link flags).
- Internet access at configure time for the SDL3 3.4.22 source tarball (about 15 MB),
  unless you point CMake at an existing SDL3:
  - `-DSDL3_DIR=<path to SDL3 CMake config>` (an installed SDL3), or
  - `-DFRONTBORNE_SDL3_SOURCE=<path to SDL3 source tree>` (offline source build).
- SDL3 is linked **statically** by default, so no SDL3.dll is needed next to the exe.
- Graphics: OpenGL 3.3 core. The target PC (GTX 1650 Super) is far above what this
  blockout renderer needs; the renderer draws a few hundred colored boxes with one shader.

## 3. Build

From the repository root in a "x64 Native Tools Command Prompt for VS 2022":

```bat
cmake -S . -B build
cmake --build build --config Release
```

Outputs (MSVC, multi-config generator):

```
build\Release\frontborne-server.exe
build\Release\frontborne-client.exe
build\Release\frontborne-bot.exe
build\Release\frontborne_test_core.exe
build\Release\frontborne_test_match.exe
```

MinGW (Git Bash, MSYS2 MinGW64 shell or cmd):

```bat
cmake -S . -B build -G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
```

Outputs go to `build\*.exe`.

Options:
- `-DFRONTBORNE_BUILD_CLIENT=OFF` — skip the SDL3 client (server, bot, tests only; no SDL3 needed).
- `-DFRONTBORNE_BUILD_TESTS=OFF` — skip the tests.

### Tests

```bat
cd build
ctest -C Release --output-on-failure
```

(or run `frontborne_test_core.exe` and `frontborne_test_match.exe` directly; the match test
uses UDP port 39555 on localhost and takes about 11 seconds).

## 4. Run and try it

1. Start the server: `build\Release\frontborne-server.exe` (prints `listening on UDP port 7777`).
   Allow it through Windows Firewall on private networks when Windows asks.
2. Start the client: `build\Release\frontborne-client.exe --name Rook`.
3. Add a second player:
   - on the same PC: `build\Release\frontborne-client.exe --name Vale` (but only one window
     has mouse capture at a time), or
   - a bot: `build\Release\frontborne-bot.exe --name Drone`, or
   - a second PC on the LAN: `frontborne-client.exe --host <server-ip> --name Vale`.
4. The client connects on its own (text `CONNECTING TO ...` changes to the 3D view).
   Click the window to capture the mouse. `Esc` quits.

Client options: `--host H` (default 127.0.0.1), `--port N` (default 7777), `--name NAME`
(default Player), `--width W --height H` (default 1280x720).
Server options: `--port N`, `--max-players N` (1..8). All programs accept `--help`.

Controls:

| Input | Action |
|---|---|
| `W` `A` `S` `D` | move |
| Mouse | look |
| `Space` | jump |
| `Shift` | walk |
| Left mouse | fire (hold for automatic) |
| `R` | reload |
| `Esc` | quit |

HUD: health bar and `HP` (bottom left), ammo `30 / 90` and weapon name (bottom right),
score (top right), kill feed (top left), crosshair (turns red on a hit), `ELIMINATED` +
respawn timer when dead, `RELOADING` during a reload.

Note: the bot is a simple target drone. It walks, turns toward the nearest player and
fires when roughly aimed. It does not path around cover.

## 5. What was verified here, and what was not

Verified on Linux in this workspace (see `docs/BUILD_AND_TEST_LOG.md` and `docs/evidence/foundation-*`):

- Full CMake configure and build of all five targets, with SDL3 3.4.22 built from source
  and linked statically into `frontborne-client`. No compiler warnings with `-Wall -Wextra`.
- `frontborne_test_core`: 40 checks pass (protocol round-trips, reliability layer with
  simulated loss/duplicates/resend, ray casts, movement speeds, jump apex, wall stop, steps).
- `frontborne_test_match`: 22 checks pass over real UDP sockets on localhost: two clients
  join, see each other, one moves, shoots, hits (25 damage), reloads, kills (4 hits), gets
  the kill and score, the victim respawns after 3 s with full ammo.
- Live run: server + two bot clients joined and ran for 9 seconds without errors.

**Not verified here** (no Windows, no GPU, no display, no SDL windowing in this build):

- The MSVC and MinGW builds on Windows.
- The SDL3 window, OpenGL context creation, shader compilation and every pixel of the
  3D rendering and HUD. Here the client exits at `SDL_Init` with `No available video device`.
- Actual mouse capture, frame rate, input feel, and prediction under real latency.
- LAN play through Windows Firewall.

The first run on the owner's PC is the first real test of the client window and renderer.
If the shader or context fails, the client prints the reason before exiting.

## 6. Known limits / next steps

- No crouch, no weapon switching, no recoil/spread, no footstep audio.
- No round timer, teams, modes, lobby, accounts, persistence or anti-cheat beyond
  server-side validation of movement input (no speed/teleport checks yet).
- Rendering is colored boxes only (no textures, models, animations, music, menus).
- Remote player positions are interpolated 80 ms in the past; a very lossy link will show
  small snaps.
