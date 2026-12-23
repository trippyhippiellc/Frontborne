# Engineering Completion (Agent 5)

Status values are only from the allowed list: NOT STARTED, PARTIALLY IMPLEMENTED, IMPLEMENTED,
STATICALLY VERIFIED, COMPILED, RUNTIME VERIFIED, INTEGRATION VERIFIED, BLOCKED, COMPLETE.
No subsystem is COMPLETE. No Windows build, D3D11 render or hardware measurement was run.

Workstream docs from other agents: `game/docs/workstreams/AGENT1.md` is present on `main`
(`514c506`, read before the final update). `AGENT2.md`, `AGENT3.md` and `AGENT4.md` were not on
`main` yet. Their work is read from the source tree, the patches and `git log`.

## Subsystems

### 1. Launcher
- Responsible agent: Agent 5. Source: `game/launcher/FrontborneLauncher.ps1`,
  `game/Play Frontborne.cmd`, `game/Dev Console.cmd`, `game/devconsole/launcher.py`,
  `game/devconsole/offline.html`.
- Existing implementation: WPF sign-in/register/reset/delete/guest launcher, local offline
  accounts with PBKDF2, service URL box, session.json.
- Required: first launch, install and missing-file detection, config creation, account
  create/sign-in/sign-out/guest/offline, server selection, recovery, game launch, failed-launch
  recovery, process monitoring, config persistence, version check, error handling.
- Defects: double-slash service URL, no sign-out, no first-run config, corrupt-file lockout, no
  launch monitor, no build check (see ENGINEERING_AUDIT.md items 1-6).
- Changes: all six fixed in the launcher script; static checks added in `tools/qa/qa_runner.py`.
- Verify: `python3 tools/qa/qa_runner.py --only launcher-static`. Result: PASS.
- Remaining: run on Windows PowerShell 5.1 against a real service and exe. Deeper process
  monitoring after the first 1.5 s is done by the game itself.
- Status: STATICALLY VERIFIED.

### 2. Home menu and client controls (patch range 2950-2959)
- Responsible agent: Agent 5 (client UI/settings); gameplay and protocol changes belong to
  Agents 2 and 3. Source: `Client/Source/Game/Screens/Home.cpp`, `Options.cpp`,
  `Transitions.cpp` (patch targets); `App.cpp`, `Settings.cpp`, `Shared/Game/DevContent.cpp`;
  new patches `fork/patches/2950-2955`.
- Existing implementation: Home tiles, Quick Play, Battle Royale, Ranked, Social, account
  (Profile/Loadout/Shop), footer nav, Options pages (Display, Graphics, Sound, Game, Crosshair,
  Fidelity, Keys, Controller, Radio, Match keys, Touch, Keybinds, Macro), settings.cfg model.
- Required: every control works or is honestly unavailable; settings persist; Escape/back and
  controller B work; no fake controls or stuck loading text.
- Defects: items 7-16 in ENGINEERING_AUDIT.md.
- Changes: 6 new unified-diff patches (2950 Home, 2951 Options, 2952 App, 2953 Settings, 2954
  Transitions, 2955 DevContent). They apply cleanly after the existing 527 patches.
- Verify: patches dry-run OK; `python3 tools/qa/qa_runner.py --only cpp` on a reconstructed tree
  compiled and passed `options_selftest` (79 checks), `keybinds_selftest` (256 checks),
  `feedback_selftest` (127 checks) and `cpp-settings-recovery` (corrupt settings.cfg).
  Home.cpp / App.cpp / Transitions.cpp were not compiled here (Win32/VanGUI dependencies).
- Remaining: full Windows compile and click-through of Home/Options.
- Status: STATICALLY VERIFIED (headers and settings compiled/tested on Linux; screen patches
  not compiled).

### 3. Settings and options model
- Responsible agent: Agent 5. Source: `game/Shared/Game/OptionsModel.hpp`,
  `fork/devcontent/OptionsModel.hpp` (identical copies), `Client/Source/Game/Settings.cpp`
  (prepared tree).
- Existing implementation: ranges, defaults, snapping, per-section reset, keybind
  bind/swap/sanitise, settings load/save.
- Defects: corrupt settings file was dropped without backup (audit item 15).
- Changes: backup to `.bad` and defaults on parse failure.
- Verify: `options_selftest` (79 checks), `keybinds_selftest` (256 checks),
  `cpp-settings-recovery` PASS.
