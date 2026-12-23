# Agent 2 — Gameplay simulation, movement and mechanical accuracy

- Repository: https://github.com/trippyhippiellc/Frontborne, branch `main`.
- Starting commit: `f97ffe0253d8ef24265c70c5061e26bc773ac7dc`.
- Work branch: `freebuff/28e4bce64578fc9fe578af56`.
- Workspace: Linux cloud VM, g++ 13.3.0. No MSVC, no GPU, no game data folder, no Windows client.
- Owned tracked files: `game/Shared/Game/AimAssist.hpp`, `Training.hpp`, `VisionScan.hpp`, this file.
- Owned new patches: `2700`–`2799`. New patches in this workstream: `2700`–`2703`.

## Status labels used

`NOT STARTED`, `PARTIALLY IMPLEMENTED`, `IMPLEMENTED`, `STATICALLY VERIFIED`, `COMPILED`,
`RUNTIME VERIFIED`, `INTEGRATION VERIFIED`, `BLOCKED`, `COMPLETE`.

`RUNTIME VERIFIED` below means a headless Linux server/movement test ran. It does not mean the
Windows client or a networked multiplayer session ran.

## 1. Source inventory

The gameplay tree was reconstructed from the pinned OpenSF archive plus all fork patches through
`2573`, then re-checked after adding `2700`–`2703`. The authoritative mode list is
`Shared/Game/Rules.hpp` `enum class Mode` and `Shared/Game/Rules.cpp` `mode_info()`: 17 modes.

| # | Mode | Teams | Rounds | Respawn | Win rule (source) | Status |
|---|---|---|---|---|---|---|
| 0 | Team Battle | yes | yes | no | rounds; map mission elimination/blast/capture/escape/dual | STATICALLY VERIFIED |
| 1 | Team Deathmatch | yes | no | yes | team points | STATICALLY VERIFIED |
| 2 | Single Battle | no | no | yes | player kills | STATICALLY VERIFIED |
| 3 | Sniper Mode | yes | no | yes | team kills, sniper primaries only | STATICALLY VERIFIED |
| 4 | Capture the Captain | yes | yes | yes | captain down ends round | STATICALLY VERIFIED |
| 5 | Captain Mode | yes | yes | yes | captains down / remaining captain health | STATICALLY VERIFIED |
| 6 | Horror Mode | yes | yes | no | zombies spread; humans survive or are eliminated | STATICALLY VERIFIED |
| 7 | Training | no | no | yes | none; range targets, unlimited reserve, no stats | COMPILED (shared helpers) |
| 8 | Team Slayer | yes | no | yes | team points; rage, killer marked, magazines | STATICALLY VERIFIED |
| 9 | Occupy | yes | yes | no | capture consoles or deliver sample | STATICALLY VERIFIED |
| 10 | Horror Mode 2 | yes | yes | no | undead classes, supplies, girl objective | STATICALLY VERIFIED |
| 11 | Pirate Mode | yes | no | yes | strongholds score, treasure, cannons | STATICALLY VERIFIED |
| 12 | Battle Royale | no (squads optional) | no | no | last standing; zone, crates, downed/revive | RUNTIME VERIFIED (headless BR bot-crawl test only) |
| 13 | Free-for-All | no | no | yes | player kills; every soldier hostile | COMPILED (existing `ffa_selftest`, not re-run this pass) |
| 14 | Domination | yes | no | yes | three flags; points per held flag per second | RUNTIME VERIFIED (headless server capture test) |
| 15 | Kill Confirmed | yes | no | yes | team points from dog tags; confirms/denies | RUNTIME VERIFIED (headless server tag-drop test) |
| 16 | Gun Game | no | no | yes | weapon ladder, one kill up, knife kill wins | COMPILED (existing `gungame_selftest` not re-run this pass) |

### Gameplay rule modules read or exercised

