# Agent 1 handoff: core engine, build system and performance

Start: `main` at `f97ffe0253d8ef24265c70c5061e26bc773ac7dc` (December 23, 2026).
Owner: Agent 1 (core engine, build system, performance). Only Agent 1 writes this file.

Cloud workspace is Linux (Ubuntu 24.04, g++ 13.3, Python 3.12, no Windows, no MSVC, no
PowerShell, no GPU). **No Windows build was run here. No game, server or hardware performance
number was measured here.** Everything marked IMPLEMENTED or STATICALLY VERIFIED below was
reviewed or run only in the ways stated.

## What changed in this workstream

| Path | Change |
|---|---|
| `game/fork/Apply-Fork.py` | Idempotent re-runs: `fork/.applied` manifest (patch stamp, applied patch names, target file SHA-256). A file whose hash still matches the last successful run skips its already-applied patches, including fork-layer files that Get-Source does not reset (launcher, fork self-tests). Also lets Get-Source re-run cleanly after a patch set change. |
| `game/Get-Source.ps1` | `.ready` now stores a SHA-256 stamp of the whole patch set, so a new or changed patch makes the next build re-copy the base and re-apply the fork. Pinned archive is checked against SHA-256 `82bee671...37124` (retry then clear error). Keeps `fork/.applied` across setup so Apply-Fork can skip unchanged fork-layer files. |
| `game/Build-Frontborne.ps1` | Checks CMake >= 3.28 (not just presence). Always calls `Get-Source.ps1` (it exits at once when the tree and stamp are current) so patch changes reach an existing tree. |
| `game/tools/baseline/run_baseline_windows.ps1` | Quotes the `--dir` argument for paths with spaces (`Start-Process -ArgumentList` in PowerShell 5.1 does not quote them). Uses `& cmd /c rmdir` for the junction. |
| `game/tools/reconstruct/reconstruct_source.py` | Linux equivalent of the Get-Source.ps1 copy/join steps plus Apply-Fork.py; no audio generators run (optional `--audio`). Used to prove reconstruction here. |
| `game/Shared/Game/PerfBudget.hpp` | Adds `lsf::perf::Telemetry` (2048-frame ring, no heap) and `lsf::perf::telemetry()`: average FPS, 1% low FPS, p50/p95/p99 frame time, CPU frame time, simulation time, network processing time, loading time, working set. Existing `Overlay` and text caches unchanged. |
| `game/fork/patches/2600-Client_Source_Game_App.cpp.patch` | `App::frame()` timings for CPU/net/sim/load, feeds `telemetry()`, writes one CSV row per second while `FRONTBORNE_PERF_LOG` names a file. |
| `game/fork/patches/2601-Client_Source_Game_World_Hud.cpp.patch` | F7 overlay gets two more lines: 1% low, p50/p95/p99, CPU/sim/net/mem/load. Card height 56 -> 88 stage-scaled pixels. |
| `game/fork/patches/2602-cmake_Shaders.cmake.patch` | `VERBATIM` on the shader-generation custom command (paths with spaces). |
| `game/fork/patches/2603-cmake_Client.cmake.patch` | `VERBATIM` on the ANGLE packres custom command (paths with spaces). |
| `game/fork/patches/2604-Shared_Engine_Core_Time.hpp.patch` | Adds `eng::time::FixedStep`: deadline-based fixed-step scheduler, late steps dropped (never a catch-up burst). |
| `game/fork/patches/2605-Server_Source_Server.cpp.patch` | Dedicated server tick thread uses `FixedStep(1/120)` instead of `sleep_precise(1/120)` after each tick. |
| `game/tools/perf/telemetry_selftest.cpp` | Headless checks for Telemetry (26 checks). |
| `game/tools/perf/fixed_step_selftest.cpp` | Headless checks for FixedStep (7 checks, needs prepared tree). |
| `game/tools/perf/summarize_perf_csv.py` | Reads the benchmark CSV, drops warmup, prints steady-state summary (text or JSON). |
| `game/tools/perf/run_benchmark_windows.ps1` | Repeatable Windows benchmark run (`--offline --map ... --size 1920x1080`) + CSV summary. |
| `game/docs/PERF_BENCHMARK.md` | Fields, CSV format, F7 overlay, benchmark procedure, target-PC acceptance targets. |
| `game/.gitignore` | Ignores `/fork/.applied` and `/perf-out/`. |