- Status: RUNTIME VERIFIED (header/logic tests on Linux); in-game application on Windows not run.

### 4. Shot feedback model
- Responsible agent: Agent 5 (owner of `game/Shared/Game/Feedback.hpp`). Source:
  `game/Shared/Game/Feedback.hpp`, prepared `Shared/Game/Feedback.hpp`.
- Existing implementation: fixed pools for tracers/flashes/impacts, team tag rules, fade
  helpers. No defect found in this pass; no change made.
- Verify: `feedback_selftest` compiles and passes 127 checks.
- Status: RUNTIME VERIFIED (logic test only; drawing not run).

### 5. Developer console and content pipeline
- Responsible agent: Agent 5. Source: `game/devconsole/app.py`, `sfregistry.py`, `sfexport.py`,
  `sfcore.py`, `sfdata.py`, `sfgeo.py`, `sfmodel*.py`, `sfrender.py`, `lma_tool.py`,
  `launcher.py`, `offline.html`, `ui.py`, `ui_a.py`, `ui_b.py`, `tests/`.
- Existing implementation: browse/export, OBJ/glTF import, single and batch import, dev layer
  (`devdata/<pack>/x001.sff`), one JSON registry, local HTTP API, model CLI.
- Required: validate asset ids, registry consistency, formats, import/export contracts, missing
  file and invalid-reference diagnostics, version compatibility, dependencies, safe reload.
- Defects: no registry validation endpoint; corrupt sample tests did not skip.
- Changes: `validate_registry`, `/api/validate`, validation on save; 10 new tests in
  `tests/test_validation.py`; 5 sample tests now skip when generated sample is absent.
- Verify: `python3 -m unittest discover -s devconsole/tests -p "test_*.py"` -> 60 tests OK
  (9 skipped: optional real data + generated sample). `qa_runner.py --only content-pipeline`
  -> PASS.
- Remaining: Blender scripts were not run (no Blender); the console page was not clicked in a
  browser here; Windows `.cmd` path not run.
- Status: RUNTIME VERIFIED (API, formats, validation, synthetic data).

### 6. Optional content installer check (used by Play Frontborne.cmd)
- Responsible agent: Agent 5 (launcher/tool path). Source: `game/tools/install_all.py`,
  `game/tools/check_install_all.py`.
- Existing implementation: installs/checks maps, guns, soldiers and discovered optional
  `tools/<name>/install*.py` steps.
- Defects: optional art installers (`m4a1`, `m4a1_anim`, `gunremake`) failed on unbuilt inputs
  or missing shipped data, so Play warned forever and the checker failed (audit item 20).
- Changes: `probe_optional` skip with the exact missing path; checker uses `--only` for the
  synthetic full run and tests the probes.
- Verify: `python3 tools/check_install_all.py` -> 42 checks, 0 failures (about 4 min).
- Status: RUNTIME VERIFIED (synthetic data install/check; Windows path not run).

### 7. QA framework
- Responsible agent: Agent 5. Source: `game/tools/qa/qa_runner.py`,
  `game/tools/qa/tests/settings_recovery_test.cpp`, `game/docs/TEST_MATRIX.md`.
- Existing implementation: none before this pass (service and devconsole have their own unit
  suites; fork has C++ self-tests).
- Changes: runner with 22 checks across unit, C++ self-tests, build-static, launcher-static,
  protocol compatibility, service integration/persistence, content pipeline, 32-step journey,
  and explicit SKIP rows for Windows/hardware checks.
- Verify: `python3 tools/qa/qa_runner.py` -> 13 PASS, 0 FAIL, 9 SKIP (22 checks).
- Status: RUNTIME VERIFIED (local checks); Windows/hardware checks BLOCKED without Windows.

### 8. Online service
- Responsible agent: Agent 4. Source: `game/service/` (read-only for Agent 5).
- Existing implementation: account, ticket, server list, social, ranked, progression, hosting.
- Verification by Agent 5: `python3 -m unittest discover -s service -p "test_*.py"` -> 68 tests
  OK in 84 s; fresh-start + restart persistence exercised by `qa_runner.py
  --only service-integration` -> PASS.
- Remaining: Agent 4 workstream doc and any of its new commits were not yet on `main`.
- Status: RUNTIME VERIFIED (unit + local persistence run by Agent 5; not a full audit of Agent 4
  code).