- Shared rules: `Rules.hpp/.cpp`, `Modes.hpp`, `MatchRules.hpp`, `Combat.hpp` (ADS, recoil, bloom,
  hit damage, bot skill/role), `Movement.hpp/.cpp` (hull, run/walk/crouch, jump, air control,
  friction/acceleration, slopes/stairs, ladders, slide, tactical sprint, mantle, spawn settle,
  fall damage), `Domination.hpp`, `KillConfirmed.hpp`, `GunGame.hpp`, `BotModes.hpp`, `BotNav.hpp`,
  `Navigation.hpp`, `Frag.hpp`, `Throwables.hpp`, `Ballistics.hpp`, `SoldierHit.hpp`,
  `Smoothness.hpp` (fixed step, interpolation), `VisionScan.hpp`, `AimAssist.hpp`, `Training.hpp`.
- Server rules: `Server/Source/Modes.cpp` (mode init/spawn/kill/damage/round end/tick, Domination,
  Kill Confirmed, Gun Game, Battle Royale, Horror, Pirate, Occupy), `Match.cpp` (input validation,
  shooting/reload/ammo, grenades, damage/kill/assists, fall tracking, round/phase timers, scoring,
  vision, snapshots, reconnect/leave), `Bots.cpp` (30 Hz fixed bot step, think/fire/crawl, objective
  goals), `Maps.cpp`.
- Client prediction/aiming: `Client/Source/Game/World/GameWorld.cpp` (fixed 120 Hz movement
  accumulator, the same rate as the server tick (patches 2604-2608); ADS/scope, fire/reload,
  slot switching, recoil/spread, hit traces, aim assist hooks)
  and `Hud.cpp` (crosshair). Client is reconstructed/untracked, so no client change was made.
- Owned headers inspected: `AimAssist.hpp`, `Training.hpp`, `VisionScan.hpp`. No confirmed defect
  found in them. `VisionScan::mask_unseen` deliberately keeps hidden enemy positions with
  `kFlagRadar`; `perf_round2_selftest` asserts that contract and the client uses `p.radar` only, so
  it was not changed.

## 2. Defects found and fixed

### 2700 / 2701 / 2702 — Domination capture progress never advanced

- File: `Server/Source/Modes.cpp` `Match::dom_tick`, `Server/Source/Match.hpp`.
- Cause: `Match::mode_tick(now)` sets `next_tick_ = now` before calling `dom_tick(now)`. `dom_tick`
  computed `dt = clamp(now - next_tick_, 0, 0.25)`, which was always zero. Flags could not be
  captured, neutralised, or progressed.
- Fix: dedicated `dom_last_tick_` timestamp in `Match`, reset in `mode_round_start(now)`, updated at
  the end of each `dom_tick`. Capture now integrates real server tick time.
- Status: RUNTIME VERIFIED (headless server capture in `gameplay_selftest`, 51 checks, 0 failed).

### 2702 — Domination bots counted enemy bots' flag claims

- File: `Server/Source/Modes.cpp` `Match::bot_mode_goal`, Domination branch.
- Cause: claim counting looped over every living bot without checking the bot's team. Enemy bots'
  claims blocked a side's bots from choosing flags.
- Fix: count only bots with `o.team == p.team`.
- Status: STATICALLY VERIFIED (code change; no dedicated multi-team bot-claim test yet).

### 2702 — Kill Confirmed dropped no tag on falls or team kills

- File: `Server/Source/Modes.cpp` `Match::mode_kill`, Kill Confirmed branch.
- Cause: tag drop used `suicide = attacker.id == victim.id || (flags & kKillTeam)`. A fall is
  reported as `attacker == victim` with `kKillFall`, and a team kill carries `kKillTeam`. Both were
  treated as suicides. `KillConfirmed.hpp` and `docs/KILL_CONFIRMED.md` say every death except a
  genuine self-kill drops a tag.
- Fix: `tag_suicide = attacker.id == victim.id && !(flags & kKillFall)`. Enemy kills, team kills and
  falls drop tags; a genuine self-kill still drops none.
- Status: RUNTIME VERIFIED (`gameplay_selftest`: fall, team kill, self-kill; existing
  `killconfirmed_selftest`: 61 checks, 0 failed).

