# Engineering Audit (Agent 5: client systems, QA, release)

Base commit for this audit: `f97ffe0253d8ef24265c70c5061e26bc773ac7dc` (`main`, 2026-12-23).
Later `main` head while working: `444d101` (Agent 1 build-script commits). The fork-layer source
was reconstructed on Linux from the pinned upstream archive + all 527+ fork patches and read as
`.prepared/` (ignored, not committed). Nothing in this audit was run on Windows or with a GPU.

## What was audited

| Area | Files | Method |
|---|---|---|
| Launcher | `game/launcher/FrontborneLauncher.ps1`, `game/Play Frontborne.cmd`, `game/Dev Console.cmd`, `game/devconsole/launcher.py`, `offline.html` | Full source read + static checks in `tools/qa/qa_runner.py` |
| Client menus and settings | Prepared `Client/Source/Game/Screens/Home.cpp`, `Options.cpp`, `Servers.cpp`, `Lobby.cpp`, `Match.cpp`, `Social.cpp`, `Front.cpp`, `Pages.cpp`, `Common.cpp`, `Transitions.cpp`; `Client/Source/Game/App.cpp`, `Settings.cpp`, `Shared/Game/Settings.hpp`, `OptionsModel.hpp` | Full source read (read-only sub-audits) + focused follow-up reads |
| Client menus not read in depth | `Shop.cpp`, `Staff.cpp`, `Clan.cpp`, EventsEditor/Recordings/Rewards/Capsule/IdCard/Replay, World/HUD | Grep for TODO/FIXME only; listed as open in KNOWN_ISSUES |
| Developer content pipeline | `game/devconsole/` (`app.py`, `sfregistry.py`, `sfexport.py`, `tests/`), prepared `Shared/Game/DevContent.cpp` | Source read + unit/API tests + new validation tests |
| Tool installer / Play warning | `game/tools/install_all.py`, `game/tools/check_install_all.py` | Ran the checker and the installer against synthetic data |
| Service tests (baseline) | `game/service/test_*.py` | `python3 -m unittest discover -s service -p "test_*.py"` -> 68 tests OK in 84 s |

## Defects found and fixed (Agent 5)

1. **Launcher service calls used a double slash.** `Normalize-ServiceUrl` keeps a trailing `/`
   and every path starts with `/`, so `$Base + $Path` produced `http://HOST:8787//v1/session`.
   The service routes on exact paths, so online sign-in, register, reset and delete from the
   launcher could not match a route. Fixed with `$Base.TrimEnd('/') + $Path` (patch to launcher
   file, not a fork patch).
2. **Launcher had no sign-out.** `session.json` was written and never used or removable. Added
   `BtnSignOut`, `Read-SavedSession` (prefills the saved username) and `Clear-SavedSession`
   (removes `session.json`).
3. **Launcher first launch did not create its config.** Added `Initialize-LauncherConfig` so
   `%LOCALAPPDATA%\textFrontborne` and `launcher.json` exist on first launch.
4. **Launcher corrupt files locked play out silently.** A bad `launcher.json` is now copied to
   `.bad`; a bad `accounts.json` is copied to `.bad` and treated as an empty list so guest and
   new local profiles still work.
5. **Launcher had no game launch monitoring.** `UseShellExecute` hid an immediate crash. Now the
   launcher starts the exe directly, waits 1.5 s, and if it exited shows the exit code and stays
   open for another try. If `bin\Frontborne.exe` or `bin\data\weapon` is missing it says so.
6. **Launcher had no build/version check.** Added `Get-GameBuild` (reads `kBuildNumber` from
   `Shared\Game\Rules.hpp`) and `Test-ServiceBuild` (asks `/v1/status` for `min_build`) before
   online sign-in. `min_build` is 0 on the current service, so nothing is blocked today.
