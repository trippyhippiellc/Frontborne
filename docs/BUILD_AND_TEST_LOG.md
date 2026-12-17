# Build and Test Log — Round 1 (2026-12-17)

All commands were run in `/workspace/chats/4011b9aa2d635502b131049a`.
Raw outputs are in `docs/evidence/`. The community repos were cloned into `_research/`
(git-ignored, never committed).

## 1. Environment

| Tool | Version / status |
|---|---|
| OS | Ubuntu 24.04.5 LTS, 2 vCPU, 3 GB RAM, no GPU |
| g++ | 13.3.0 |
| make | 4.3 |
| CMake | not installed → installed 4.5.1 with `pip install --user --break-system-packages cmake` |
| Zig | not installed → downloaded 0.15.2 tarball to `/tmp/zig/zig-x86_64-linux-0.15.2` |
| MSVC / Windows SDK / Wine / Android SDK | not available |
| Python | 3.12.3 |

## 2. Clones

```
git clone https://github.com/TsyVM/OpenSF-Client.git   # 182 MB, 488 files, 3 commits
git clone https://github.com/TsyVM/OpenSF-Server.git   # 5.8 MB, 188 files, 3 commits
git clone https://github.com/TsyVM/SF-MapEditor.git    # 3.3 MB, 45 files, 1 commit
```

HEADs:
- OpenSF-Client `9c3c278dea08123c8a09a86f727b7e836c855f57`
- OpenSF-Server `c25e19dfff2d4d9532c697bff66e7f1c137628d3`
- SF-MapEditor `b6a03ccf49a34a7528a483cff1d29db2b2cf28891`

License check (GitHub API `GET /repos/TsyVM/<repo>`): `license: null` for all three.
No `LICENSE`/`COPYING` file at the root of any repo.

`diff -rq OpenSF-Client/Shared OpenSF-Server/Shared` → no differences.
`diff -rq OpenSF-Client/Server/Source OpenSF-Server/Server/Source` → no differences.
`diff -rq OpenSF-Client/vendor/SFSDK OpenSF-Server/vendor/SFSDK` → no differences.

## 3. OpenSF-Server — CMake + g++ (expected failure)

```
cmake -S _research/OpenSF-Server -B /tmp/build-server-cmake -G "Unix Makefiles"
cmake --build /tmp/build-server-cmake -j2
```

- Configure: exit 0 (`docs/evidence/server-cmake-configure.log`).
- Build: exit 2 (`docs/evidence/server-cmake-build.log`):
  `c++: fatal error: cannot specify '-o' with '-c', '-S' or '-E' with multiple files`
  Cause: `CMakeLists.txt:30` passes MSVC flags (`/W4 /wd4100 ... /MP /utf-8`) to g++.
  Not fixed: the CMake build is MSVC-only by design; the documented Linux path is Zig.

## 4. OpenSF-Server — Linux build with Zig 0.15.2 (success)

```
cd _research/OpenSF-Server
python3 Tools/build_linux.py --zig /tmp/zig/zig-x86_64-linux-0.15.2 --arch x86_64 \
        --out <workspace>/logs/build/linux-out
```

Result (`docs/evidence/server-zig-linux-build.log`):

```
x86_64: 73 of 73 files compile for Linux
  .../logs/build/linux-out/LegacySFServer  (2.9 MB)
  .../logs/build/linux-out/lsfpack  (2.0 MB)
EXIT=0
```

No source changes were made. Build took about 3 minutes on 2 cores.

## 5. OpenSF-Server — runtime checks

Working directory for outputs: `logs/runtime/` (git-ignored).

| Command | Exit | Result |
|---|---|---|
| `LegacySFServer --help` | 0 | Prints usage (`--register`, `--key`, `--check`, `--firewall`, `--defaults`) |
| `LegacySFServer --defaults` | 0 | Writes `server.cfg`, `channels.cfg`, `staff.cfg`, `shop.cfg` and folders `accounts/ packs/ recordings/ logs/ weapons/ maps/ chars/` |
| `LegacySFServer --dir <fresh> --check` | 1 | Generates `server.key` (Ed25519), refuses: "server.cfg has no server_id" (`docs/evidence/server-check-no-server-id.log`) |
| `LegacySFServer --dir <fresh with server_id=1> --check` | 1 | Refuses: "`data` is not a Soldier Front data folder: copy Soldier Front's data folder into this server's folder..." (`docs/evidence/server-check-no-data.log`) |
| `LegacySFServer --dir <fresh with server_id=1>` (normal run, 6 s timeout) | 1 | Same refusal; writes `logs/server-*.log`; no crash |
| `lsfpack --help` | 0 | Prints `build`, `check`, `list` usage |