### 2703 — Downed Battle Royale bots crawled at 150x run speed

- File: `Server/Source/Bots.cpp` `Match::bot_crawl`.
- Cause: `simulate_move` takes a scale on `MovementDef::run_speed`, but `bot_crawl` passed
  `float(kBrCrawlSpeed)` (150.0f) as the scale. Speed became `708 * 150 = 106,200 cm/s` (35.4 m per
  30 Hz bot step) instead of 150 cm/s.
- Fix: pass `float(kBrCrawlSpeed) / std::max(1.0f, move_def_.run_speed)` as the scale, so the
  simulated speed is `run_speed * (150 / run_speed) = 150 cm/s`.
- Status: RUNTIME VERIFIED (`gameplay_selftest`: live BR match with a downed bot and standing
  squadmate, 12 bot steps at 30 Hz moved 55.53 cm, about 139 cm/s including acceleration ramp; old
  code moved metres per step).

### 2701 — Test helper `Match::test_place` now sets `MoveState::on_ground`

- `test_place` sets `p.move.origin = feet` but did not set `p.move.on_ground` from the `flags`
  argument. Headless tests placing a bot with `kFlagOnGround` left it airborne, so the movement
  ground probe could fail. Test hook only; no production rule change.
- Status: COMPILED (used by `gameplay_selftest`).

## 3. Movement and frame-rate verification

No production movement bug was confirmed in `Movement.cpp`; the shared mover already matches the
client prediction and server bot simulation. Client player movement runs a fixed 120 Hz accumulator
(`GameWorld.cpp`, patches 2606-2608), the same rate as the server tick; bots run a fixed 30 Hz
accumulator (`Bots.cpp` `bot_step_`), so render frame rate does not change the simulation step
sequence.

`fork/gameplay_selftest.cpp` now measures the shared mover at 30, 60, 90, 120, 144, 165, 240 and
1000 Hz (flat floor, M4A1-like scale 0.95):

- 1 s run distance: 657.33 cm (30 Hz) down to 644.52 cm (1000 Hz); spread 12.8 cm.
- Jump apex: 118.44–118.47 cm at all rates.
- Slide distance after run-up: 412.76 cm (30 Hz), 402.44 (60), 402.79 (90), 402.94 (120), 400.70
  (144), 401.05 (165), 400.39 (240), 398.46 (1000); spread 14.3 cm.
- Fixed 120 Hz accumulator (matching the server tick) fed 3.61 s of input at each render rate:
exactly 433 steps at every rate and the same final position within 1e-3 cm.
- A raw variable-dt loop still shows small discretisation differences (the numbers above). The
  shipped client does not use raw render dt for player movement; it uses the fixed-step accumulator.
  This is reported, not hidden.

Movement edge cases reviewed in source: diagonal normalisation, air control, friction/accel,
ground probe, step-up/stairs, slope clipping, ladders, mantle/slide server checks, fall tracking,
spawn settle, camera eye/duck/tuck values. No change made where no defect was proven.

## 4. Input, aiming, combat review notes

- `AimAssist.hpp`, `Training.hpp`, `VisionScan.hpp`: reviewed, no change needed.
- Client ADS/scope/fire/reload/slot switching reviewed in `GameWorld.cpp`: cooldown overshoot,
  reload timing, scope hold/toggle, draw time, spread/recoil reset on slot change look consistent.
  No client change made (file is outside tracked ownership and needs client runtime to verify).
- Server `Match::on_message` `Msg::Shoot` reviewed: ammo/reload authority, rate limit, finite-number
  checks, range checks, pellet cap, hit re-check against server map/body, wall penetration, kill
  attribution and assists look consistent with the documented rules.
- Suspected anti-cheat hole (not fixed here, see Coordination): `Msg::Shoot` finds a carried slot by
  weapon id but does not require that slot to equal `me->hand`; a modified client could report a
  shot with a carried weapon that is not in hand. `Msg::Throw` similarly finds a carried grenade by
  weapon id instead of the hand slot. This belongs to server anti-cheat/protocol ownership.

