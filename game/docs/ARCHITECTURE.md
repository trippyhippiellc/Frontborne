# Architecture (Frontborne, Agent 5 view)

## Repository shape

```
game/                      active target
  fork/patches/            unified diffs against pinned OpenSF-Client 9c3c278d...
                           existing rounds up to 2573, later rounds 2600-2949 (other agents),
                           Agent 5 range 2950-2999 (6 patches used: 2950-2955)
  fork/home/               Home.cpp in 3 text parts; joined by Get-Source.ps1
  fork/online/             Hosting.cpp/.hpp, LanDiscovery.hpp, Servers.cpp parts
  fork/transitions/        Transitions.cpp
  fork/devcontent/         new shared headers + DevContent.cpp copied to Shared/Game
  fork/*.cpp, *.py         standalone C++ self-tests and consistency_check.py
  Shared/Game/             fork-owned headers tracked in the repo (OptionsModel.hpp,
                           Feedback.hpp, AimAssist, PerfBudget, Training, VisionScan)
  launcher/                FrontborneLauncher.ps1 (WPF, Windows PowerShell 5.1)
  devconsole/              local Python 3.12 web tool + pure-Python asset engine + tests
  service/                 Frontborne online service (Python 3.12 stdlib) + 16 test modules
  tools/                   install_all.py, content generators, m4a1 tools, perf/ (Agent 1), qa/,
                           reconstruct/ and baseline/ (Agent 1)
  docs/                    feature docs + this release doc set + workstreams/
  audio/                   generated sound manifests + generator scripts
  maps/, data/             map sources and config (br_maps.cfg)
  Client/, Server/, Shared/, vendor/, CMakeLists.txt, bin/, build/
                           NOT stored in git; created by Get-Source.ps1 on Windows or
                           reconstructed on Linux by tools/reconstruct/reconstruct_source.py
```

Historical trees (`ue/`, `src/`, root `tests/`, root `CMakeLists.txt`,
`play-soldier-front/`) are out of scope and untouched.

## Fork layer and build

1. `Get-Source.ps1` downloads the pinned upstream archive (SHA-256 checked), copies the source
   tree, keeps fork-owned top-level folders, joins `Home.cpp` / `Servers.cpp` / `Transitions.cpp`,
   copies `fork/devcontent/*.hpp/.cpp` to `Shared/Game/`, runs `fork/Apply-Fork.py`, generates
   audio, and writes `fork/.ready` with a patch-set stamp. A changed patch set makes the stamp
   stale so setup runs again (Agent 1).
2. `fork/Apply-Fork.py` applies every `fork/patches/*.patch` in file-name order, hunk by hunk,
   with idempotent re-run handling (Agent 1).
3. `Build-Frontborne.ps1` finds Visual Studio 2022/2026, configures CMake with
   `-DFRONTBORNE_DEV_BYPASS=ON`, builds `bin/Frontborne.exe` and `bin/FrontborneServer.exe`, and
   junctions `bin/data` to `play-soldier-front/data`.
4. Linux source reconstruction: `tools/reconstruct/reconstruct_source.py --archive <zip> --out
   <dir>` performs the copy/join/apply steps without MSVC.

## Runtime components

- **Client** (`Client/Source/Game`): `App.cpp` owns the screen loop, boot thread, settings,
  session; `Screens/*` draw menus and modals; `Screens/Home.cpp` is the Frontborne landing menu;
  `Net/Session*.cpp` talks to the service and servers; `World/*` draws the match and HUD.
- **Shared** (`Shared/Game`): protocol 40, rules, modes, dev content registry loader
  (`DevContent.cpp`), settings/options model, shot feedback model, performance budget header.
- **Server** (`Server/Source`): authoritative match core used by This PC and the dedicated exe.
- **Service** (`game/service`): Python HTTP service on `127.0.0.1:8787` by default. JSON data
  in `service/data/frontborne.json`; Ed25519 signed tickets/server lists; rate limits.
- **Dev Console** (`game/devconsole`): local-only HTTP server on `127.0.0.1:8790`; reads game
  archives, writes exports and `bin/devdata/<pack>/x001.sff` + `bin/dev_registry.json`. The game
  mounts the dev layer only with `--dev` / `--dev-console` / `FRONTBORNE_DEV=1`.
- **QA** (`game/tools/qa`): runs unit suites, C++ self-tests, static checks, service
  persistence, content pipeline and the automated journey steps; marks Windows/hardware checks
  SKIP with the reason.

## Data flow for settings and content

- Settings: Options screen -> `lsf::opt` ranges -> `Settings` fields -> `settings.cfg` beside the
  exe (or `--settings PATH`). A corrupt file is copied to `settings.cfg.bad` and defaults load.
- Content: Dev Console import -> dev layer archive + registry -> game/server `DevContent::load_near`
  reads `dev_registry.json` beside the exe -> validates and mounts -> `--dev` only.
- Online: launcher calls `/v1/account/create` or `/v1/session` -> token -> game started with
  `--service URL --profile NAME --token TOKEN`; guest/offline uses `--offline --profile NAME`.