Generated `channels.cfg` starts with `Training Room (ch 1)` (13 default channels).
Generated `shop.cfg` is 4,305 bytes (catalog + 12 capsules).
A full dedicated-server start was not possible: it needs a real `server_id` from TeamVanilla's
control panel and a Soldier Front `data/` folder.

## 6. OpenSF-Client — CMake + g++ (expected failure)

```
cmake -S _research/OpenSF-Client -B /tmp/build-client-cmake -G "Unix Makefiles"
```

Exit 1 (`docs/evidence/client-cmake-configure.log`):
`CMake Error at cmake/Client.cmake:3 (enable_language): No CMAKE_RC_COMPILER could be found.`
Even with a resource compiler, the target is MSVC + Win32 + D3D12/D3D11 + prebuilt MSVC
VanGUI libs. The client repo has no Linux build script; the server repo's
`Tools/build_linux.py --game` requires a sibling `Projects/VanGUI` source tree that is not in
either repo. Not built.

## 7. SF-MapEditor — CMake + g++ (expected failure)

```
cmake -S _research/SF-MapEditor -B /tmp/build-map-cmake -G "Unix Makefiles"
```

Exit 1 (`docs/evidence/mapeditor-cmake-configure.log`): no `CMAKE_RC_COMPILER`.
Additionally the repo has no `vendor/` directory (`CMakeLists.txt:19` needs `vendor/SFSDK`,
`:23` needs `vendor/VanGUI`) and no `tests/` (`sfme_selftest`). The prebuilt
`bin/SFMapEditor.exe` is a PE32+ x86-64 Windows GUI binary; not run (no Windows/Wine).

## 8. Independent diagnostic harness

Files: `tools/diag/main.cpp`, `tools/diag/run_diag.sh`.
It links the compiled `Shared/` + `vendor/SFSDK` objects from
`_research/OpenSF-Server/build-linux/x86_64` (excluding `Server/Source/*` and `main.cpp`)
with Zig 0.15.2 and runs 34 checks.

```
tools/diag/run_diag.sh
```

Final result: **34 passed, 0 failed** (`docs/evidence/diag-output.txt`).

Coverage and key numbers:

- Constants: protocol 25, build 1, port 27240, 16 players/room, 8 per team.
- Weapons: 82 total (29 rifle, 11 SMG, 10 sniper, 4 MG, 5 shotgun, 7 pistol, 11 melee,
  5 throwing), 4 issued, 15 scoped, 44 automatic; no duplicate ids/models; M4A1 id 10,
  damage 32, rpm 780, mag 30, speed 0.95; AWP scoped with double zoom.
- Forces: 12 (ARTC, Delta Force, ROKMC, KSF, SAS, GSG-9, GIGN, Spetsnaz, SRG, Force Recon,
  PSU, Mulan). Ranks: 75 (Private … General of the Army).
- Modes: 12, all with names/short names/flags.
- `sanitize(RoomSettings)`: 99 players → 16, goal 0 → 1, minutes 0 → 1, 200-char title → 32.
- Starter kit: M4A1, Glock23, M9, Knife, M67 Grenade, empty, empty.
- Protocol: Hello (14 bytes), ServerInfo (116 bytes), ChangeRoom with RoomSettings (43 bytes),
  Snapshot with 1 player (48 bytes) round-trip; truncated ServerInfo rejected.
- Ballistics: penetration M4A1 40 cm, MP5 24, AWP 60, M249 48, Colt45 20, M67 0;
  `wall_damage_scale(0,40)=1.0`, `(40,40)=0.4`; `ray_soldier` chest hit at t=280 cm, head hit
  at y=172, miss at y=300; `fall_damage(600,0)=40`, `(600,-50)=20`.
- CollisionMesh on a 2-triangle floor: ray hit fraction 0.500, box sweep hit, `settle_spawn`
  → y = 0.25 cm.