Patch numbers used: 2600-2605 (mine). No other agent's patches, `game/service/`, `game/devconsole/`,
weapon/gameplay data, Session/Match/protocol or creative assets were touched.

## Audit table

Statuses use the owner's list only.

### 1. Source reconstruction

| Item | Status | Evidence |
|---|---|---|
| Apply-Fork.py rebuilds from clean upstream 9c3c278 with every patch in order | STATICALLY VERIFIED | Linux run on a clean staging tree built from tracked fork layer + pinned archive: `Fork applied (532 files written, 1 already applied)`, exit 0; Home.cpp present. Patch 2234 (`fork/transitions/Transitions.cpp`) is already present in the tracked file and reports already applied (harmless). |
| Apply-Fork.py idempotent re-run (same patch set) | STATICALLY VERIFIED | Second run: `Fork applied (0 files written, 533 already applied)`, exit 0. Before the fix, a direct second run failed at patch 0004 (context moved by later patches). |
| Get-Source-style re-run after base re-copy (patch set changed) | STATICALLY VERIFIED | Simulated on Linux: re-copied 252 upstream files, re-joined Home/Servers, kept fork-layer files, ran Apply-Fork: `527 files written, 6 already applied`, exit 0; output identical to clean reconstruction on all 9 sampled files (App.cpp, Hud.cpp, Shaders.cmake, Client.cmake, Time.hpp, Server.cpp, fork/ui_layout_selftest.cpp, launcher, Home.cpp). |
| Patch ordering / gaps / duplicate numbers | STATICALLY VERIFIED | 533 patches; sorted name order per target is numeric order; duplicate numbers are intentional suffix variants (`0088a-c`, `0100a-j`, `0141a-f`, `0144a-e`, `2066b`). One name/target mismatch: `1300-Fix_shader_style_look_part_class.patch` targets `Client/Source/Shaders/world.hlsl` (name only). No fix needed. |
| Permanent changes survive fresh reconstruction | STATICALLY VERIFIED | Clean reconstruction includes patches 2600-2605; all 6 changed files match the intended content byte for byte. |
| Get-Source.ps1 actually executed | BLOCKED | No PowerShell/Windows here; reviewed only. The stamp/SHA logic was not executed. |
| Patch application with Windows PowerShell + archive extraction (`tar.exe`) | BLOCKED | Windows only. |
| README patch count is stale ("516") | PARTIALLY IMPLEMENTED | Count grew to 533; `game/README.md` was not edited (outside my file list); noted for coordination. |

### 2. Build system

| Item | Status | Evidence |
|---|---|---|
| CMake configure, client + server targets, Linux CMake 4.5.1 | STATICALLY VERIFIED | `cmake -S <tree> -B <build> -DFRONTBORNE_DEV_BYPASS=ON` with `CMAKE_RC_COMPILER=/usr/bin/true` (GNU C++): `VanGUISDK: win-x64`, Configuring/Generating done, exit 0. Not an MSVC build. |
| CMake configure, server only (`LSF_BUILD_CLIENT=OFF`) | STATICALLY VERIFIED | Configuring/Generating done, `FrontborneServer` target generated, exit 0. |
| All `${LSF_ROOT}/...` source paths in CMake lists exist | STATICALLY VERIFIED | Script scan on prepared tree: 0 missing. |
| CMake custom commands quote paths with spaces | IMPLEMENTED | `VERBATIM` added to shader generation and ANGLE packing (patches 2602, 2603). Configure only; not built. |
| CMake >= 3.28 check in Build-Frontborne.ps1 | IMPLEMENTED | PS not executable here. |
| Patch-stamp auto re-setup on new patches | IMPLEMENTED | PS not executable here; Python-side behavior proven. |
| Pinned archive SHA-256 check | IMPLEMENTED | Hash computed from downloaded 9c3c278 archive (46,972,057 bytes). PS code not run. |
| `run_baseline_windows.ps1` path-with-spaces quoting | IMPLEMENTED | PS not executable here. |
| Visual Studio 2022/2026 detection (vswhere, generator fallback, generator cache reset) | STATICALLY VERIFIED | Reviewed: vswhere -> installationVersion 17.x/18.x -> generator, falls back to trying both, removes `build/` when cached generator differs. No defect found; not run. |
| Fresh folder / incremental build / Debug output path | STATICALLY VERIFIED | Reviewed: outputs go to `bin/` (Release/RelWithDebInfo) and `bin/Debug` (Debug); `Build-Frontborne.ps1` builds Release only and checks `bin\*.exe`. No defect found. |
| Windows MSVC build (client, dedicated server) | BLOCKED | No Windows/MSVC here. Not compiled. |
| Windows VS generator with `cmake/Sources.cmake` | BLOCKED | Only Linux GNU configure was run. |
| `game/CMakeLists.txt` tracked copy differs from reconstructed output (stale: missing baseline harness block) | PARTIALLY IMPLEMENTED | Tracked file is overwritten by Get-Source (upstream copy + patch 0001). Not edited to avoid a second source of truth; note only. |
| Windows case-insensitive folder merge (`Tools` vs `tools`, `Docs` vs `docs`) | STATICALLY VERIFIED | No filename collisions between upstream `Tools/` (packres, shaders_gen.py) and fork `tools/`; upstream `Docs/img` adds one image into `docs/img` if merged. No fix needed. |

