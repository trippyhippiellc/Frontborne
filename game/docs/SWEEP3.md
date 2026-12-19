# Sweep 3: fresh apply, all self-tests and consistency check

Checked on a fresh shallow clone of `main` with the pinned OpenSF-Client archive
(`9c3c278dea08123c8a09a86f727b7e836c855f57`) copied into `game/` the way
`Get-Source.ps1` does (252 upstream files, `vendor/` and `Client/Content/fidelity`), then
`python3 fork/Apply-Fork.py .` from `game/`.

## Fresh apply

- Copied 252 upstream files; installed `vendor/` and `Client/Content/fidelity`; joined
  `Home.cpp` from `fork/home/Home.cpp.1..3` (94,260 bytes), joined `Servers.cpp` from
  `fork/online/Servers.part1..3.inc` (46,870 bytes), copied `Transitions.cpp`, all
  `fork/devcontent/` files and `fork/online/` files.
- `Apply-Fork.py`: **exit 0, 359 files patched, 0 already applied**. No hunk failed.
- `cmake/Sources.cmake` lists every `.cpp` in `Shared/Game`, `Client/Source/Game` and
  `Server/Source`: no missing entries. It includes `Feedback.cpp` (patch 1780) and
  `Transitions.cpp` (patch 1740) in `LSF_CLIENT_SOURCES`.
- `Get-Source.ps1` copy list now includes `OptionsModel.hpp` from `fork/devcontent/`; the other
  17 devcontent files were already listed. `fork/online/*`, `fork/home/Home.cpp.*` and
  `fork/transitions/Transitions.cpp` are all copied.
- New headers `AimAssist.hpp`, `Feedback.hpp` and `OptionsModel.hpp` are stored at their real
  paths in `game/Shared/Game/` and are not overwritten by the upstream copy.

## Syntax check (Linux, g++ 13.3, `-std=c++23 -fsyntax-only`)

**80 of 80 `.cpp` files passed, 0 failed** under `Shared/Game`, `Server/Source` and
`Client/Source/Game`, with `-IShared -IClient/Source -IServer/Source -Ivendor/SFSDK/include
-Ivendor/stb -Ivendor/minimp3 -Ivendor/VanGUI/include -Ivendor/Khronos/include
-DFRONTBORNE_DEV_BYPASS=1` (headers checked through these files, including all new shared
headers).

Not checked with g++: `Client/PC/main.cpp` and the Windows engine sources (`Window.cpp`,
`Device11.cpp`, `Device12.cpp`, `Embedded.cpp`) need `windows.h`/MSVC or Win32 SDK headers;
upstream engine/renderer files were outside the client/server game code scope.

## Self-tests

All built and run headless on Linux from the prepared `game/` tree.

| Test | Result |
|---|---|
| `fork/hitbox_selftest.cpp` | 46 checks, 0 failed |
| `fork/smooth_selftest.cpp` | 26 checks, 0 failed |
| `fork/hud_selftest.cpp` | 54 checks, 0 failed |
| `fork/rules_selftest.cpp` (arg `br_maps.cfg`) | 44 checks, 0 failed |
| `fork/matchrules_selftest.cpp` | 69 checks, 0 failed |
| `fork/weaponmotion_selftest.cpp` | 45 checks, 0 failed |
| `fork/deathcam_selftest.cpp` | 60 checks, 0 failed |
| `fork/combat_selftest.cpp` | 47 checks, 0 failed |
| `fork/ui_layout_selftest.cpp` | 4086 checks, 0 failed |
| `fork/hud_v2_selftest.cpp` | 1864 checks, 0 failed |
| `fork/movement_selftest.cpp` | 76 checks, 0 failed |
| `fork/options_selftest.cpp` | 79 checks, 0 failed |
| `fork/bot_modes_selftest.cpp` | 92 checks, 0 failed |
| `fork/feedback_selftest.cpp` | 127 checks, 0 failed |
| `fork/aimassist_selftest.cpp` | 57 checks, 0 failed |
| `fork/transitions_selftest.cpp` | 1000 checks, 0 failed |
| `fork/online_selftest.cpp` | 19 passed, 0 failed |
| `tools/mapload_test.cpp` | builds; needs a game data folder to run (none here) |
| `tools/audio_check.py` | all checks passed |
| `tools/audio_check2.py` | all checks passed |
| `tools/maplayout_check.py` | all 7 maps OK |