- Movement at 128 Hz: run 708.0 cm/s (2 s distance 1,389.7 cm, stays on floor); jump apex
  118.6 cm (theory 118.3), lands; crouch-jump apex 178.6 cm (+60.0); walk 389.4 cm/s;
  speed scale 0.95 → 672.6 cm/s.

Harness fixes made during the round (harness only, no community code changed):

1. `RoomSettings` has no `kId`; wrapped it in `proto::ChangeRoom` for the round-trip test.
2. `PlayerSnap` uses `position`, not `origin`.
3. `ray_soldier` returns the chest entry face (280 cm), not the soldier's centre (300 cm);
   expectation corrected and head/miss checks added.
4. Grenades (smoke, flashbang) legitimately have damage 0; the damage check now excludes
   grenades.
5. The first movement test started the hull exactly touching the floor (`y = 0`), which is not
   a valid spawn; the harness now uses `settle_spawn()` like the server does. With a valid
   spawn all movement checks pass.

## 9. Repository changes in this round

| File | Change |
|---|---|
| `docs/RESEARCH.md` | New: full research report |
| `docs/BUILD_AND_TEST_LOG.md` | New: this log |
| `docs/evidence/*` | New: raw build/test logs |
| `tools/diag/main.cpp`, `tools/diag/run_diag.sh` | New: diagnostic harness |
| `README.md` | New: short project pointer |
| `.gitignore` | New: ignores `_research/`, `logs/`, build output |

No commits were pushed. No GitHub Actions were added. No paid services were used.

---

# Round 2 — Foundation (2026-12-17)

All commands were run in `/workspace/chats/4011b9aa2d635502b131049a` on the same Ubuntu 24.04
VM (2 vCPU, 3 GB RAM, no GPU, no display, no Windows, no Wine). Raw logs:
`docs/evidence/foundation-*`.

## 1. What was added

| Path | Content |
|---|---|
| `CMakeLists.txt` | C++20 project: `frontborne_common`, `frontborne_server`, `frontborne-server`, `frontborne-client`, `frontborne-bot`, `frontborne_test_core`, `frontborne_test_match`; SDL3 3.4.22 fetched from GitHub or given with `-DSDL3_DIR` / `-DFRONTBORNE_SDL3_SOURCE` |
| `src/common/` | math, original map "Relay", AABB collision, movement, hit detection, wire protocol, UDP socket + reliability layer |
| `src/server/` | authoritative server (60 Hz ticks, 30 Hz snapshots) |
| `src/client/` | SDL3 + OpenGL 3.3 client: renderer (boxes + 5x7 font), GL loader, network client, prediction, HUD |
| `src/bot/` | headless bot client |
| `tests/test_core.cpp` | unit tests |
| `tests/test_match.cpp` | two real UDP clients + real server thread on localhost |
| `docs/FOUNDATION.md` | requirements, build, run, rules, limits |
| `README.md` | updated project entry point |

No OpenSF code, art, maps, UI or names were used. No GitHub Actions were added.

## 2. SDL3 source

SDL3 3.4.22 (`https://github.com/libsdl-org/SDL/releases/download/release-3.4.22/SDL3-3.4.22.tar.gz`)
was downloaded to `/tmp/sdl3` (15.7 MB) and built from source inside the CMake build as a
static library. For this headless machine `-DFRONTBORNE_SDL_HEADLESS=ON` was used, which sets
SDL's `SDL_UNIX_CONSOLE_BUILD=ON` (no X11/Wayland drivers). On a normal Windows PC this
option is not needed and must stay OFF.

## 3. Configure and build (Linux, GCC 13.3.0, CMake 4.5.1)

```
cmake -S . -B build -DFRONTBORNE_SDL3_SOURCE=/tmp/sdl3/SDL3-3.4.22 -DFRONTBORNE_SDL_HEADLESS=ON
cmake --build build -j2 --clean-first
```

- Configure: exit 0 (`docs/evidence/foundation-cmake-configure.log`).
- Clean build: exit 0, SDL3-static plus all Frontborne targets, **0 warnings** (`docs/evidence/foundation-cmake-build.log`).
- Outputs: `build/frontborne-server` (114 KB), `build/frontborne-bot` (71 KB),
  `build/frontborne-client` (3.9 MB, includes static SDL3).
