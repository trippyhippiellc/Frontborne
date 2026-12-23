# Frontborne Phase 0 report

Date: 2026-12-23. Branch: `main`. Patch range added: `2970`–`2989` (patch count 569 -> 589).

Cloud proof used Linux `g++ -std=c++23` against the prepared tree (`FRONTBORNE_PREPARED=<abs>/.work/recon python3 game/tools/qa/qa_runner.py`). Windows MSVC build, launcher execution, D3D11 rendering, real map/gun assets and GPU/hardware measurements were NOT run here and are marked **NEEDS WINDOWS CHECK** below.

## Gate table

| Gate | Status | Evidence |
|---|---|---|
| A. Build and start | **NEEDS WINDOWS CHECK** (partly PASS in cloud) | Cloud: changed C++ files pass `g++ -fsyntax-only` (`Home.cpp`, `Lobby.cpp`, `Transitions.cpp`, `Objectives.cpp`, `Hud.cpp`, `Shared/Game/Modes.cpp`, `Server/Source/Modes.cpp`, `Match.cpp`, `Bots.cpp`); `qa_runner --only phase0-static` PASS; `launcher-static` PASS. Launcher `Start-Game` stays open and reports status (`1bd60d3`). Windows build, `--offline --profile Recruit --console` start, 10-minute menu stay, on-screen failure reason and `game.log` still need Austin's run. |
| B. Spawns | **PASS in cloud / NEEDS WINDOWS CHECK on real maps** | `Match::pick_rule_spawn_index` + `Shared/Game/Smoothness.hpp::pick_spawn_by_rules`: per-team points, >= 12 m from enemies (>= 20 m in team modes), no enemy line of sight, never the same point twice in a row, farthest valid point. `phase0_selftest` spawn checks PASS; new S&D/CTF also pick spawns through the same rule path. Full per-map spawn report needs real maps (not in repo). |
| C. Guns | **PARTIAL: numbers PASS, models/14-slot visuals FAIL/NEEDS WINDOWS CHECK** | M4A1 ADS 240 ms, reload 2.60 s, TTK 0.682 s (6 body shots at 18 dmg / 440 rpm); reload capped <= 3.5 s; no gun wear. `phase0_selftest` PASS; `combat_selftest` 47/47 PASS; Gunsmith 14 stat-changing slots / 50 parts, `phase0-static` PASS; `gen_gunsmith.py --check` PASS on `main`. **Still open:** real per-gun models, ADS sight centring, reload/swap/melee animations and 14-slot model swapping (only M4A1 V3 model modules exist). |
| D. Movement | **PASS in cloud / NEEDS WINDOWS CHECK in live game** | Same movement system keeps sprint 6.20, walk 4.60, crouch 2.10, ADS 2.60, tac 7.20 m/s, slide 0.70 s, mantle 1.60 m / 0.45 s, safe fall 4.0 m. Added: prone (`kButtonProne`, 1.0 m/s, eye 45 cm, crouch hull, jump stands up), wall jump (`kWallJumpUp/Push/Reach`, once per airtime, resets on ground), sprint hurdle (`kHurdleMaxHeight = 105 cm`, `kHurdleSeconds = 0.28 s`, jump edge while sprinting over low cover). `movement_selftest`: **90 checks, 0 failed** (old 76 checks + `test_phase0_moves`). No real-map stuck/floor test in cloud. |
| E. Bots | **PASS in cloud / NEEDS WINDOWS CHECK in live match** | Novice (`Easy`) 17.8% hits, Decent (`Normal`) 36.6%, Godly (`Hard`) 59.8% in headless sim; `phase0_selftest` PASS. Bots use shared movement/reload/recoil/cone; `always_objective` now includes Search and Destroy and Capture the Flag so bots push/defend plant sites and carry/return flags at all three levels. Ranked still forces Team Deathmatch with `bots = 0` (`Rules.cpp sanitize`); no bots added to ranked. Live 10 s shot log needs Windows. |
| F. Modes | **PASS in cloud / NEEDS WINDOWS CHECK in live match** | All seven regular modes exist in `mode_offers` and the offline Quick Play/custom menu: Single Battle, Team Elimination, Search and Destroy, Capture the Flag, Domination, Kill Confirmed, Gun Game (`phase0_selftest` 58/58 PASS; no Hitlist). **Search and Destroy:** teams, rounds, no respawn inside the round, attackers Red plant / defenders Blue defuse using shared bomb machinery, plant sites from map `bomb` objectives with fallback sites, round win at 4 of 7 (`kRoundsToWin = 4`, `kMaxRounds = 7`, 2-minute rounds), time-up handled, HUD objective line and bomb state, end-of-match result screen via existing match-over flow. **Capture the Flag:** two flags at Red/Blue spawn centroids, pickup radius 180 cm, carry/drop on death, own-team touch returns a dropped flag, capture in own base +1 score, first to flag limit (default 5, configurable), timed match (default 10 min), bot helpers for attack/defend/return, HUD score strip + flag states + carry/return prompt, world labels and minimap marks, result screen via existing match-over flow. Menu entries/keywords `snd`/`ctf` added to Home, Lobby brief, Transitions and mode layout (9 chips, 2 columns x 5 rows). Protocol stays 40 (Mode values added before `Count`, now 19 entries). Live match start-to-finish, bot objective play and screens still need Windows visual check. |
| G. Menus/dev tools offline | **PASS in cloud for code / NEEDS WINDOWS CHECK for UI** | Offline dev profile owns non-admin weapons, Gunsmith parts, looks/camos, 60,000 coins/SP and persists to `offline_<name>.cfg`. Profile/Loadout/Shop/Inventory work without sign-in. Header shows LOCAL + SP/COINS. Main menu theme unchanged (`glum.mp3`). Every click-through still needs Austin's check. |
| H. Maps and performance | **NEEDS WINDOWS CHECK / NOT TESTED** | No real map/texture data in repo; map holes/out-of-bounds, 1080p 60 FPS on GTX 1650 Super, 16-bot 10-minute memory/crash test cannot run in this Linux cloud. |
| I. Report | **PASS** | This file lists every gate item, evidence and known gaps. |

