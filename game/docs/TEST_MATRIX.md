# Test Matrix (Agent 5)

All commands run from `game/` on Linux (Python 3.12.3, g++ 13) unless marked Windows/hardware.

## Existing suites (baseline and after changes)

| Suite | Command | Baseline (f97ffe0) | After Agent 5 |
|---|---|---|---|
| Service unit tests | `python3 -m unittest discover -s service -p "test_*.py"` | 68 tests OK (84 s) | 68 tests OK (68 s) |
| Dev Console tests | `python3 -m unittest discover -s devconsole/tests -p "test_*.py"` | 50 run, 2 fail, 3 error, 4 skip | 60 run, 51 pass, 9 skip, 0 fail (3.2 s) |
| Installer check | `python3 tools/check_install_all.py` | failed (4 failures: new optional installers unbuilt) | 42 checks, 0 failures (about 4 min) |
| Options self-test | compiled with g++ against reconstructed tree | not run | 79 checks, 0 failed |
| Keybinds self-test | compiled with g++ | not run | 256 checks, 0 failed |
| Feedback self-test | compiled with g++ | not run | 127 checks, 0 failed |

Service test modules present: account/attachments/armory/cosmetics/domination/fairplay/ffa/
friends/gungame/gunsmith_v3/hosting/killconfirmed/lan_discovery/meta/service/training (16 files,
68 tests). Agent 4 owns these; Agent 5 only ran them.

## QA runner

Command: `python3 tools/qa/qa_runner.py` (use `--quick` to skip the slow service suite, `--only
<text>` to filter, `--json out.json` for a report).

Last full run (Linux, `FRONTBORNE_PREPARED=/tmp/verify`, reconstructed tree from `main` f97ffe0 +
Agent 5 patches): **13 PASS, 0 FAIL, 9 SKIP, 22 total**, exit 0, about 4 minutes. After the rebase
onto `main` 514c506 the tree was rebuilt with `tools/reconstruct/reconstruct_source.py` (exit 0,
539 patches) and the cpp, build-static (patches=539), launcher-static, protocol-compatibility and
content-pipeline checks were re-run: all PASS; devconsole suite: 60 tests, 51 pass, 9 skip. PASS rows: unit-devconsole, unit-tools-install,
unit-service, cpp-options-selftest, cpp-keybinds-selftest, cpp-feedback-selftest,
cpp-settings-recovery, build-static, launcher-static, protocol-compatibility,
service-integration, content-pipeline, journey-32-steps. SKIP rows are the 9 Windows/hardware
checks below.

| Check | Category | What it proves | Needs |
|---|---|---|---|
| unit-devconsole | unit | Dev Console formats, API, validation (60 tests) | Python |
| unit-tools-install | unit | Installer/checker behaviour incl. optional skip probes | Python, ~4 min |
| unit-service | unit | Full service suite (68 tests) | Python |
| cpp-options-selftest | cpp | Options ranges, defaults, save/load, reset | reconstructed tree + g++ |
| cpp-keybinds-selftest | cpp | Keybind bind/swap/sanitise, pad keys | reconstructed tree + g++ |
| cpp-feedback-selftest | cpp | Feedback pools and tag rules | reconstructed tree + g++ |
| cpp-settings-recovery | cpp | Corrupt settings.cfg -> `.bad` + defaults | reconstructed tree + g++ |
| build-static | build | Fork layer files, patch numbering, entry points | repo only |
| launcher-static | launcher | URI join, XAML control names, brace balance, cmd targets | repo only |
| protocol-compatibility | protocol | Protocol 40 in README and reconstructed source | repo (+ tree) |
| service-integration | service | Register, `/v1/me`, service restart, sign-in, `/v1/me` | Python |
| content-pipeline | content | Synthetic export, registry validation, bad JSON diagnostic | Python |
| journey-32-steps | journey | Prints automated steps and SKIP reasons | Python |
| build-windows-msvc | windows | SKIP: needs VS 2022/2026 + CMake | Windows |
| dedicated-server | windows | SKIP: needs built FrontborneServer.exe | Windows |
| gameplay-state-transitions | windows | SKIP: needs Windows client | Windows |
| match-lifecycle | windows | SKIP: needs client + server match run | Windows |
| multiple-clients | windows | SKIP: needs two Windows clients | Windows/hardware |
| network-impairment | windows | SKIP: needs impairment tool on Windows | Windows/hardware |
| long-session | windows | SKIP: needs extended play session | Windows |
| performance-regression | hardware | SKIP: needs target PC; see PERFORMANCE_BASELINE.md | Windows/hardware |
| clean-install-windows | windows | SKIP: needs clean Windows PC run | Windows |