- Earlier incremental iterations hit three compile errors (missing typedef usings in
  `renderer.hpp`, a swapped argument in a HUD text call); all were fixed and the clean build
  above is after the fixes. One later change (aim sent with the fire message) was rebuilt
  incrementally with 0 warnings and all tests re-run.

## 4. Unit tests — `frontborne_test_core`

```
./build/frontborne_test_core
```

Result: **40 passed, 0 failed** (`docs/evidence/foundation-test-core.txt`).

Coverage: protocol round-trips (Hello, Welcome, InputMsg, Snapshot with 2 players, Event),
rejection of truncated/short messages; PeerLink reliable delivery, duplicate suppression,
header-only ack, no resend before 100 ms, resend after 100 ms, dedupe of resent frame, bad
magic rejected; map ray casts (floor t=2, central stack t=13.5, far wall t=35, pass over 4 m
walls); player hit boxes (body t=4.65, head zone, miss above/side, wall blocks shot);
movement at 60 Hz: run 5.60 m/s, 2 s distance ~11.2 m, walk 2.80 m/s, diagonal <= run speed,
jump apex 1.034 m (theory 1.089 m) and lands, wall stop at z=19.650, steps up to the 1.2 m
platform, all 8 spawns free and on the floor.

## 5. Integration test — `frontborne_test_match`

```
./build/frontborne_test_match
```

Result: **22 passed, 0 failed**, about 10-11 s (`docs/evidence/foundation-test-match.txt`).

Starts the server in a thread on UDP port 39555, opens two real UDP clients (Alpha, Bravo):

- both connect, receive ids 1 and 2, see each other's names, spawn alive with 100 HP and 30 rounds;
- Alpha walks forward 1 s, strafes right 2 s: server moves it to (11.33, 0.00, 10.12); Bravo stays at spawn and sees the movement;
- Alpha fires once into the air: shots=1, ammo=29; reload starts (flag set, 2.1 s); reload finishes: ammo=30, reserve=89;
- Alpha aims at Bravo from the live snapshot positions (yaw -156.45, pitch -1.25, 28.5 m, clear line) and fires: Hit event 25 damage, 75 HP left, received by both clients;
- three more body hits: Kill event on both clients, Bravo dead, Alpha score 1, server hits=4, kills=1, ammo=26;
- Bravo respawns after 3 s at (16, 0, 0) with 30/90, Respawn event delivered.

Also run through CTest: `ctest` -> 2/2 passed (`docs/evidence/foundation-ctest.txt`).

## 6. Live run — server + two bots

```
./build/frontborne-server --port 39003
./build/frontborne-bot --port 39003 --name Rook --seconds 10
./build/frontborne-bot --port 39003 --name Vale --seconds 10
```

Server logged both joins (2 in game), bots ran 10 s with no errors and no timeouts
(`docs/evidence/foundation-live-run.txt`). No kills happened in 10 s: the bots walk a fixed
pattern from their spawns and cover blocks their line of fire. The bot is a simple target
drone, not a pathfinder.

CLI checks: `frontborne-server --help`, `frontborne-client --help`, `frontborne-bot --help`
all print usage and exit 0.

## 7. What could NOT be tested here

- `frontborne-client` compiles and links against SDL3 (static) and OpenGL 3.3 code paths,
  but on this VM it exits at `SDL_Init failed: No available video device`
  (`docs/evidence/foundation-client-headless.txt`). **No window was opened, no OpenGL
  context was created, no shader was compiled, nothing was rendered.** The renderer, HUD,
  font, mouse capture, view model and prediction feel are unverified.
- No Windows build was run: MSVC and MinGW are not available in this VM. `docs/FOUNDATION.md`
  gives the intended commands (VS 2022 17.8+ or MinGW-w64, CMake 3.20+).
- No LAN test through Windows Firewall; no test with >2 players; no long soak test.

## 8. Known limits of this foundation

- Free-for-all only, no teams/rounds/timer/lobby/accounts; one weapon; no crouch, recoil,
  spread, sounds, textures, models or menus.
- Server validates fire rate, ammo, reload, range and walls, but does not yet limit
  movement speed per client (it simulates every received input state at its own 60 Hz).
- Remote player interpolation and prediction snap threshold (0.75 m) are untested under real latency.
