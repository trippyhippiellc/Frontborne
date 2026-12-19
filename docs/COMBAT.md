# Frontborne combat: feel, weapon balance and bot tactics (Round 16)

Patches **1340-1349** (new shared header `game/fork/devcontent/Combat.hpp` -> `Shared/Game/Combat.hpp`,
copied by `Get-Source.ps1`; test `game/fork/combat_selftest.cpp`).

All gameplay numbers live in one shared header, `Shared/Game/Combat.hpp`. The client
(`GameWorld.cpp`, `Hud.cpp`), the server bots (`Server/Bots.cpp`) and the self-test call the
same functions, so what the crosshair shows, what a bot aims with and what the tests assert
cannot drift apart. The client still predicts its own movement; health, damage, kills and bot
soldiers stay server-authoritative.

## Before / after at a glance

| Item | Before (head a2cf674 / main) | After (patches 1340-1349) |
|---|---|---|
| M4A1 body TTK, 10 m / 30 m | 4 shots, 0.231 s / 0.231 s (32 dmg, 780 rpm) | 4 shots, **0.250 s / 0.250 s** (26 dmg, 720 rpm) |
| AK-74 / G3A3 / SCAR-H body TTK | 3 shots, 0.171 s (36 dmg, 700 rpm) | 4 shots, **0.300 s** (30 dmg, 600 rpm) |
| G36C body TTK | 4 shots, 0.231 s (32 dmg, 780 rpm) | 5 shots, **0.333 s** (23 dmg, 720 rpm) |
| HK416 / STG44 body TTK | 700/750 rpm, 32/38 dmg: 0.229-0.254 s | **0.257 s** (25 dmg, 700 rpm) / **0.327 s** (30 dmg, 550 rpm) |
| M16A2 / FA-MAS body TTK (held trigger) | 0.185 s / 0.200 s | **0.277 s / 0.267 s** (burst pause adds to the real time) |
| MP5 / P90 body TTK, 10 m / 30 m | 0.212 s / 0.282 s | **0.282 s / 0.353 s** (22 dmg, 850 rpm, falloff) |
| M249 / MG36 body TTK | 3 shots, 0.185 s (34 dmg, 650 rpm) | 4 shots, **0.277 s** (27 dmg, 650 rpm) |
| Head shot multiplier (rifles/SMGs/MG) | 4.0 / 3.6 / 3.4 -> **one shot** | 2.5 / 2.8 / 2.4 -> **two shots** for every tier |
| Sniper rifle (AWP, M200, Dragunov) | one shot chest/head, legs two shots | unchanged: one shot upper body/head, two shots to the legs |
| First shot, still and grounded | random inside the base cone (M4A1 0.105 deg) | **zero cone: exact point of aim** |
| Recoil sideways drift | random side each burst, random 0.5-1.0 factor | fixed per-class pattern (same shot = same kick), first shot no drift |
| Recoil per shot (M4A1) | 0.42 deg up (5.77 max), 14 deg/s recover | 0.34 deg up growing +7 %/shot to 4.2 max, 0.16 deg drift, 16 deg/s recover |
| Spread per shot / max (M4A1) | 0.42 / 4.72 deg | 0.20 / 2.20 deg, closes in under 0.25 s |
| ADS time | exponential tau 0.10 s: 63 % at 0.10 s, 95 % at 0.30 s | **exactly 0.20 s** in and out (`ads_speed` scales it) |
| ADS cone / movement | cone x0.55, speed x0.72 | unchanged numbers, now one shared function (0.55 / 0.72) |
| Scoped sniper cone | hip/sight cone not tightened for the scope | **x0.025** while scoped (0.06 deg) |
| Crouch cone | `spread_crouch` (0.7 x stand from the 2002 table) | 0.62 x stand (e.g. M4A1 0.06 deg vs 0.10) |
| Crosshair bloom | showed 60 % of the shot bloom, soft-followed 0.06 s | ticks sit **exactly at the cone edge**, full bloom at once, closes when the trigger rests |
| Movement speeds (M4A1) | run 673, ADS 484, walk 370, crouch 303, back 552 cm/s | same, plus **landing recovery** (0.18 s at 78 % -> ~525 cm/s) |
| Respawn delay (TDM and respawning modes) | 3.0 s | **2.5 s** (`kRespawnDelay` in `Rules.hpp`) |
| Bot reaction Easy / Normal / Hard | 0.62 / 0.36 / 0.24 s (+-25 %) | 0.60 / 0.34 / 0.22 s (+-25 %), role-adjusted |
| Bot first-aim error / settle to 25 % | 7 / 4 / 2.4 deg; 1.4 / 1.0 / 0.7 s | 3.0 / 3.4 / 2.0 deg; 0.95 / 0.85 / 0.60 s |
| Bot head aim chance | 5 / 15 / 35 % | 4 / 18 / 38 % |
| Bot recoil control | 0 / 45 / 80 % | 0 / 50 / 80 % |
| Bot burst / rest | 0.25/0.45, 0.35/0.30, 0.50/0.18 s | 0.18/0.55, 0.32/0.34, 0.45/0.24 s, role-adjusted |
| Bot ADS | none (hip cone only) | 0.20 s ADS, fires only after the sight is up (`ads >= 0.6`), same cone as the player |
| Bot roles | none | **Rusher** (fast, shorter bursts, straight to the objective), **Anchor** (stages short, holds angle crouched, long bursts, more cover), **Flanker** (side lane cell once, then turns in) |
| Bot cover / reload / lanes | cover only on low health or crowded sniper; reload only when quiet | also falls back to cover on **low ammo** and reloads there; anchor holds a post in TDM; flanker lanes and anchor staging cells come from the map's own nav graph |
| Bot kill time in headless sim (M4A1, 15 m, 60 seeds) | not measured before | **Easy 2.38 s, Normal 1.77 s, Hard 0.99 s** (all seeds kill; accuracy 62/52/62 %) |
| Shared combat math cost | - | **~4 ns** per cone+kick pair (measured by `combat_selftest`); full 60 Hz duel sim ~2 us |

