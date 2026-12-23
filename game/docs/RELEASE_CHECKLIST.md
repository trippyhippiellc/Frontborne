# Release Checklist (Frontborne)

Every box needs evidence (command + result, or a Windows run note with date and machine).
Current state: NOT READY. Unchecked items are open.

## Automated on Linux (Agent 5)

- [x] Service suite passes: `cd game && python3 -m unittest discover -s service -p "test_*.py"`
- [x] Dev Console suite passes: `python3 -m unittest discover -s devconsole/tests -p "test_*.py"`
- [x] Installer check passes: `python3 tools/check_install_all.py`
- [x] QA runner local checks: `python3 tools/qa/qa_runner.py` (all non-Windows checks PASS)
- [x] Fork patches apply in order on the pinned base (`fork/Apply-Fork.py`, `fork/.ready` stamp)
- [x] Patch numbers unique and within range (Agent 5 uses 2950-2999; current max 2955)
- [x] Protocol 40 consistent in README and reconstructed source
- [x] Launcher static checks pass (URI join, controls, sign-out, launch monitoring, cmd targets)
- [x] C++ logic tests compiled and passed on reconstructed tree: options, keybinds, feedback,
      settings recovery
- [x] No creative assets, secrets, build output or upstream archives in commits (check `git diff --stat`)

## Windows build (BLOCKED here)

- [ ] Clean PC: run `Get-Source.ps1` on a fresh checkout (archive hash, patch stamp)
- [ ] `Build Frontborne.cmd` builds `bin/Frontborne.exe` and `bin/FrontborneServer.exe` in Release
- [ ] `bin/data` junction points at game data; no missing-file warning from `Play Frontborne.cmd`
- [ ] Client starts to Home; `bin/logs` has no ERROR lines from boot

## Launcher and accounts (Windows)

- [ ] First launch creates `%LOCALAPPDATA%\Frontborne\launcher.json`
- [ ] Register, sign in, sign out, guest and offline local profile all work
- [ ] Wrong password, unreachable service, missing exe/data produce clear messages
- [ ] Corrupt `accounts.json` / `launcher.json` recover with `.bad` backup
- [ ] Launcher warns and stops when the service `min_build` is higher than the game build
- [ ] Immediate exe crash returns to the launcher with the exit code

## Client click-through (Windows)

- [ ] Home: Quick Play, Battle Royale, Training, footer tabs, Exit
- [ ] Escape and controller B close one layer at a time; modals keep Escape
- [ ] Battle Royale Duo/Trio/Squad show disabled; ranked search PLAY is blocked while searching
- [ ] Options: every page saves and survives restart; Cancel restores volumes
- [ ] Keybind rebinding, controller page, sensitivity, ADS/scope, toggle/hold
- [ ] Resolution, windowed/borderless/fullscreen, refresh rate, UI scaling
- [ ] Audio device and every volume slider
- [ ] Settings file corrupt -> defaults + `settings.cfg.bad`
- [ ] Match: start, play, result screen, return to Home, stats/coins update
- [ ] Servers: join This PC and with code; reconnect screen; post-match leave

## Multiplayer and service (Windows / hardware)

- [ ] Dedicated server offline and registered
- [ ] Two clients in one room, then a match
- [ ] Login, shop, loadout and ranked persistence across restarts
- [ ] LAN discovery on same Wi-Fi and join by IP
- [ ] Network impairment run (150-300 ms), reconnect within 45 s
- [ ] Long session (30+ min) without leak or stuck state

## Quality gates

- [ ] No open item in KNOWN_ISSUES.md marked blocking
- [ ] PERFORMANCE_BASELINE.md has real measurements from the target PC
- [ ] Creative content dependencies listed in CONTENT_INTEGRATION.md are supplied or accepted as absent
- [x] `workstreams/AGENT1.md` and `workstreams/AGENT5.md` are on `main`
- [ ] `workstreams/AGENT2.md`..`AGENT4.md` are present on `main`