### 3. Engine performance and stability

| Item | Status | Evidence |
|---|---|---|
| Telemetry module (FPS, 1% low, p50/p95/p99, CPU/sim/net/load/memory) | COMPILED | `tools/perf/telemetry_selftest`: 26 checks, 0 failed (g++ 13.3). Existing `fork/perf_selftest`: 244 checks, 0 failed; `perf_round2_selftest` on prepared tree: 12 checks, 0 failed. |
| Client wiring (App.cpp) and F7 overlay (Hud.cpp) | COMPILED | `g++ -std=c++23 -fsyntax-only` on prepared tree for App.cpp and Hud.cpp: exit 0, no diagnostics. MSVC compile and on-screen check not done. |
| Benchmark CSV log + summarizer | COMPILED | Summarizer tested on a synthetic 120-row CSV (steady rows 90, mean/min/percentiles as expected). CSV writer not run in the game. |
| Benchmark procedure and Windows script | IMPLEMENTED | Script not executed (no Windows). |
| Fixed-step server tick schedule (120 Hz deadline-based) | COMPILED | `fixed_step_selftest`: 7 checks, 0 failed; `Server/Source/Server.cpp` compiled to an object with g++ `-O1` on Linux. Real tick rate/jitter not measured. |
| Client fixed simulation timestep | COMPILED | Follow-up turn (patches 2606-2608): local movement and weapon timers run on `eng::time::FixedAccumulator` at 120 Hz (server tick). Headless `tools/perf/sim_step_selftest`: 29 checks, 0 failed; `GameWorld.cpp` g++ syntax-only exit 0. MSVC and in-game run not done. See "Follow-up turn" below. |
| Frame scheduling and pacing (client) | STATICALLY VERIFIED | Reviewed: `sleep_precise` uses a high-resolution waitable timer with 0.2 ms spin on Windows 10 1803+; frame limiter sleeps `budget - spent` after present, so period stays ~budget. No code change beyond telemetry. Not measured. |
| Input latency | NOT STARTED | Reviewed only: input is polled once per frame; `end_frame` runs after present. No instrumentation or change. |
| Threads / deadlocks / races | NOT STARTED | Not audited beyond the server tick thread. |
| Memory / VRAM growth, leaks, long-session degradation | PARTIALLY IMPLEMENTED | Working-set telemetry per second and `mem_mb_max` in the summary; `GpuProfiler` already tracks GPU memory in engine but is not logged. No leak audit or long run done. |
| Draw-call overhead, culling, loading stalls | NOT STARTED | Only map-load duration is now recorded (`loading_ms`). |
| Target hardware 60 FPS at 1080p (Ryzen 5 1500, GTX 1650 Super 4 GB) | BLOCKED | No GPU or Windows run. No numbers claimed. |

## 4. Provenance and licensing (facts only)

- **Upstream OpenSF-Client and OpenSF-Server have no license file.** GitHub API `license` is
  `null` for both `TsyVM/OpenSF-Client` (pinned `9c3c278dea08123c8a09a86f727b7e836c855f57`) and
  `TsyVM/OpenSF-Server` (`c25e19dfff2d4d9532c697bff66e7f1c137628d3`). The archive root has no
  `LICENSE`/`COPYING`. The upstream README credits TeamVanilla (2026) for "the game, the server,
  Team Vanilla's account service and the website". Under default copyright rules there is **no
  permission to redistribute the upstream OpenSF source or binaries** in an independent release
  until the upstream author grants a license. This blocks a cleanly distributable release of the
  fork as it stands; it is not a code defect.