## 5. Commands run and results

All commands from `/workspace/chats/28e4bce64578fc9fe578af56/game` on the reconstructed Linux tree.

### New test: `fork/gameplay_selftest.cpp`

```
g++ -std=c++23 -O2 -IShared -IServer/Source -Ivendor/SFSDK/include -Ivendor -Ivendor/stb \
  fork/gameplay_selftest.cpp \
  Server/Source/{Accounts,Bots,Content,Maps,Match,Modes,Server,Shop,Social,Staff,TvasLink}.cpp \
  $(find Shared/Game -name '*.cpp' | sort) \
  $(find Shared/Engine -name '*.cpp' ! -name 'CrashHandler.cpp' ! -name 'Embedded.cpp' | sort) \
  $(find Shared/SF -name '*.cpp' | sort) \
  $(find vendor/SFSDK/src -name '*.cpp' | sort) \
  -o /tmp/fbtests/gameplay_selftest -pthread
/tmp/fbtests/gameplay_selftest
```

Result: build exit 0; `51 checks, 0 failed`, exit 0. Covers Domination server capture, Kill
Confirmed tag drops, BR downed bot crawl, and movement frame rates.

### Existing tests re-run

- `fork/movement_selftest.cpp`: build exit 0, `76 checks, 0 failed`.
- `fork/bot_modes_selftest.cpp`: build exit 0, `92 checks, 0 failed`.
- `fork/killconfirmed_selftest.cpp`: build exit 0, `61 checks, 0 failed`.
- `fork/domination_selftest.cpp`: build exit 0; `117 checks, 1 failed`. The failure is a stale
  tracked assertion expecting `kProtocolVersion == 39` while `Rules.hpp` is 40 (Kill Confirmed/Gun
  Game patch); it is not caused by this workstream and the file was not changed.
- `fork/combat_selftest.cpp` (earlier in this workstream, before server patches): 47 checks, 0
  failed; `fork/smooth_selftest.cpp`: 26 checks, 0 failed.
- `python3 fork/consistency_check.py`: `335 checks, 3 failed`. Two failures are the pre-existing
  `README.md` patch count (516, stale before this workstream; `fork/patches/` has 551 files after
  rebasing on `origin/main` `4516195`, which added Agent 3's `2600`–`2605` and `2800`–`2807` and
  Agent 5's `2950`–`2955` patches). One failure is `every kCues WAV file exists (run gen_audio.py
  and audio_music.py)`; WAVs are generated audio assets and are not created by this workstream
  (hard rule: no audio asset generation). `README.md` itself was not changed to avoid a conflict
  with the other agents' patch count updates.

### Patch application check

Applied `2700`–`2703` with the project's own `fork/Apply-Fork.py` parser and `apply_patch` to the
pre-change copies of `Server/Source/{Match.hpp,Match.cpp,Modes.cpp,Bots.cpp}`. All four reported
`patched ...`; the resulting files were byte-identical to the working tree versions.

Follow-up on latest main `34167e5`: patch `2701` hunk 2 was regenerated. Its context now keeps
the blank line between `}` and `// A bullet ...` (old 7 lines, new 43 lines). Checked against the
unpatched base `Server/Source/Match.cpp`:

- `patch -p1 --dry-run < fork/patches/2701-Server_Source_Match.cpp.patch` -> `checking file
  Server/Source/Match.cpp`, exit 0; real apply also exit 0 and the added test-hook block matches
  the working tree exactly.
- `Apply-Fork.py` `apply_patch` on the same base -> `patched Server/Source/Match.cpp`, `True`.

### 120 Hz documentation correction

Client movement now uses the fixed 120 Hz step (patches 2606-2608), matching the server tick.
Updated `docs/MOVEMENT.md` (mantle and jump airtime tick values, plus a note that the client
step matches the server tick) and `fork/gameplay_selftest.cpp` (comments and fixed-step
accumulator test now use 1/120 s, 3.61 s input = 433 whole steps at 30..1000 Hz). Movement
aitrime measured at 120 Hz is 0.650 s. Re-ran both tests after the change: `movement_selftest`
76 checks, 0 failed; `gameplay_selftest` 51 checks, 0 failed.