## What the numbers mean

### TTK table (100 HP, body shots, M4A1 at 10 m / 30 m)
| Weapon | RPM | Damage | Body shots | TTK 10 m | TTK 30 m | Head shots |
|---|---:|---:|---:|---:|---:|---:|
| M4A1 | 720 | 26 | 4 | 0.250 s | 0.250 s | 2 |
| AK-74 | 600 | 30 | 4 | 0.300 s | 0.300 s | 2 |
| G3A3 | 600 | 30 | 4 | 0.300 s | 0.300 s | 2 |
| SCAR-H | 600 | 30 | 4 | 0.300 s | 0.300 s | 2 |
| G36C | 720 | 23 | 5 | 0.333 s | 0.333 s | 2 |
| HK416 | 700 | 25 | 4 | 0.257 s | 0.257 s | 2 |
| STG44 | 550 | 30 | 4 | 0.327 s | 0.327 s | 2 |
| M16A2 (3-round burst) | 650 | 26 | 4 | 0.277 s | 0.277 s | 2 |
| FA-MAS (3-round burst) | 900 | 22 | 5 | 0.267 s | 0.267 s | 2 |
| MP5 / P90 | 850 | 22 | 5 / 6 | 0.282 s | 0.353 s | 2 |
| M249 / MG36 | 650 | 27 | 4 | 0.277 s | 0.277 s | 2 |

Rifles and machine guns have no falloff before 30 m (`falloff_start = 3000 cm`). SMGs start
falling off at 18 m (`falloff_min = 0.65`), which gives the 30 m 6-shot value. Burst guns
(M16A2, FA-MAS, AN94, L85A2) also wait for the trigger to be released between bursts, so their
real in-game time is a little longer than the held-trigger row.

