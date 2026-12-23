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
| Client fixed simulation timestep | NOT STARTED | `GameWorld::update(dt)` is variable-step with `dt` clamped to 0.1 s in `App::frame`. Changing it touches gameplay/camera/net prediction code owned by other workstreams; see Coordination. |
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
- `game/README.md` still says "516" patches; update on request from the owner (not in my file list).
- Telemetry is a header-only static (`lsf::perf::telemetry()`), safe for the single client
  render/sim thread. The dedicated server does not call it.
- Client fixed simulation timestep: needs a decision with Agent 2 (gameplay) and Agent 3
  (session/network), because `GameWorld::update(dt)` drives movement, weapon timers, view motion
  and prediction. Not changed here.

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