### 9. Core engine, build and performance
- Responsible agent: Agent 1. Source: `game/Build-Frontborne.ps1`, `Get-Source.ps1`,
  `fork/Apply-Fork.py`, `tools/reconstruct/reconstruct_source.py`,
  `tools/baseline/run_baseline_windows.ps1`, `tools/perf/*`, `Shared/Game/PerfBudget.hpp`
  (read from `main` 514c506 and `game/docs/workstreams/AGENT1.md`).
- Observed from AGENT1.md: patch stamp, SHA-256 pinned archive check, Linux reconstruct helper,
  Telemetry/Overlay perf additions, FixedStep server tick, perf benchmark scripts and
  `docs/PERF_BENCHMARK.md`. Agent 1 reports CMake configure on Linux, no MSVC build.
- Agent 5 verification: `tools/reconstruct/reconstruct_source.py --archive ... --out /tmp/verify2`
  ran clean on the rebased tree (all 539 patches); `qa_runner.py --only build-static` -> PASS
  (patches=539, max=2955); `--only cpp` -> 4 PASS on that reconstructed tree.
- Remaining: no MSVC build, no Windows run, no hardware baseline (BLOCKED).
- Status: STATICALLY VERIFIED (Agent 1's audit; not independently re-run by Agent 5 beyond
  reconstruction and the checks above).

### 10. Gameplay, movement and modes
- Responsible agent: Agent 2. Source: gameplay patches in `fork/patches/2600-2949` (none on
  `main` at audit start) and prepared `Shared/Game/*` / `Server/Source/*`.
- Verification: source-level self-tests exist under `fork/`; only `feedback`, `options`,
  `keybinds` were compiled here. No Windows play test.
- Status: PARTIALLY IMPLEMENTED (existing game code from earlier rounds; Agent 2 changes not
  reviewed — no AGENT2.md yet).

### 11. Multiplayer, dedicated server and protocol
- Responsible agent: Agent 3. Source: `Shared/Game/Protocol.hpp`, `LanDiscovery.hpp`,
  `Client/Source/Game/Net/*`, `Server/Source/*`, `fork/online/*` (read-only).
- Observed defects left open: SessionTvas state reset, Hosting process poll (KNOWN_ISSUES.md).
- Verify: `qa_runner.py --only protocol-compatibility` -> PASS (protocol 40 consistent across
  README and reconstructed source).
- Remaining: dedicated server run, two-client test (BLOCKED without Windows).
- Status: PARTIALLY IMPLEMENTED.

### 12. Release documentation (this set)
- Responsible agent: Agent 5. Source: `game/docs/ENGINEERING_AUDIT.md`,
  `ENGINEERING_COMPLETION.md`, `ARCHITECTURE.md`, `TEST_MATRIX.md`,
  `PERFORMANCE_BASELINE.md`, `KNOWN_ISSUES.md`, `CONTENT_INTEGRATION.md`,
  `RELEASE_CHECKLIST.md`, `workstreams/AGENT5.md`.
- Status: IMPLEMENTED.

## Coverage report (separate dimensions, audited denominators)

- Engineering implementation: 6 client/settings patches, 1 launcher file, 1 installer tool,
  1 content validation module + endpoint, 1 QA runner + 1 C++ regression test, 9 docs.
  Total fork patches after the rebase onto `main` 514c506: 539 (533 existing including Agent 1's
  2600-2605 + 6 new); Agent 5 authored 6.
- Compilation: on Linux, 3 existing C++ self-tests and 1 new regression test compile and pass
  against the reconstructed tree. The Windows client/server binaries were NOT compiled here.
- Automated tests: service 68/68 pass; devconsole 60 run, 51 pass, 9 skip (optional generated
  sample / real data), 0 fail; `tools/check_install_all.py` 42 checks, 0 failures;
  `tools/qa/qa_runner.py` 22 checks: 13 pass, 0 fail, 9 skip.
- Runtime: only service HTTP, devconsole API/CLI and the four C++ logic tests were run.
  Zero game-client runtime evidence.
- Multiplayer: not run. Protocol 40 consistency only.
- Performance: no measurement (see PERFORMANCE_BASELINE.md).
- Creative content dependencies: none created. Required future assets and formats are specified
  in CONTENT_INTEGRATION.md.
- Release readiness: NOT READY. Windows build, click-through, dedicated server and two-client
  runs are open (RELEASE_CHECKLIST.md).