Reconstructed tree for the C++ checks on Linux:
`python3 tools/reconstruct/reconstruct_source.py --archive <OpenSF zip> --out <dir>` then
`FRONTBORNE_PREPARED=<dir> python3 tools/qa/qa_runner.py --only cpp`.

## 32-step player journey (clean install -> restart and persistence)

The directive's 32 steps were not stored in the repo; this is the concrete list used by
`qa_runner.py` (step numbers match `JOURNEY` in the script).

| # | Step | Automated here? |
|---|---|---|
| 1 | Clean install: Get-Source + build | Windows |
| 2 | Start the service on 127.0.0.1:8787 | AUTO (service-integration) |
| 3 | `/v1/status` answers | AUTO |
| 4 | Create account | AUTO |
| 5 | Sign in, get token | AUTO |
| 6 | `/v1/me` loads | AUTO |
| 7 | Enter service address in launcher | launcher-static only; UI click needs Windows |
| 8 | Save launcher config, restart launcher | static; needs Windows PowerShell |
| 9 | Sign out removes session.json | static; needs Windows PowerShell |
| 10 | Create local offline profile | needs Windows PowerShell |
| 11 | Wrong offline password refused | needs Windows PowerShell |
| 12 | Continue as guest -> offline Recruit | needs Windows PowerShell |
| 13 | Launcher starts exe with --service/--profile/--token | Windows |
| 14 | Boot reaches Home | Windows |
| 15 | Home footer tabs open/close | Windows |
| 16 | Escape / controller B closes top layer | Windows |
| 17 | Quick Play starts bot match | Windows |
| 18 | Fire, reload, hit | Windows |
| 19 | Pause/options open, settings persist | Windows |
| 20 | Resolution/window/UI scale apply | Windows |
| 21 | Rebinding, sensitivity, controller save | Windows |
| 22 | Audio volumes/device apply | Windows |
| 23 | Result screen and return to Home | Windows |
| 24 | Stats/coins update from signed report | Windows + service |
| 25 | Shop purchase | Windows + service |
| 26 | Loadout save | Windows + service |
| 27 | Servers screen joins This PC | Windows |
| 28 | Two clients in one room | Windows + hardware |
| 29 | Restart game: settings/sign-in persist | Windows |
| 30 | Restart service: account/coins/loadout persist | AUTO (service-integration covers account + session token; coins/loadout covered by service unit tests) |
| 31 | Corrupt settings.cfg recovers | AUTO (cpp-settings-recovery) |
| 32 | Corrupt accounts.json recovers | code path present; needs Windows PowerShell |

Automated on this host: steps 2, 3, 4, 5, 6, 30 (6 of 32), plus step 31 by the C++ check.
The other 25 need Windows PowerShell, the Windows client or two machines.

## Adding a check for every fix

- Launcher fixes: `launcher-static` (URI join, controls, sign-out function, launch monitor).
- Settings recovery: `cpp-settings-recovery`.
- Dev content diagnostics: `devconsole/tests/test_validation.py` and `content-pipeline`.
- Installer optional skips: `check_install_all.py` section 3b.
- Home/App/Option UI fixes: covered by static patch check and Options self-tests; the Home
  code has no headless test harness (open item, needs Windows build).