## Cloud test results

- `FRONTBORNE_PREPARED=<abs>/.work/recon qa_runner --only phase0`: 3/3 PASS (`phase0-static`, `phase0-movement-selftest`, `phase0-selftest`).
- `movement_selftest`: **90 checks, 0 failed** (includes prone 100 cm/s / 45 cm eye / stand; wall jump once + reset; hurdle 0.281 s over 60 cm).
- `phase0_selftest`: **58 checks, 0 failed** (includes S&D rules, CTF flags/bots/score cap, ranked zero-bots, movement constants).
- `combat_selftest`: **47 checks, 0 failed** (M4A1 18 dmg / 440 rpm / 6 body shots / 0.682 s; ADS 240 ms; Novice/Decent/Godly all land kills, Godly fastest).
- `qa_runner --only build-static`: PASS (`patches=589 max=2989`).
- `qa_runner --only protocol-compatibility`: PASS (protocol 40).
- `qa_runner --only launcher-static`: PASS.
- `gen_gunsmith.py --check`: PASS (`14 slots, 72 platforms, 50 parts, 17 v3 modules, 14 v3 sockets`).
- New patches `2973`–`2989` applied cleanly to a copy of the prepared baseline and reproduced the tested tree byte-for-byte.

## Known gaps and things needing Windows

1. Live in-game verification of Search and Destroy and Capture the Flag (start, full round/flag flow, bots playing objective, HUD, end-of-match screen) was not possible in cloud.
2. Prone/wall jump/hurdle are verified by headless movement tests only; feel, camera, collisions and key binding in the live client need Windows check.
3. Real per-gun models, ADS centring, reload/swap/melee animations, 14-slot model swapping: still open; need real assets and Windows renderer.
4. Real-map spawn report, map holes/out-of-bounds, 60 FPS on GTX 1650 Super, 10-minute 16-bot memory/crash test: need Windows hardware.
5. Launcher/exe start, 10-minute menu soak, `game.log` review, full offline menu click-through: need Windows.
6. `fork/gameplay_selftest.cpp` and `fork/gunsmith_selftest.cpp` were not compiled in cloud.

## Windows check list

- `git pull` on `main`; run `powershell -ExecutionPolicy Bypass -File game\Get-Source.ps1`; then `game\Build-Frontborne.ps1` (or `Build Frontborne.cmd`).
- Start the launcher, start the game offline (`bin\Frontborne.exe --offline --profile Recruit --console`), stay on the main menu 10 minutes, check `game.log`.
- Offline menu: confirm nine Quick Play/custom mode chips including SEARCH AND DESTROY and CAPTURE THE FLAG; start each mode, complete a match, see HUD objective line and result screen.
- S&D live: confirm no respawn in round, plant/defuse, first to 4 rounds wins; test with Novice/Decent/Godly bots.
- CTF live: confirm both flags at bases, pickup, drop on death, own-team return, capture at own base scores, timed match/score limit ends match; test with Novice/Decent/Godly bots.
- Movement live: bind/use prone (1.0 m/s, stand up), wall jump once per wall, sprint hurdle over low cover; check collision and camera.
- Bots/ranked: confirm ranked rooms still have no bots; review bot objective play in S&D/CTF.
- Visuals: check gun models, ADS centring, reload/swap/melee animations, 14-slot model swapping and real map spawns/performance.

## Files changed

- `game/fork/patches/2973`–`2989`: Protocol, Movement.hpp/.cpp, Rules.hpp/.cpp, Modes.hpp/.cpp, UiLayout, Server Match.hpp/.cpp, Server Modes.cpp, Bots.cpp, Home.cpp, Lobby.cpp, Transitions.cpp, Objectives.cpp, Hud.cpp.
- `game/fork/devcontent/SearchDestroy.hpp`, `CaptureFlag.hpp` (new shared headers) and `game/Get-Source.ps1` copy list.
- `game/fork/phase0_selftest.cpp`, `game/fork/movement_selftest.cpp`, `game/fork/combat_selftest.cpp`.
- `game/tools/qa/qa_runner.py` (phase0 static + movement selftest + selftest).
- `game/README.md` patch count 589.
- Last-time files pushed: `game/data/gunsmith_parts*.json`, `game/tools/gunsmith/gen_gunsmith.py`, selftests, README count.