Note: `rules_selftest` needs `br_maps.cfg` (from `game/`) as its argument; the comment in the
source says `../br_maps.cfg`, which fails when run from `game/`. The test itself is unchanged.

## Consistency checks

- **Protocol version:** `Shared/Game/Rules.hpp` sets `kProtocolVersion = 35` (last patch 1508).
  Server (`Server.cpp`, `Match.cpp`, `main.cpp`) and client (`Session.cpp`, `App.cpp`,
  `Protocol.hpp`, `LanDiscovery.hpp`) all use that one constant; no hard-coded 28/34 remains in
  client/server code. No protocol change was made in this sweep. Note: `game/README.md` still
  describes protocol 28 in older text; that is stale documentation, not a code mismatch.
- **Patches 1580-1859:** checked every added line in every patch in that range against the final
  applied tree — **no added line is missing**. Spot-checks:
  - `GameWorld.cpp/.hpp` (1585, 1586, 1623, 1781, 1782, 1823): movement hooks (`step_offset_`,
    `land_dip_`, `slide_amount`, `kButtonSprint/Aim/Fire`), options hook
    (`opt::kThirdPersonDistance`), feedback pool (`feedback_`, `fb::Pool`) and controller aim
    assist (`aa::evaluate`, curve shaping) are all present.
  - `Options.cpp` (1622, 1624, 1625, 1626, 1822): new options pages, volume/sensitivity rows,
    per-page defaults and controller curve/aim-assist rows are all present.
  - `Settings.hpp/.cpp` (1620/1621, 1820/1821): old slider/ranges plus pad curve and
    `aim_assist` load/save are all present.
  - `Match.hpp` (1583, 1660): `SpecialMoveState special` and `bot_use_clear` / `bot_crawl`
    declarations are present; `Match.cpp`, `Bots.cpp`, `Modes.cpp` use them.
  - `Hud.cpp` (1587): tactical sprint meter hook is present.
  - `Sources.cmake` (1740, 1780): `Transitions.cpp` and `Feedback.cpp` are both listed.
  - `App.cpp`, `Match.cpp`, `Home.cpp` (1740-1744): all `trans::` loading/fade/backdrop hooks
    are present.
- **Docs:** `docs/MOVEMENT.md`, `docs/BOTS.md`, `docs/FEEDBACK.md`, `docs/TRANSITIONS.md`,
  `docs/CONTROLLER.md`, `docs/COMBAT.md` and `docs/HUD.md` all exist.
- **Test commands on Windows:** `game/fork/README.md` was missing; added it with Windows build
  and run commands for every C++ self-test and the Python checks.

## Fixes made

1. `game/Get-Source.ps1`: added `OptionsModel.hpp` to the devcontent copy list so every file in
   `fork/devcontent/` is copied to `Shared/Game/`.
2. `game/fork/README.md`: new file listing all self-tests and their Windows build commands.
3. `game/docs/SWEEP3.md`: this report.

No feature patch, renderer, rendering mode or protocol code was changed.

## Still needs a Windows/MSVC build

- No MSVC compile, link, `Frontborne.exe` or `FrontborneServer.exe` build was done here.
- Watch for MSVC-only issues in `Home.cpp`, `App.cpp`, `Options.cpp`, `GameWorld.cpp`,
  `Transitions.cpp`, `Feedback.cpp` and the new headers, especially warning-as-error-free `/W4`
  warnings and `std::format`/C++23 library differences.
- `Client/PC/main.cpp` and the Windows engine sources were not syntax-checked on Linux.
- No game launch, menu, HUD, aim-assist, loading-screen or play test was done.

> **Later state (QA review 2260-2299, 2026-12-19):** this report records the tree at Sweep 3.
> Since then `kProtocolVersion` is **38**, `fork/patches/` has 453 diffs, `fork/devcontent/` has 22
> files (all copied by `Get-Source.ps1`), and more self-tests exist (`minimap`, `perf`,
> `perf_round2`, `gunpack`, `keybinds`, `grenade`, `throwables`, `ffa`, `map_nav_test`). Current results
> are in `game/docs/QA_REVIEW.md` and `game/fork/README.md`.
