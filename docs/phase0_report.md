# Frontborne Phase 0 report

Date: 2026-12-23. Branch: `main`. Phase 0 patches added: `2960`–`2972` (13 patches).

Cloud proof was done on Linux with `g++ -std=c++23` against the prepared tree
(`FRONTBORNE_PREPARED=.work/recon python3 game/tools/qa/qa_runner.py --only phase0`).
Windows MSVC build, launcher run, D3D11 rendering, real game assets and hardware numbers were
NOT run here and are marked **NEEDS WINDOWS CHECK**.

## Gate table

| Gate | Status | Evidence |
|---|---|---|
| A. Build and start | **NEEDS WINDOWS CHECK** | All changed client/server C++ files pass `g++ -fsyntax-only` (`SessionTvas.cpp`, `Home.cpp`, `Sounds.cpp`, `Match.cpp`, `Bots.cpp`); `phase0-static` PASS; `launcher-static` PASS. Launcher keep-open fix is in `game/launcher/FrontborneLauncher.ps1` (Start-Game reports status and stays open). Windows clean build, start from launcher and `--offline --profile Recruit --console`, 10-minute menu stay, on-screen failure reason and `game.log` need Austin's run. |
| B. Spawns | **PASS in cloud / NEEDS WINDOWS CHECK on real maps** | Patches 2964–2966 + 2972: per-team spawn points, >= 12 m from enemies (>= 20 m in team modes), no enemy line of sight (`map_->sight.trace_ray`), never same point twice in a row (`Player::last_spawn`), safest valid point chosen. `phase0_selftest` spawn checks PASS (12 m / 20 m / LOS / no-repeat / 40-step sequence). Per-map spawn report on real maps not produced in cloud (a `maplayout_check.py` run timed out here). |
| C. Guns | **PARTIAL: numbers PASS; models/visuals FAIL or NEEDS WINDOWS CHECK** | M4A1 ADS 240 ms, reload 2.60 s, TTK 0.682 s (6 body shots, 18 dmg, 440 rpm); every gun reload capped at 3.4 s (<= 3.5 s); no gun wear (`wears()` false, patch 2969). `phase0_selftest` logs M4A1 timings and PASSES. Gunsmith: all 14 slots stat-changing, 50 parts, every part has a positive and a negative delta (patch 2970 + `gen_gunsmith.py --check` PASS). **Open:** real per-gun models/spikes/missing meshes, ADS sight centring, fire/recoil/reload animation/swap/melee visuals, and 14-slot *model* swapping (only M4A1 V3 has model modules; several slots have no V3 geometry). |
| D. Movement | **PARTIAL** | Patch 2968: sprint 6.20 m/s, walk 4.60, crouch 2.10, ADS move 2.60 (`kAdsMoveScale = 0.5806`), tactical sprint 7.20 m/s for 4.0 s, slide 0.70 s at ~7.0 m/s, mantle up to 1.60 m in 0.45 s, safe fall 4.0 m; movement_selftest 76/76 PASS in cloud. **Open:** prone (1.0 m/s), wall jump, sprint hurdle not implemented; real-map stuck/floor checks not run. |
| E. Bots | **PASS in cloud / NEEDS WINDOWS CHECK in live match** | Patch 2971: three levels renamed/tuned: Novice (reaction 0.68 s, error 6 deg, hit rate 17.8%), Decent (0.42 s, 3 deg, 36.6%), Godly (0.25 s, 1.2 deg, 59.8%) from `phase0_selftest` long-run duel; never 100%. Bots share movement/reload/recoil/cone; duel sim now reloads magazines; bots drop target behind cover via existing `p.sees`/sight code; ranked forces `bots = 0` (patch 2967). Live shot log needs Windows. |
| F. Modes | **FAIL** | Single Battle, Team Elimination (round-based Team Battle), Domination, Kill Confirmed, Gun Game exist; no Hitlist (`phase0_selftest` PASS). **Missing:** dedicated Search and Destroy and Capture the Flag. `phase0_selftest` fails the 7-mode check with exactly those two missing. |
| G. Menus/dev tools offline | **PASS in cloud for code / NEEDS WINDOWS CHECK for UI** | Patches 2960–2963: offline dev profile owns all non-admin weapons, all Gunsmith parts, all looks/camos, 60,000 coins/SP; local `offline_<name>.cfg` beside `settings.cfg` stores profile/loadout/kits/camos/looks/coins and survives restart. Home sign-in wall removed; Inventory button opens Shop inventory tab; header shows LOCAL + SP/COINS. Main menu theme reverted to old `glum.mp3` / `menu_theme` path. Syntax checks pass. Button/tab click-through on Windows still needed. |
| H. Maps and performance | **NEEDS WINDOWS CHECK / NOT TESTED** | Real map/texture data absent in cloud; map load holes/out-of-bounds, 60 FPS at 1080p on GTX 1650 Super, 16-bot 10-minute memory/crash test cannot be run here. |
| I. Report | **PASS** | This file lists all gates with evidence and gaps. `game.log` clean full run needs Windows. |