After rebasing on `origin/main` `4516195`, Agent 3's `2800`/`2801` patches were applied on top of
`2700`/`2701` in `Server/Source/Match.{hpp,cpp}`. The combined tree compiled and
`/tmp/fbtests/gameplay_selftest` again reported `51 checks, 0 failed`.

### Commit

One commit on top of `origin/main` `4516195`: `Agent 2: fix Domination capture, Kill Confirmed tag
drops, BR bot crawl and add gameplay simulation test`. It changes six files: `AGENT2.md`,
`fork/gameplay_selftest.cpp`, and patches `2700`–`2703`. The final SHA is in the push report.

## 6. Coordination

- `README.md` patch count is stale at 516 while `fork/patches/` has 551 files after the rebase.
  This was already stale before this workstream; update the two count lines when merging all
  agents' patches.
- `fork/domination_selftest.cpp`: its tracked assertion still expects `kProtocolVersion == 39`
  while `Shared/Game/Rules.hpp` has 40 (Kill Confirmed/Gun Game patch). Not changed here; protocol
  ownership remains Agent 3. Changing that assertion to 40 makes the test pass (117 checks, 0
  failed in this workspace).
- `README.md` and `fork/README.md` were not changed here, to avoid conflicts with other agents.
- `Server/Source/Match.cpp` test hooks (`test_kill`, `test_extra`, `test_flag_owner`,
  `test_flag_pos`, `test_dog_tags`, `test_team_score`, `test_position`) and `Match.hpp` declarations
  were added for `gameplay_selftest`. They do not change protocol or production behavior.
- Suggested server anti-cheat follow-up for Agent 3: in `Msg::Shoot` non-grenade path require
  `carried_slot == int(me->hand)` (after the server's own hand adjustment), and in `Msg::Throw`
  require the grenade slot to be the current throwable slot. Not changed here to avoid conflicting
  with Match/protocol ownership and without a client runtime test.
- `fork/domination_selftest.cpp` and other tests are tracked; other agents should not overwrite the
  protocol-version expectation back to 39.
- Docs/README claims: Battle Royale source spawns with `kNoLoadout` (bare hands; loot only) even
  though some prose mentions a knife; source was treated as authoritative.
- `Shared/Game/AimAssist.hpp`, `Training.hpp`, `VisionScan.hpp` unchanged.

## 7. Blocked on Windows / hardware / unavailable data

- MSVC / `cl` build and Windows launcher/build scripts (`Build Frontborne.cmd`, `Get-Source.ps1`)
  were not run. Only Linux g++ 13.3 headless builds ran.
- Windows client runtime, rendering, camera sync, HUD crosshair alignment, controller dead zones,
  input buffering/focus/cancellation, key rebinding UI, and actual ADS/scope feel were not run in a
  window or with a GPU.
- Networked multiplayer (client/server sockets, reconnect, spectator, reward submission, return to
  lobby, next-match init) was not run end to end. Server rules were exercised only through the
  headless `Match` test harness with a fake map.
- Full map geometry, nav meshes, model/hit meshes, audio and game data were not available in this
  workspace; bots, modes and hit registration were verified only with fake collision/nav data where
  the test allowed it.
- `consistency_check.py` audio WAV check needs generated audio assets; not run per asset rule.

## 8. Commit / push record

- Earlier workstream commit: `0e813386fd88a5374f6e419816d415ca7fede2c9` (tree
  `12cfc7b741280801d2db34cdd359ba206844f421`), now in `origin/main` history.
- Follow-up commit on latest main `34167e58c612b8229009b84bea55120751187e68`: fixes patch `2701`
hunk 2 context and corrects the 64 Hz client notes to 120 Hz (server tick). The final SHA is in
the push report.

Before each push, fetch `origin/main`; if it moved, rebase, re-run the checks, then push without
force.