7. **Home Escape/Back was broken.** Only the account panel handled Escape (and it closed before
   the Settings modal had its turn). Now one handler at the top of `draw_home` closes, in order:
   attachment/customize picker, account panel, Ranked, Social, Battle Royale, Quick Play, and
   yields to every open modal and to text input. Controller B maps to Escape, so it is fixed too.
8. **Home Battle Royale had fake controls.** Duo/Trio/Squad chips were selectable and changed
   state but `PLAY` always started Solo. They are now shown disabled with `SOON`; `PLAY` no
   longer fires again while a ranked search is active (the label said SEARCHING but clicks
   queued again).
9. **Home Profile could say "Loading challenges..." forever** when `/v1/me` returned no daily
   challenges. Now says "No daily challenges right now."
10. **Home picker state leaked between tabs.** `reset_home_panels` did not clear attachment and
    customize picker state.
11. **Home hero card said "5 MODES"** while Quick Play lists 7.
12. **Options Keybinds page contradicted the Controller page** ("Controller bindings are fixed"
    while the Controller page lets the player rebind). Note corrected.
13. **Boot thread could hang the Boot screen or terminate the process.** `App::boot_thread` had
    no exception guard; failures now log, show "Boot failed: ..." and still set `boot_done_`.
14. **Sign-in "Keep me signed in" was not persisted correctly.** The handler assigned
    `settings_.account = st.account` (self-assignment) after a token sign-in and never cleared
    the saved name or saved the file when unchecked. Now saves the real username and clears on
    uncheck.
15. **A corrupt `settings.cfg` was dropped silently.** Now copied to `settings.cfg.bad`, defaults
    load, and the run is not treated as a first run.
16. **Join cancel could still show a refusal toast** queued in the same frame. `ev_refused` is
    cleared on Escape cancel.
17. **Dev registry references were not diagnosed in game source.** `DevContent.cpp` now warns on
    unknown prop behaviour (and clamps it to static), missing/unknown weapon code on a
    weapon_spawn/pickup prop, duplicate dev weapon codes, and characters naming unknown forces.
    `save_prop` no longer overwrites the registry `name` with the prop `id`.
18. **Dev Console had no registry validation.** Added `validate_registry` in `sfregistry.py`
    (errors/warnings for ids, formats, layer references, behaviours, asset links, versions),
    `GET /api/validate`, and validation results on registry save.
19. **Dev Console test suite failed on a clean checkout.** 5 `SampleSoldierTests` did not skip
    when the generated, non-committed sample LMA was missing. They now skip with the build
    instruction. 60 tests run, 9 skip, 0 fail.
20. **Play Frontborne.cmd warned about optional content that cannot be built yet.** Optional
    installers `m4a1`, `m4a1_anim` and `gunremake` failed `install_all.py --check` on missing
    generated inputs or missing shipped data. `install_all.py` now probes optional inputs and
    skips with the exact missing path (`probe_optional`); the checker uses `--only
    maps,guns,soldiers` for its synthetic full run and tests the skip probes.

## Defects found and NOT fixed here (see KNOWN_ISSUES.md)

- `SessionTvas.cpp`: sign-out, token resume and session expiry do not clear all per-account UI
  state. Owned by Agent 3 (multiplayer/session); a fork patch would collide with their work.
- `Hosting.cpp`: hosted server process is not polled after start; a crashed host still shows as
  hosting. Owned by Agent 3.
- `min_build` is not enforced inside the client itself (launcher checks only).
- Menus not read in depth (list above).
- Everything Windows/GPU runtime.

## Verification run for this audit

```
cd game
python3 -m unittest discover -s service -p "test_*.py"      # 68 tests OK
python3 -m unittest discover -s devconsole/tests -p "test_*.py"  # 60 tests OK (9 skipped, generated sample)
python3 tools/check_install_all.py                          # see TEST_MATRIX.md for result
python3 tools/qa/qa_runner.py                               # see TEST_MATRIX.md for result
```
