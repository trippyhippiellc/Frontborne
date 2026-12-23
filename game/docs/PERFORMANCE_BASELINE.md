# Performance Baseline (Agent 5)

## Honest state

No performance number was measured. No Windows build, D3D11 render, GPU or target-hardware run
was done in this workstream. This document therefore contains a method and the existing budget
definitions, not fabricated results.

## Existing budget definitions in source (not changed here)

- `Shared/Game/PerfBudget.hpp` (tracked copy in `fork/devcontent/`): performance budget constants,
  `Overlay`, and (Agent 1, `main` 514c506) `lsf::perf::Telemetry` (2048-frame ring). Agent 1 tools:
  `tools/perf/telemetry_selftest.cpp`, `fixed_step_selftest.cpp`, `summarize_perf_csv.py`,
  `run_benchmark_windows.ps1`, and `docs/PERF_BENCHMARK.md`. Agent 5 did not run them.
- `fork/perf_selftest.cpp` and `fork/perf_round2_selftest.cpp`: standalone C++ checks for the
  budget logic. They compile with the same command as the other self-tests (see TEST_MATRIX.md)
  when a reconstructed/prepared tree exists.
- Existing feature notes: `game/docs/PERF.md` (earlier rounds).

## Baseline method (Windows + target hardware)

1. Build Release with `Build Frontborne.cmd` and record the commit SHA and build date.
2. Run `bin\Frontborne.exe --settings <fresh file>` on the target PC; record GPU, CPU, RAM,
   Windows build, driver version and display mode (resolution, windowed/borderless/fullscreen,
   max FPS / vsync from Options).
3. Measure, three runs each, and keep the raw logs:
   - Boot time to Home (from process start to Home drawn).
   - Idle menu FPS and frame time in Home.
   - Quick Play bot match (same map and mode each run): average and 1% low frame time over 3 min.
   - Dedicated server CPU and network bytes for 1 host + 1 client, 5 min idle and 5 min combat.
   - Match RAM at start and after 10 min.
4. Use the engine's perf overlay / `PerfBudget` counters where available; never estimate from a
   different PC.
5. Store raw output outside git (logs are build evidence, not source). Put only the table and
   the exact commands in a follow-up update to this file.

## Regression gate for future work

- The `PERFORMANCE_BASELINE` numbers above (once measured) are the reference. A change is a
  regression if average frame time rises more than 5 % or 1 % low rises more than 10 % on the
  same PC, build type and scene, or if a `PerfBudget` self-test fails.
- Until a Windows measurement exists, performance status is BLOCKED and no release claim about
  performance may be made.