- **This repository also has no root or `game/` LICENSE file.**
- **Third-party components fetched into `vendor/` by Get-Source.ps1** (from the pinned archive):
  - VanGUI: MIT (`vendor/VanGUI/LICENSE`, README credits it as TeamVanilla's UI library, MIT).
  - ANGLE: BSD 3-Clause (`vendor/ANGLE/LICENSE`).
  - DXC: University of Illinois/NCSA (`vendor/ShaderTools/LICENSE-DXC.txt`).
  - SPIRV-Cross: Apache 2.0 (`vendor/ShaderTools/LICENSE-SPIRV-Cross.txt`).
  - stb: public domain / MIT; minimp3: CC0 / MIT (per upstream README credits; no separate license file in `vendor/stb` or `vendor/minimp3`).
  - SFSDK (`vendor/SFSDK`) and Khronos headers (`vendor/Khronos`): no license file found in the
    downloaded tree. License terms are unstated in the pinned archive; confirm with upstream
    before any redistribution.
  - `Client/PC/legacysf.ico` and `Client/Content/fidelity/*` come from the upstream archive; they
    are content from the upstream project, not Frontborne-made.
- **Soldier Front game data (maps, weapons, sounds, UI art, `.sff` archives) is Dragonfly GF
  Co., Ltd. property** (Special Force / Soldier Front). It is not stored in this repository. The
  build reads the player's own installation (`play-soldier-front/data`, about 1.3 GB downloaded
  by Team Vanilla's play kit). Do not bundle it. `game/audio/*.wav` is generated by
  `tools/gen_audio.py` / `tools/audio_music.py` (deterministic scripts in this repo); not run here.
- Upstream commit pin: `game/fork/UPSTREAM.txt` matches `Get-Source.ps1` (`9c3c278...`), and the
  download SHA-256 is now checked.

## Coordination

- Other workstreams: at the time of writing no `game/docs/workstreams/AGENT2..5.md` files or
  `main` commits from them were present on `main` (head still `f97ffe0`). Re-check before merge.
- **Server.cpp patch 2605** touches `Server::start_thread` only (tick loop). Agent 3 owns
  multiplayer/server: if a Session/Match/Server patch conflicts near that function, keep the
  `eng::time::FixedStep` loop or re-apply 2605 after the other patch. No Match/Session/protocol
  files are touched.
- **App.cpp patch 2600** touches `App::frame()` and adds one anonymous-namespace helper plus
  `#include <cstdio>`. If another workstream edits `App::frame()`, merge around the timing lines
  (`frame_cpu_start`, `net_start`/`net_ms`, `sim_start`/`sim_ms`, `telemetry().frame(...)`,
  `perf_csv_tick(now_)`).
- **Hud.cpp patch 2601** only extends `GameWorld::draw_perf_overlay()` (card height 56 -> 88).
- `game/Shared/Game/PerfBudget.hpp` is tracked in the repo and is now included by GameWorld.hpp
  (existing) and indirectly by any file including it; it includes `<windows.h>`/`<psapi.h>` under
  `_WIN32` for `K32GetProcessMemoryInfo` (kernel32, no extra lib).
- `game/README.md` patch count updated to 559 in the macro-name follow-up (two places): 556 at
  the start of that turn + my 2609-2611.
- Telemetry is a header-only static (`lsf::perf::telemetry()`), safe for the single client
  render/sim thread. The dedicated server does not call it.
- Client fixed simulation timestep: done in the follow-up turn (patches 2606-2608). Note for
  Agent 2: the client movement step changed from 64 Hz to 120 Hz (server tick).
  `docs/MOVEMENT.md` and the comment in `fork/gameplay_selftest.cpp` still say "64 Hz" and the
  movement tuning numbers were measured at 64 Hz; those files were not edited here.
- 2805/2806 (Agent 3) and 2950-2955 (Agent 5) touch `GameWorld.{hpp,cpp}` in other places; they
  apply cleanly after 2606-2608 (full reconstruction passes).

## Follow-up turn (patches 2606-2608, on `main` at `0e81338`)

Start head: `0e813386fd88a5374f6e419816d415ca7fede2c9` (551 patches).

### 1. Rebuild tool: the real failure on current main

- Ran `tools/reconstruct/reconstruct_source.py --archive /tmp/opensf.zip --out /tmp/recon9` on a
  clean checkout of `0e81338`: it failed with exit 1, but at **patch 2701**, not 0004:
  `ERROR: 2701-Server_Source_Match.cpp.patch: hunk at line 2280 does not match the file.`
  Patch 0004 (`App.cpp`) applied fine. Agent 5's clean run at 539 patches was an earlier head.
- Cause: Agent 2's patch 2701 (commit `0e81338`) has a second hunk whose context is `}` directly
  followed by `// A bullet ...`, but `Server/Source/Match.cpp` has a blank line between them
  (added by patch 1704). GNU `patch -p1 --dry-run` fails on the same hunk (exit 1), so the patch
  is genuinely malformed, not the base file or a stale stamp.
- Fix (in my file, `fork/Apply-Fork.py`; 2700-2799 belong to Agent 2 and were not edited):
  `match_blank_loose()` matches a hunk across blank lines in the file that the patch context
  left out, only when every non-blank old line matches exactly and in order; the note is printed.
  A hunk with no matching non-blank context still fails with exit 1. `Get-Source.ps1` uses the
  same Apply-Fork.py, so Windows gets the fix too.
- Regression guard: `fork/Apply-Fork.py` blank-line recovery, exact offset match, idempotent
  re-run, re-copied base file and bad-patch failure are tested by
  `tools/reconstruct/apply_fork_selftest.py` (10 checks, 0 failed). `reconstruct_source.py` has a
  new `--check` flag: it fails unless every patch is written or already applied and a second
  Apply-Fork run writes 0 files.
- Result on `0e81338`: `Fork applied (550 files written, 1 already applied)` exit 0;
  `CHECK OK: 551 patches applied (550 written, 1 already applied); second run wrote 0 files`.
  After adding 2606-2608: `CHECK OK: 554 patches applied (553 written, 1 already applied); second
  run wrote 0 files`. On the latest main after Agent 3's 2808-2809 (`81238a3`): `CHECK OK: 556
  patches applied (555 written, 1 already applied); second run wrote 0 files`.

### 2. Client fixed simulation timestep (patches 2606-2608)

- Finding: local movement already ran inside an inline fixed 64 Hz accumulator (`move_acc_` in
  `GameWorld::update_local`); weapon timers in `GameWorld::update_weapon` used the raw render
  delta. Both are now on one shared accumulator at **120 Hz**, the server tick rate (patch 2605).
- `2606-Shared_Engine_Core_Time.hpp.patch`: adds `eng::time::FixedAccumulator` next to FixedStep:
  `add(dt)` returns the whole steps the frame covers and carries the rest; at most 8 steps run
  per frame and the rest is dropped (counted in `dropped`), so a long frame never catches up in
  a burst; `alpha()` is the 0..1 carry for drawing between steps; `time()` is simulated seconds.
- `2607-Client_Source_Game_World_GameWorld.hpp.patch` and
  `2608-Client_Source_Game_World_GameWorld.cpp.patch`: `move_clock_` and `weapon_clock_`
  (`FixedAccumulator(1/120)`); movement step is 1/120 s through `move_clock_.add(dt)` (was 64 Hz
  inline); weapon timers (fire cooldown with overshoot carry, bloom, recoil recovery, reload,
  draw, bolt) moved into `weapon_timers(step)` and run from `weapon_clock_.add(dt)`. View motion is
  still updated once per frame for smoothing. Camera look, ADS blend, grenade visuals, effects and
  all app-time timers still use the frame delta or app time; they are presentation, not movement
  or weapon timing.
- Headless check `tools/perf/sim_step_selftest.cpp` (reuses Agent 2's movement world/collision
  approach and does not repeat the raw-delta 30..1000 Hz sweep in `fork/gameplay_selftest.cpp`):
  29 checks, 0 failed. Same input at 30/60/90/120/144/165/240/1000 Hz gives 360 steps, sim time
  3.0 s and position z 1992.955 cm at every rate. A 600 rpm cooldown gives 20 shots, first
  0.0083 s, last 1.9167 s, at every rate (raw delta gives first 0.0334 s at 30 Hz and 0.0010 s at
  1000 Hz). Forty 0.1 s frames (8 steps run, 4 dropped each) running at a 5 m wall stop at
  x = 281.75 cm and never overlap it; twelve 0.1 s frames jumping on the floor never go below
  y = 0 and land again.
- Checks: `GameWorld.cpp` g++ `-fsyntax-only` exit 0 on the reconstructed tree; `movement_selftest`
  76/0, `gameplay_selftest` 51/0, `fixed_step_selftest` 7/0 on the reconstructed tree. No MSVC
  build and no in-game run here.

### 3. README patch counts

- `game/README.md` changed from 516 to **556** in both places: 551 on `0e81338` + my 2606-2608
  + Agent 3's 2808-2809 (pushed during this turn).
- `fork/consistency_check.py` on the reconstructed tree at `81238a3` (556 patches): `335 checks,
  1 failed`. The only failure is `every kCues WAV file exists` (generated audio is not produced
  by this workstream); both README patch-count checks pass.

## Follow-up: MSVC zero-size array build blocker (main at `5decc43`)

Austin's Windows build on `5decc43` applied all 556 patches and configured CMake with Visual
Studio 17 2022. The MSVC compile then failed in `Shared\Game\GunsmithParts.hpp(122)`: `error
C2466: cannot allocate an array of constant size 0` (from `Shared/Game/Modes.cpp` and
`Shared/SF/Model.cpp`). GNU g++ accepts this as an extension; MSVC does not.

- Cause: `data/gunsmith_parts.json` has `"mode_part_limits": {}`, so the generator wrote
  `inline constexpr ModeLimitRow kModeLimits[] = {};` and `kModeLimitCount = 0`. An empty array
  with a deduced bound is a zero-size array.
- Fix in `tools/gunsmith/gen_gunsmith.py`: new `emit_array()` writes every row table. When the
  table is empty it writes one zero placeholder row (`{},  // placeholder row: ...`) and the
  count constant stays 0, so no code reads it (`Attachments.hpp` loops to `kModeLimitCount`).
  All six row tables (slots, platforms, mode limits, parts, V3 sockets, V3 modules) use it. The
  JSON and the meaning of the data are unchanged. Also fixed a latent generator bug on the
  `kV3SkinPartId` line (`a(".." % x if cond else 0)` would call `a(0)` when the skin code is
  missing; now the condition is inside the `%`); output is unchanged for the current data.
- Regenerated `fork/devcontent/GunsmithParts.hpp`: one added line at line 123. The reconstructed
  `Shared/Game/GunsmithParts.hpp` matches it byte for byte; `gen_gunsmith.py --check` passes
  (`14 slots, 72 platforms, 50 parts, 17 V3 modules, 14 V3 sockets`).
- Whole-tree scan on the reconstructed tree (patches applied, `tools/` included; `vendor/`
  skipped): no other `[] = { }` array, no zero-size array declaration, no flexible array member,
  no VLA, no `__attribute__`/`__typeof__`/`__builtin_`/`typeof`, no statement expressions, no
  case ranges, no `__int128`. The only `#pragma clang` lines are in upstream
  `Shared/Game/Replay.cpp` (MSVC ignores unknown pragmas). No fix needed.
- Checks with GNU g++ 13.3 on the reconstructed tree (no clang++ installed here, no MSVC):
  `Shared/Game/Modes.cpp` and `Shared/SF/Model.cpp` pass `-std=c++23 -pedantic-errors
  -Werror=vla -fsyntax-only`; a TU that includes all 48 headers in `Shared/Game/` plus
  `fork/online/Hosting.hpp` (49 headers; `LanDiscovery.hpp` is already in `Shared/Game/`)
  passes the same flags; 32 of 32 `fork/*.cpp` pass the same syntax-only check
  once the selftests get their own include paths; `v3kit_selftest` 3017/0 (built with
  `-pedantic-errors`), `gunsmith_selftest` 71/0. A small test with the old `[] = {}` form fails
  the same g++ flags with `error: zero-size array`, so the check catches this class of bug.
- `fork/consistency_check.py` on the reconstructed tree: `335 checks, 1 failed` (only the kCues
  WAV check, as before); gunsmith generator and header checks pass. Reconstruction `--check`:
  `CHECK OK: 556 patches applied (555 written, 1 already applied); second run wrote 0 files`.
- Not verified: the real MSVC compile. The next Windows build by Austin is the check.

## Follow-up: Windows macro name collisions (main at `8300dbd`)

Austin's next Windows build on `8300dbd` got past the empty-array fix. `lsf_shared`,
`lsf_vangui_backends`, `lsf_engine_client` and `lsf_server_core` built and linked. The client
project `Frontborne.vcxproj` then failed in `Client/Source/Game/World/GameWorld.cpp(1566)`:
`error C2513: 'int': no variable declared before '='` and follow-on errors on lines 1568-1570.
Cause: `int far = 0;` (patch 1823). `far` is a Windows SDK macro in this client translation unit,
so MSVC saw `int = 0;`. GNU g++ has no such macro.

- New patches (in my range, after 1823 and after 0301/0706/1867):
  - `2609-Client_Source_Game_World_GameWorld.cpp.patch`: `far` -> `farthest` (4 lines, the
    aim-assist candidate pick).
  - `2610-Server_Source_Bots.cpp.patch`: `Vec3 far{}` -> `far_post` (4 lines, the hunt point)
    and `const float near` -> `keep_room` (3 lines, the personal space push).
  - `2611-Server_Source_Modes.cpp.patch`: `std::vector<u32> near` -> `struck` (3 lines, air
    strike hits, added by patch 0706).
- `fork/devcontent/SoldierHit.cpp` (tracked fork file, copied to `Shared/Game/SoldierHit.cpp`):
  `const Vec3 near{...}` -> `closest` (2 lines, line 394-395). No patch was needed.
- Scan of every `+` line in `game/fork/patches/` and all of `fork/devcontent/`, `fork/online/`,
  `fork/transitions/`, `fork/home/` for `far`, `near`, `small`, `interface`, `IN`, `OUT`,
  `OPTIONAL`, `PASCAL`, `CALLBACK`, `TRUE`, `FALSE`, `min`, `max` as names: the fixes above are
  the only real collisions in fork-added code. Other hits are strings or comments, or Windows API
  use in `fork/online/Hosting.cpp` (`DWORD`, `FALSE` as real API types/macros). `min`/`max`
  parameter names exist in `Sounds.hpp/.cpp` and `MatchAudio.cpp`; `NOMINMAX` is defined for the
  whole build (`CMakeLists.txt`), so the `min`/`max` macros are not defined. No change made.
- Found but left alone because the lines are upstream-origin (present in the pinned OpenSF base,
  not added by any fork patch): `Server/Source/Match.cpp` `std::vector<u32> near;` (base line
  838; now line 1671), `Client/Source/Game/Screens/Clan.cpp` `auto near` lambda, `Ui/Kit.cpp`
  `small`, `Shared/SF/Level.cpp` `auto far`, `Shared/Game/Navigation.hpp/.cpp` `int near`
  parameter. These compiled in the Windows server library or sit in files that do not pull
  `windows.h`. If `Match.cpp` or `Navigation` later includes a Windows header, it will need an
  upstream fix or a deliberate patch; say if you want one.
- Not in the Windows build: several `fork/*_selftest.cpp` files define a helper or lambda named
  `near`; they are built only by hand with g++, never by MSVC, and are outside the scan list.
- README patch count updated 556 -> **559** in both places.
- Checks with GNU g++ 13.3 on the reconstructed tree (no MSVC, no clang++ here):
  `GameWorld.cpp`, `Server/Source/Bots.cpp`, `Server/Source/Modes.cpp` and
  `Shared/Game/SoldierHit.cpp` pass `-std=c++23 -pedantic-errors -Werror=vla -fsyntax-only`, both
  plain and with `-Dfar= -Dnear= -Dsmall=` added to imitate the Windows macros. The old
  `int far = 0;` form fails with `-Dfar=` (`expected unqualified-id before '='`), so the check
  catches this bug. `sim_step_selftest` 29/0, `v3kit_selftest` 3017/0, `gunsmith_selftest` 71/0,
  `apply_fork_selftest` 10/0. Reconstruction: `CHECK OK: 559 patches applied (558 written, 1
  already applied); second run wrote 0 files`. `consistency_check.py`: `335 checks, 1 failed`
  (only the kCues WAV check); README count checks pass.
- Not verified: the real MSVC compile. The next Windows build by Austin is the check.

## Exact commands and results (Linux cloud workspace)

```bash
# workspace
git fetch origin && git checkout -B freebuff/1c2d29dd87c63d8d642ff4d0 origin/main
# head at start: f97ffe0253d8ef24265c70c5061e26bc773ac7dc
curl -sSL -o /tmp/opensf.zip \
  https://github.com/TsyVM/OpenSF-Client/archive/9c3c278dea08123c8a09a86f727b7e836c855f57.zip
sha256sum /tmp/opensf.zip
# 82bee671b2fd21f49def8a03ee20a8d0bde34f633e603b24e288013480c37124  /tmp/opensf.zip

# clean reconstruction (tracked fork layer + pinned upstream + joins + Apply-Fork.py)
python3 tools/reconstruct/reconstruct_source.py --archive /tmp/opensf.zip --out /tmp/recon7
# Fork applied (532 files written, 1 already applied).  RC=0

# idempotent re-run
python3 fork/Apply-Fork.py /tmp/recon7
# Fork applied (0 files written, 533 already applied).  RC=0

# simulated Get-Source re-run after base re-copy (kept fork-layer files)
python3 fork/Apply-Fork.py /tmp/recon8
# Fork applied (527 files written, 6 already applied).  RC=0
# all 9 sampled files identical to clean reconstruction

# headless checks
g++ -std=c++23 -O2 -IShared fork/perf_selftest.cpp -o /tmp/perf_selftest && /tmp/perf_selftest
# perf_selftest: 244 checks, 0 failed
g++ -std=c++23 -O2 -IShared tools/perf/telemetry_selftest.cpp -o /tmp/telemetry_selftest && /tmp/telemetry_selftest
# telemetry_selftest: 26 checks, 0 failed
cd /tmp/recon7 && g++ -std=c++23 -O2 -IShared tools/perf/fixed_step_selftest.cpp -o /tmp/fixed_step_selftest && /tmp/fixed_step_selftest
# fixed_step_selftest: 7 checks, 0 failed
g++ -std=c++23 -O2 -IShared fork/perf_round2_selftest.cpp -o /tmp/perf_round2_selftest && /tmp/perf_round2_selftest
# perf_round2_selftest: 12 checks, 0 failed

# syntax / compile checks on the prepared tree (GNU 13.3, not MSVC)
g++ -std=c++23 -fsyntax-only -DLSF_WITH_SERVER=1 -DFRONTBORNE_DEV_BYPASS=1 \
  -DWIN32_LEAN_AND_MEAN -DNOMINMAX -DUNICODE -D_UNICODE \
  -IShared -IClient/Source -IServer/Source -Ivendor/SFSDK/include -Ivendor/stb \
  -Ivendor/minimp3 -Ivendor/VanGUI/include -Ivendor/VanGUI/include/vangui \
  Client/Source/Game/App.cpp          # exit 0, no output
  # same for Client/Source/Game/World/Hud.cpp
g++ -std=c++23 -O1 -DNDEBUG -c Server/Source/Server.cpp -IShared \
  -Ivendor/SFSDK/include -Ivendor/stb -IServer/Source -o /tmp/Server.o   # exit 0

# CMake configure checks (CMake 4.5.1 from pip, Linux only)
PYTHONPATH=/tmp/cmakepkg /tmp/cmakepkg/bin/cmake -S /tmp/recon3 -B /tmp/cmbuild2 \
  -DCMAKE_RC_COMPILER=/usr/bin/true -DFRONTBORNE_DEV_BYPASS=ON   # Configuring/Generating done
PYTHONPATH=/tmp/cmakepkg /tmp/cmakepkg/bin/cmake -S /tmp/recon3 -B /tmp/cmbuild \
  -DLSF_BUILD_CLIENT=OFF -DFRONTBORNE_DEV_BYPASS=ON               # Configuring/Generating done

# summarizer on a synthetic CSV
python3 tools/perf/summarize_perf_csv.py /tmp/perf_test.csv --warmup 30   # tables as expected, RC=0
```

## Blocked on Windows or hardware (owner actions)

1. Run `Build Frontborne.cmd` on Windows 10 Pro 22H2 with VS 2022/2026 + CMake >= 3.28. Check
   `Get-Source.ps1` runs with the new SHA-256 and stamp logic, then confirm `bin\Frontborne.exe`
   and `bin\FrontborneServer.exe` build in Release (Debug not built by the script).
2. Run `tools\baseline\run_baseline_windows.ps1` on a path with no spaces and a path with spaces.
3. Compile `App.cpp` and `Hud.cpp` with MSVC (the new telemetry lines, overlay text, `psapi.h`).
4. Run the benchmark script for 5+ minutes at 1080p with vsync off, twice; keep CSVs and check
   F7 overlay visually (card height, no overlap with the health plate).
5. Measure server tick interval before/after patch 2605 if a profiler is available.
6. Decide the licensing question with the upstream author before any independent distribution.
