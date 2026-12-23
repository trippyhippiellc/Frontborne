# Agent 5 workstream: client systems, QA, release engineering

Branch base: `main` at `f97ffe0253d8ef24265c70c5061e26bc773ac7dc`.
Latest `main` seen while working: `514c506` (Agent 1 build/perf commits + AGENT1.md). Work was
rebased onto that head; the workstream commit is the one on top of `514c506`.

## Scope owned

`game/devconsole/` (non-art code), `game/Play Frontborne.cmd`, `game/Dev Console.cmd`,
`game/Shared/Game/OptionsModel.hpp`, `game/Shared/Game/Feedback.hpp`, fork patches 2950-2999,
new QA under `game/tools/qa/`, install tool `game/tools/install_all.py` + checker, and the
release docs `ENGINEERING_AUDIT.md`, `ENGINEERING_COMPLETION.md`, `ARCHITECTURE.md`,
`TEST_MATRIX.md`, `PERFORMANCE_BASELINE.md`, `KNOWN_ISSUES.md`, `CONTENT_INTEGRATION.md`,
`RELEASE_CHECKLIST.md`.

Not touched: `ue/`, `src/`, root tests/CMake, `play-soldier-front/`, `game/service/`, gameplay
rules, protocol patches, `game/assets/`, `game/audio/`, `game/data/gunsmith_parts*.json`,
`game/devconsole/blender/`, `sample_soldier*`, `game/tools/m4a1*`, other agents' `AGENT*.md`.

## Changes

- Launcher (`launcher/FrontborneLauncher.ps1`): fixed double-slash service URL
  (`$Base.TrimEnd('/') + $Path`), added Sign out + saved session prefill, first-run config
  creation, `.bad` backup recovery for corrupt launcher/accounts files, launch monitoring with
  exit code and failure recovery, build/min_build check, Windows PS 5.1 syntax preserved.
- Client UI/settings fork patches (agent range 2950-2999):
  - `2950` Home.cpp: Escape/controller B closes top Home layer; BR Duo/Trio/Squad shown disabled;
    BR ranked PLAY blocked while searching; challenges empty text; picker state reset; "7 MODES".
  - `2951` Options.cpp: Keybinds note matches the Controller page.
  - `2952` App.cpp: boot thread exception guard; "Keep me signed in" saves the real username and
    clears when unchecked.
  - `2953` Settings.cpp: corrupt settings.cfg kept as `.bad`, defaults restored, not first run.
  - `2954` Transitions.cpp: join cancel clears a queued refusal.
  - `2955` DevContent.cpp: registry diagnostics on load; `save_prop` keeps the prop name.
- Dev Console: `validate_registry` + `GET /api/validate` + validation in registry save
  (`sfregistry.py`, `app.py`); 10 new tests (`tests/test_validation.py`); 5 generated-sample
  tests now skip cleanly instead of failing.
- Installer: `install_all.py` probes optional inputs and skips unbuilt optional steps with the
  exact missing path; `check_install_all.py` tests the probes and uses `--only` for its synthetic
  full run.
- QA: `game/tools/qa/qa_runner.py` (22 checks: unit, C++ self-tests, static build/launcher/patch
  protocol checks, service persistence, content pipeline, 32-step journey) and
  `game/tools/qa/tests/settings_recovery_test.cpp`; `game/tools/qa/README.md`.
- Docs: eight release docs + this file.

## Verification (Linux, Python 3.12.3, g++ 13; no Windows/GPU run)

```
cd game
python3 -m unittest discover -s service -p "test_*.py"             # 68 tests OK
python3 -m unittest discover -s devconsole/tests -p "test_*.py"    # 60 run, 51 pass, 9 skip, 0 fail
python3 tools/check_install_all.py                                 # 42 checks, 0 failures
FRONTBORNE_PREPARED=/tmp/verify python3 tools/qa/qa_runner.py      # 13 PASS, 0 FAIL, 9 SKIP
```

Reconstructed tree: `/tmp/verify2` = pinned OpenSF base + all 539 patches, built with
`tools/reconstruct/reconstruct_source.py` on the rebased tree (exit 0). C++ results: options_selftest 79 checks 0 failed; keybinds_selftest 256 checks
0 failed; feedback_selftest 127 checks 0 failed; settings_recovery_test PASS.
Not compiled: Home.cpp, App.cpp, Transitions.cpp (Win32/VanGUI). Not run: PowerShell launcher,
game client, Blender scripts.

## Coordination / conflicts

- `AGENT1.md` was read at `514c506` (Agent 1 uses patches 2600-2605, no file overlap with Agent 5
  except the shared patch list and docs). `AGENT2.md`..`AGENT4.md` were not on `main` when this
  work was written; their changes were read from `git log` and source only.
- **Left for Agent 3 (not patched to avoid patch collisions):** account/shop/ranked state not
  fully reset on `tv_sign_out` / `tv_lost` / `tv_resume_token` in `SessionTvas.cpp`; hosted
  server process not polled in `Hosting.cpp`. Both are recorded in `KNOWN_ISSUES.md`.
- **Shared range:** Agent 5 used only 2950-2955. `2950` touches Home.cpp after patch 2555 and
  `2954` touches Transitions.cpp after 2234; re-apply order is ascending file name.
- **Agent 1 interaction:** `Get-Source.ps1` patch stamp covers new patches automatically; no
  change to build scripts was made. `reconstruct_source.py` can produce the prepared tree used
  by QA on Linux.
- **Installer interaction:** m4a1/m4a1_anim/gunremake optional steps now skip when their unbuilt
  inputs or shipped m4a1 folder are absent; no art tool was modified.
- **Known shared behavior:** `App.cpp` `min_build` is checked in the launcher only; client-side
  enforcement is open for Agent 3/1.

## Remaining blocked work

Windows/MSVC build, in-game click-through of Home/Options, PowerShell launcher run, dedicated
server, two clients, network impairment, long session, performance baseline, Blender scripts,
and menus not audited in depth (`Shop.cpp`, `Staff.cpp`, `Clan.cpp`, others in KNOWN_ISSUES.md).