Sniper rifles keep the client table's damage (AWP/M200 250, Dragunov 230, PSG-1/M110 200,
DSR-1 220, FR-F2 200), legs x0.35, and head x2.5: one shot to the chest, arms or head, two
to the legs, at 10 m and 30 m.

### Recoil pattern
`combat::recoil_kick(weapon, shot_index, ads)` is deterministic:
- shot 0: full vertical kick, zero sideways drift;
- shots 1..: vertical kick grows by 7 % per shot up to +8 shots (`recoil_up_max` caps the view
  climb in `GameWorld`/`Bots`);
- sideways drift follows a fixed list per weapon class (e.g. rifle `0, +0.30, -0.22, +0.58,
  -0.46, ...`), scaled by `recoil_side` and capped by `recoil_side_max`;
- ADS multiplies both by `0.55` (`kAdsSpreadScale`), the same as spread;
- when the trigger rests the view returns at `recoil_recover` degrees/s (`pitch`) and an
  exponential settle (`yaw`), 2.25x faster while aiming. The pattern index resets after the
  burst pauses (0.15 s, or one fire interval at low RPM).

Client (`GameWorld::fire`) and bots (`Match::bot_fire`) call the same function. The first-person
weapon motion (`wmot_.kick`) receives the same per-shot up/side values as the view kick.

### Spread and the crosshair
`combat::cone_degrees(weapon, state)`:
`base = crouched ? spread_crouch : spread_stand`, `+ shot bloom + moving bloom`, then x air /
run / walk multiplier, x0.025 while scoped, x(1 - 0.45 * ADS), and **0 on a still grounded
first shot**. Bloom (`bloom_after_shot`, `bloom_step`) caps at `spread_max` and closes at
`spread_recover` degrees/s (faster in ADS) once the trigger rests or the feet stop.

The HUD (`Hud.cpp`) draws the ticks at the edge of that exact cone with no smoothing and no
0.6 attenuation: the crosshair gap in pixels equals `tan(cone) / tan(fov/2) * H/2`, so a
bullet can only go where the ticks show. The shot itself leaves along the camera's aim
(`yaw_ + kick_yaw_, pitch_ + kick_pitch_`, the same point the crosshair centre marks) plus a
uniform point inside the cone. On a still first shot the cone is zero, so the bullet lands on
the crosshair centre.

### ADS and movement
- `combat::ads_step` moves the blend linearly and reaches exactly 1.0 (or 0.0) in
  `0.20 / ads_speed` seconds (12 frames at 60 fps). The camera FOV, the weapon pose, the
  movement slow and the cone all use that same `ads_blend_`.
- Movement slow while aiming: 72 %. Run 708 cm/s x weapon `move_speed` (M4A1 673 cm/s), walk
  55 %, crouch 45 %, back 82 %.
- Landing recovery (`Movement.hpp/.cpp`): a landing faster than 250 cm/s sets `land_recover =
  0.18 s`; while it runs, ground movement is 78 % of normal. The client and server bots share
  the same movement code (`simulate_move`).
- Respawn in respawning modes: 2.5 s (`kRespawnDelay`, used by `Match.cpp`).

### Bots
Difficulty tiers come from the room's existing `bot_skill` setting (`Rules.hpp` `BotSkill`:
Easy/Normal/Hard/Target; Target never fires). The numbers live in
`combat::bot_skill_params` and roles in `combat::bot_role_params`:
- **Rusher**: reaction x0.92, error x1.10, burst x0.80, rest x0.90, takes the objective
  directly and hunts.
- **Anchor**: reaction x1.12, error x0.90, burst x1.35, rest x0.85, cover score +700; stages
  up to ~7 m short of the objective and holds the angle (crouched when the enemy is > 9 m), or
  holds a post near its own side's spawns in modes with no objective (TDM / Single Battle).
- **Flanker**: reaction x1.05, error x0.95, burst x1.10, rest x1.05, cover score +400; takes a
  side lane ~8 m off the direct line at 45 % of the way to the objective, then turns in.
