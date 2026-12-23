# Frontborne performance instrumentation and benchmark procedure

Patches **2600-2605** (Agent 1 workstream, December 2026) plus `Shared/Game/PerfBudget.hpp`
(telemetry window), `tools/perf/telemetry_selftest.cpp`, `tools/perf/fixed_step_selftest.cpp`,
`tools/perf/summarize_perf_csv.py` and `tools/perf/run_benchmark_windows.ps1`.

**What was run here:** the headless checks and a Linux reconstruction (see `AGENT1.md`).
**What was not run:** the game itself. No FPS, frame time, memory or hardware result has been
measured. Do not quote numbers until a Windows run has produced a CSV log.

## What the client records

`PerfBudget.hpp` adds `lsf::perf::Telemetry` (ring of 2048 frame samples, no heap) and
`lsf::perf::telemetry()`. `App::frame()` (patch 2600) records once per frame:

| Field | Meaning |
|---|---|
| `t_s` | App time in seconds when the row was written |
| `fps`, `avg_ms` | Frame rate and mean frame period over the ring (frames / sum of frame times) |
| `p50_ms`, `p95_ms`, `p99_ms` | Frame-time percentiles (nearest rank) over the ring |
| `low1_fps` | 1% low: 1000 / mean of the worst 1% frame times in the ring (at least one frame) |
| `cpu_ms` | Mean CPU work per frame, measured from frame start to after present/input end, before the frame-limit sleep |
| `sim_ms` | Mean `GameWorld::update` time |
| `net_ms` | Mean `session_.poll` + `handle_session` + `session_.flush` time |
| `loading_ms` | Last map load time: first frame with the world not ready until it reports ready |
| `mem_mb` | Process working set (Windows `K32GetProcessMemoryInfo`); 0 on other systems |

Frame time includes vsync or frame-limit waiting; `cpu_ms` excludes the frame-limit sleep.
GPU time per pass is still in the existing `eng::GpuProfiler` (not wired into this CSV).

### F7 overlay

Patch 2601 extends the existing F7 overlay with two lines:
`1% low N fps  p50 N ms  p95 N ms  p99 N ms` and
`cpu N ms  sim N ms  net N ms  mem N MB  load N ms`.
The overlay is still off by default.

### CSV log

Set `FRONTBORNE_PERF_LOG` to a file path before starting `Frontborne.exe`. The client writes the
header and one row per second of app time, flushed each row. With the variable unset the cost is
one null check per frame. No settings file, account or service is needed.

## Benchmark procedure (target PC: Ryzen 5 1500, GTX 1650 Super 4 GB, 16 GB RAM, Windows 10 22H2)

1. Build once: double-click `Build Frontborne.cmd` (or `powershell -File .\Get-Source.ps1` then the
   CMake steps in `game\README.md`).
2. Set the benchmark video options in Options once: display mode windowed or full screen at
   1920x1080, **vsync off**, **max fps 0 (uncapped)**, fidelity as wanted for the run, and save.
   Record the renderer/API shown in Options or `game.log`.
3. Run from `game\`:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\perf\run_benchmark_windows.ps1 -Map brickyard -Seconds 300 -Warmup 30
   ```

   The script starts `bin\Frontborne.exe --offline --profile Bench --map brickyard --size 1920x1080`
   with `FRONTBORNE_PERF_LOG` set, waits 30 s warmup + 300 s measurement, stops the process and
   prints the summary from `tools\perf\summarize_perf_csv.py`. Use `-Renderer d3d11|d3d12|opengl`
   to compare backends, `-Map` for other maps and `-Settings <file>` for a specific settings file.
4. Keep the CSV (`game\perf-out\perf-<map>-<stamp>.csv`) with the run notes: build commit, renderer,
   driver version, map, settings. Compare runs only when those match.
5. Run the same command 3 times (or 2 runs of 15 minutes) and keep all CSVs. Look at
   `fps_mean`/`fps_min` (stability), `low1_fps_mean`/`min` (hitches), `p99_ms_mean`/`max`
   (tail latency), `cpu_ms_mean` vs `avg_ms_mean` (CPU bound or GPU/vsync bound), `sim_ms_mean`,
   `net_ms_mean`, `loading_ms_max` and `mem_mb_max` over time (long-session growth).

The acceptance target (not yet measured) is a sustained 60 FPS average at 1080p on the target PC
with no frame-time tail spikes that change gameplay, and no growth in `mem_mb` over a 30 minute run.

## Headless checks (run here)

```bash
cd game
g++ -std=c++23 -O2 -IShared tools/perf/telemetry_selftest.cpp -o telemetry_selftest && ./telemetry_selftest
# fixed-step scheduler check needs a prepared tree (Get-Source.ps1 / reconstruct_source.py):
g++ -std=c++23 -O2 -IShared tools/perf/fixed_step_selftest.cpp -o fixed_step_selftest && ./fixed_step_selftest
python3 tools/perf/summarize_perf_csv.py <csv> --warmup 30
```

## Fixed-step scheduling (patches 2604-2605)

The dedicated server tick thread used `tick(now); sleep_precise(1/120)`; each tick period was
tick work + 8.33 ms, so the real tick rate fell below 120 Hz whenever a tick did work.
`eng::time::FixedStep` (Time.hpp) schedules from the previous deadline and drops late steps
instead of running them in a burst. `Server::start_thread` uses it. The client simulation stays
variable-step with `dt` clamped to 0.1 s (GameWorld); changing that would touch gameplay code
owned by other workstreams and is listed in `AGENT1.md`.