## Cloud test results

- `qa_runner --only phase0-static`: PASS — patches 2970–2972 present, phase0_selftest present, launcher stays open.
- `qa_runner --only phase0-selftest`: 43/44 PASS; only FAIL is missing Search and Destroy / Capture and Flag modes. Logged: M4A1 dmg 18 / rpm 440 / reload 2.60 s / ADS 240 ms / TTK 0.682 s; slowest reload <= 3.5 s; no gun wear; 14 Gunsmith slots with parts, 0 zero-change, 0 non-trade; movement sprint 6.20 / walk 4.60 / crouch 2.10 / ADS 2.60 / tac 7.20 / slide 7.01 m/s; mantle 1.60 m in 0.45 s; bots at 15 m Novice 17.8%, Decent 36.6%, Godly 59.8%; spawn rules 12 m / 20 m / LOS / no-repeat PASS.
- `fork/movement_selftest.cpp`: 76 checks, 0 failed.
- `fork/combat_selftest.cpp`: 47 checks, 0 failed.
- `qa_runner --only build`: PASS (`patches=... max=2972`). `launcher-static`: PASS.
- `g++ -fsyntax-only`: clean for `SessionTvas.cpp`, `Home.cpp`, `Sounds.cpp`, `Match.cpp`, `Bots.cpp`.
- `gen_gunsmith.py --check`: PASS.

## Known gaps / failing items

1. Search and Destroy and Capture the Flag modes not implemented (Gate F fails).
2. Prone, wall jump and sprint hurdle not implemented (Gate D partial).
3. Real per-gun models/spikes, ADS sight centring visuals, animations and 14-slot model swapping not fixed/verified; needs real assets and Windows.
4. Real-map spawn report, map holes/out-of-bounds, texture checks, 60 FPS, 10-minute 16-bot memory/crash test: not run in cloud.
5. Launcher/exe start, 10-minute menu soak, `game.log`, offline menu click-through: need Windows.
6. `game/data/gunsmith_parts*.json` and `gen_gunsmith.py` were not updated on main in this push; runtime uses generated `GunsmithParts.hpp` (patch 2970), so `gen_gunsmith.py --check` on main still compares old JSON. Sync JSON/gen next.
7. Existing `fork/movement_selftest.cpp` and `fork/combat_selftest.cpp` on main still hold pre-Phase-0 expected numbers; updated copies were verified in cloud but not pushed.

## Files changed (commits on main)

- `game/fork/patches/2960`–`2972` (13 patches): menu theme revert, offline account/loadout/shop/inventory, Home gate removal + Inventory button, spawn rules, bot levels/aim, gun timings/TTK/reload cap/ranked bots 0, movement constants, no gun wear, Gunsmith 14-slot trades, spawn helper.
- `game/tools/qa/qa_runner.py` — `phase0-static` and `phase0-selftest` checks.
- `game/fork/phase0_selftest.cpp` — cloud self-test for gun timings, Gunsmith trades, movement speeds, bot hit rates, spawn rules, modes.
- `docs/phase0_report.md` — this report.

## Austin's Windows commands

```powershell
cd C:\path\to\Frontborne
git pull
powershell -ExecutionPolicy Bypass -File game\Build-Frontborne.ps1
powershell -ExecutionPolicy Bypass -File game\Get-Source.ps1
powershell -ExecutionPolicy Bypass -File game\Launcher\FrontborneLauncher.ps1
bin\Frontborne.exe --offline --profile Recruit --console
py -3 game\tools\qa\qa_runner.py --only phase0
```

Still needed from Austin: Windows build/start/launcher/10-minute menu check, real gun models/ADS/
reload/swap/melee and 14-slot visual check, map + 60 FPS + 10-minute bot match check, and a
decision on Search and Destroy / Capture the Flag and prone/wall jump/hurdle as next work.