- In fights: bots ADS over 0.20 s and only fire after the sight is up; they strafe side to side
  (existing peek/strafe logic), use the shared cone/recoil, pause between bursts, fall back to
  cover on low health, low ammo or a crowded sniper, and reload while covered. They push
  objectives through the existing `Modes.cpp` `bot_mode_goal` (S&D/Team Battle sites and bomb,
  Occupy, Pirate, Battle Royale crates/storm, Team Deathmatch hunts on enemy spawns/last seen).
- CPU: the per-step additions are a few floats (`ads_step`, `bloom_step`, `recoil_recover_step`,
  `cone_degrees`, `recoil_kick`). The lane/staging cell searches happen only when a bot repaths
  (every ~6 s) or when the objective moves. `combat_selftest` measures ~4 ns per cone+kick
  pair on the build machine and ~2 us for a full simulated 60 Hz duel (6 s limit).

## Tests

`game/fork/combat_selftest.cpp` — **47 checks, 0 failures** on the prepared tree (g++ 13.3,
Linux, `-O2`). It covers the TTK table at 10/30 m, head-shot counts, sniper upper-body-only
rule, recoil determinism/climb/drift/ADS/recovery, first-shot accuracy, cone changes
(crouch/ADS/move/air/scope), bloom cap and close time, ADS in/out timing, movement speeds
(run/ADS/walk/crouch/back/landing) through `simulate_move`, respawn delay, and the headless
bot duel for Easy/Normal/Hard and all three roles. Existing tests still pass on the same tree:
`weaponmotion_selftest` 45/45, `rules_selftest` 44/44, `smooth_selftest` 26/26.

Build and run from a prepared game root (after `Get-Source.ps1` on Windows, or the same files
here):

```powershell
# from game\ (Windows, after Build Frontborne.cmd has prepared the tree once)
g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/combat_selftest.cpp `
    Shared/Game/Rules.cpp Shared/Game/DevContent.cpp Shared/Game/Registry.cpp Shared/Game/Shop.cpp `
    Shared/Game/Items.cpp Shared/Game/Wear.cpp Shared/Game/Movement.cpp `
    Shared/Engine/Physics/CollisionMesh.cpp Shared/Engine/Core/Config.cpp Shared/Engine/Core/Strings.cpp `
    Shared/Engine/Core/FileSystem.cpp Shared/Engine/Core/Log.cpp Shared/Engine/Core/Json.cpp `
    Shared/Engine/Core/Xml.cpp Shared/Engine/Core/Time.cpp Shared/Engine/Core/Crypto.cpp `
    -o combat_selftest.exe
.\combat_selftest.exe
```

On Linux (verified here):
```bash
g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/combat_selftest.cpp \
    Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement}.cpp \
    Shared/Engine/Physics/CollisionMesh.cpp \
    Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp \
    -o combat_selftest && ./combat_selftest
```

## What was checked here and what was not

Checked here (Linux, g++ 13.3.0, no MSVC, no GPU):
- All 299 + 10 patches apply cleanly from the pinned upstream base with `Apply-Fork.py`
  (309 files written) and the patched files match the tested tree.
- `combat_selftest` 47/47, `weaponmotion_selftest` 45/45, `rules_selftest` 44/44,
  `smooth_selftest` 26/26.
- `g++ -std=c++23 -fsyntax-only` passes for `Server/Source/Bots.cpp`, `Server/Source/Match.cpp`,
  `Client/Source/Game/World/GameWorld.cpp` and `Client/Source/Game/World/Hud.cpp` against the
  prepared tree and the upstream `vendor/` headers.

Not checked here:
- No MSVC build of `Frontborne.exe` / `FrontborneServer.exe` (Windows-only toolchain and
  VanGUI/D3D libraries); no in-game play test, so the visual side (view-model kick feel,
  crosshair on screen, bot movement on a real map) is unverified by eye.
- The full server tick with 30 Hz bot thinking on a real map was not run on this machine; the
  CPU measurement is the shared combat math and the headless duel model, and the bot path
  additions are O(1) per step plus occasional existing repath searches.
