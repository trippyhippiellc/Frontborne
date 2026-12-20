# Domination (DOM)

Domination is a new team mode (`Mode::Domination`, enum value 14) added in patches 2380-2399.
Two sides fight over three flags, A, B and C. A soldier stands on a flag to capture it. Every
flag a side holds scores one point a second. The first side to the score cap wins, or the side
with the higher score when the clock runs out.

All tunables are in one header: `game/fork/devcontent/Domination.hpp` (copied to
`Shared/Game/Domination.hpp` by `Get-Source.ps1`). The server is authoritative for every rule.

## Values

| Property | Value | Where |
|---|---|---|
| Teams | two (`ModeInfo::teams == true`) | `Shared/Game/Rules.cpp` |
| Flags | 3 (A, B, C), `kFlagCount` | `Domination.hpp` |
| Flag radius | 600 cm (6 m), flat (XZ) distance, `kFlagRadius` | `Domination.hpp` |
| Flag height | 300 cm up or down (one floor), `kFlagHeight` | `Domination.hpp` |
| Capture time (neutral flag) | 10 s with one soldier, `kCaptureSeconds` | `Domination.hpp` |
| Neutralise time (enemy flag) | 6 s with one soldier, `kNeutraliseSeconds` | `Domination.hpp` |
| Crowd bonus | +25 % speed per extra soldier, up to 4 soldiers, `kCrowdBonus`, `kCrowdMax` | `Domination.hpp` |
| Contested | both sides inside: progress frozen (speed 0) | `Domination.hpp` |
| Decay (nobody inside) | 0.5x the rate, `kDecayFactor` | `Domination.hpp` |
| Score tick | every 1 s, `kScoreTickSeconds` | `Domination.hpp` |
| Points | +1 per held flag per second, `kPointsPerFlag` | `Domination.hpp` |
| Score cap | default 200, range 50..250 in steps of 25 (`goal_label` "Points") | `Rules.cpp`, `Domination.hpp` |
| Time limit | default 10 minutes (600 s) | `Rules.cpp`, `Domination.hpp` |
| Respawn | yes, same delay as Team Deathmatch | `Server/Source/Match.cpp` |
| Rounds | no, one long game | `Rules.cpp` |
| Scorestreaks | none for Domination | `Rules.cpp` (`streaks_mode`) |
| Scoreboard columns | "Caps" and "Defends" | `Rules.cpp`, `Hud.cpp` |
| Maps | every map that offers Team Deathmatch (not Horror, Horror 2, the Pirate Ship) | `Shared/Game/Modes.cpp` |
| Menu label | "Domination" (short name "DOM") | `mode_info` |
| Bot claims | at most 2 bots per flag, `kMaxBotAttackers` | `Domination.hpp` |
| Bot stop distance | 75 % of the radius (450 cm), `kBotStopFraction` | `Domination.hpp` |
| Fallback flag spread | 1800 cm from the map centre, `kFallbackSpread` | `Domination.hpp` |

## Capture rules (`dom::step_flag`)

- **Who counts.** A living soldier inside the flag's radius counts. Flat distance only: line of
  sight is not needed, and a soldier up to 300 cm higher or lower still counts.
- **Single capture.** One soldier takes a neutral flag in 10 s.
- **Multiple soldiers.** Two soldiers take 8 s (1.25x), three 6.67 s (1.5x), four or more
  5.71 s (1.75x). More than four adds nothing.
- **Contested.** If at least one soldier of each side is inside, the flag is contested and the
  progress is frozen. `ObjectiveNow::state` is 1 while contested.
- **Neutralise first.** A soldier on an enemy-held flag makes it neutral first (6 s), then
  captures it from neutral (10 s). `FlagNeutralised` is sent when it becomes neutral;
  `FlagCaptured` when it is owned.
- **Defending.** A soldier of the owning side on its own flag pushes an enemy take back to 0.
- **Nobody inside.** Progress falls back at half rate (`kDecayFactor`); at 0 the taker is
  cleared.
- **Another side arrives.** A partial take by one side is lost when the other side steps in
  (progress restarts at 0 for the new taker).

The server runs this maths only for flags in Domination (`Match::dom_tick`, called from
`mode_tick`).

## Scoring and the end of the match

- **Ticks.** Every second (`kScoreTickSeconds`) each side gets `tick_points(flags_held)` points:
  +1 per flag it holds. The server calls `send_score()`, so the existing score fields and the
  top bar carry the running score.
- **Cap.** The match ends when either side reaches the room's score cap (`dom::cap_reached`,
  checked in `Match::check_round`). A cap of 0 is a practice game with no cap.
- **Timer.** When the room's clock runs out, the match ends through the existing timer path.
- **Winner.** `Match::finish` uses `dom::winner(red, blue, red_flags, blue_flags)` for
  Domination: the higher score wins; on a tie, the side holding more flags wins; a tie in both
  is a draw (`Team::None`, `MatchOver::winner = Team::None`, no winning side). The result screen
  reuses the existing screen.

## Flag placement

The flags come from the map's places named `dom_a`, `dom_b` and `dom_c` (read by
`Server/Source/Maps.cpp` into `ServerMap::dom_points`, using `dom::named_flag_index`).

If a map has no such places, the server falls back (`dom::fallback_flags`):

- **B** stands on the map centre.
- **A** and **C** stand 1800 cm either side of the centre, mirrored across the main lane (the
  flat direction from the red spawn centroid to the blue spawn centroid).
- Each point is then snapped to a walkable stand cell (`stand_cell` within 0.75x the radius).
  If no walkable cell is found the raw point is used.

The flags are placed at round start (`mode_round_start`) and reset with the match.

## Bots

Bots reuse the existing server bot AI (`Server/Source/Bots.cpp`, `Shared/Game/BotNav.hpp`).
In Domination `bot_goal` always asks for the objective (no hunting fallback).

- **Role by id.** `dom::bot_role(id)` is `id % 3`:
  - **Attack** (a third): the enemy-held flag nearest the bot.
  - **Defend** (a third): one of its own flags.
  - **Push** (a third): the neutral flag.
  If the role's flags are all claimed, `role_preference` falls back to the next useful owner
  (Attack: neutral, then own; Defend: neutral, then enemy; Push: enemy, then own).
- **Claims.** A bot claims the flag it goes to in `Player::dom_flag`. `dom::pick_flag` counts
  the claims of other living bots on the same side and skips any flag that already has
  `kMaxBotAttackers` (2) claims. With all three flags full a bot gets -1 and keeps fighting
  near the objective; no flag ever gets more than two bots on purpose. A dead bot's claim is
  not counted, and a bot re-picks on every goal check. All claims are cleared at round start.
- **Movement.** The bot walks a `BotNav` path to the flag's stand cell and stops when inside
  75 % of the flag's radius (`dom::bot_stop_inside`).
- **Defend medal.** A kill on an enemy who died inside the killer's own held flag counts as a
  defend (`extra[1]` on the score row, `FlagDefended` event). Every soldier of the capturing
  side inside the radius when a flag is captured gets a cap (`extra[0]`).

## Mode events and feedback

Existing `ModeEvent` messages carry three new kinds (`Shared/Game/Modes.hpp`), with `value` =
flag index and `team` = the acting side:

| Kind | When | HUD |
|---|---|---|
| `FlagCaptured` | a flag is taken | feed note "Flag A captured by your team/the enemy", banner "FLAG A CAPTURED/LOST", objective cue, capture medal |
| `FlagNeutralised` | an enemy flag becomes neutral | feed note, objective cue |
| `FlagDefended` | a defender kills an enemy on its own held flag | feed note; `SPECIALPOINT` effect and sound for the defender |

## HUD and menus

All HUD work stays in the existing HUD code (`HudFeedback.hpp` helpers, `World/Objectives.cpp`,
`World/Hud.cpp`). No new draw pass and no per-frame allocation.

- **Minimap.** Each flag is a letter A/B/C in its state colour: your side's colour (yours),
  the other side's colour (theirs), dim (neutral), warn colour, flashing (contested).
- **3D marker.** The flag's letter over the point in the same state colour.
- **Objective block.** A compact score strip `RED 42   :   38 BLUE`, three round flag pips
  A/B/C in their state colour with a take-progress ring when a side is taking the flag, and
  your capture bar while you are alive and inside a flag's radius (`Capturing flag A`,
  `Neutralising flag B`, `Defending flag C`, `Contested: flag A`).
- **Scoreboard (Tab).** Two team halves with the usual columns plus CAPS and DEFENDS.
- **Top bar.** The existing red/blue score display (as Team Deathmatch) and the clock.
- **Loading screen.** `DOMINATION` (patch 2397 adds the label to
  `join_mode_label` in the prepared `Client/Source/Game/Screens/Transitions.cpp`).
- **Quick Play chip.** Home > Quick Play has five chips now: Team Deathmatch, Team Battle,
  Domination, Free-for-All, Sniper. Domination uses the team-size selector (2 to 5) and starts
  a This PC match of 2 x (team size + 1) seats, or queues the `dom` Quick Play queue when signed
  in. `UiLayout.hpp` has a fifth `Play::mode` slot (third row, left column).
- **Lobby.** The mode description explains the three flags and the scoring.

## Service

- `service/matchmaking.py`: `dom` is in `QUICK_MODES`, named "Domination".
- Teams: a join with `mode: "dom"` and `team_size` 1 is refused with HTTP 400
  ("Domination is a team mode: team size must be 2 to 5."). Team size 2..5 is accepted.
- Seat fill: `quick_max_players("dom", team_size)` = `2 * (team_size + 1)` (6 seats at team
  size 2, 12 at team size 5). Humans alternate sides (`i % 2`), bots fill the rest.
- Test: `service/test_domination.py`.

## Protocol

`kProtocolVersion` stays 39: it was already 39 on `main` (Gunsmith, patch 2270), so Domination
does not bump it. No new message and no new field is added: `Mode::Domination = 14`,
`Objective::Flag = 14` and the three `ModeEventKind` values travel in existing bytes
(`RoomSettings::mode`, `ModeState` objective records, `ModeEvent`). An older peer that read 14
as an unknown mode would fall back to team 0, which is why both sides must run the same
protocol number. Patch 2380 only adds the enum value; the long protocol comment line is
unchanged (39 already covers the release).

## Files and patches

New and changed repo files:

- `game/fork/devcontent/Domination.hpp` (new) -> `Shared/Game/Domination.hpp` (copied by `Get-Source.ps1`)
- `game/fork/domination_selftest.cpp` (new)
- `game/service/test_domination.py` (new), `game/service/matchmaking.py`
- `game/Get-Source.ps1` (copies `Domination.hpp`), `game/README.md` (patch count)
- `game/docs/DOMINATION.md` (new), `game/docs/MODES.md`, `game/fork/README.md`
- `game/fork/patches/2380..2399`

Patches 2380-2399:

| Patch | File | Change |
|---|---|---|
| 2380 | `Shared/Game/Rules.hpp` | `Mode::Domination = 14` |
| 2381 | `Shared/Game/Rules.cpp` | `mode_info` row for Domination |
| 2382 | `Shared/Game/Modes.cpp` | `mode_offers` group (like TDM) |
| 2383 | `Shared/Game/Modes.hpp` | `Objective::Flag`, three `ModeEventKind` values |
| 2384 | `Server/Source/Match.hpp` | `Player::dom_flag`, `dom_tick`, `flags_held`, `dom_next_tick_` |
| 2385 | `Server/Source/Match.cpp` | cap check and winner tie-break for Domination |
| 2386 | `Server/Source/Modes.cpp` | flag placement, `dom_tick`, events, defend stat, bot goal, state send |
| 2387 | `Server/Source/Bots.cpp` | bots always go for the objective in Domination |
| 2388 | `Server/Source/Maps.hpp` | `ServerMap::dom_points` |
| 2389 | `Server/Source/Maps.cpp` | read `dom_a/b/c` places |
| 2390 | `Server/Source/Server.cpp` | `modes_off` help lists DOM |
| 2391 | `Client/Source/Game/World/Hud.cpp` | scoreboard tab + CAPS/DEFENDS labels |
| 2392 | `Client/Source/Game/World/Objectives.cpp` | events, feed, banner, score strip, flag pips, capture bar, markers, minimap |
| 2393 | `Client/Source/Game/Screens/Home.cpp` | Quick Play chip, key `dom`, landing subtitle |
| 2394 | `Client/Source/Game/Screens/Lobby.cpp` | mode description |
| 2395 | `Shared/Game/HudFeedback.hpp` | `FlagLook`, `flag_look`, `dom_score_text`, `dom_cap_caption` |
| 2396 | `Shared/Game/UiLayout.hpp` | fifth `Play::mode` chip slot |
| 2397 | `Client/Source/Game/Screens/Transitions.cpp` | `DOMINATION` loading label |
| 2398 | `fork/ui_layout_selftest.cpp` | checks the fifth chip |
| 2399 | `fork/ffa_selftest.cpp` | protocol check accepts 38 or later (main is at 39 since Gunsmith) |

## Tests and checks

Run from a prepared tree (`Get-Source.ps1` or `Apply-Fork.py`):

- `fork/domination_selftest.cpp`: 117 checks, 0 failed. Covers the mode entry, room sanitize,
  game type selector, map offers, protocol value, capture maths (single, multiple, contested,
  neutralise, decay, defender push-back, mixed takers), radius, scoring ticks, cap, timer end,
  tie-break, fallback placement, flag letters and names, bot roles, picks and the 2-claim limit,
  and that existing modes are unchanged.
- `g++ -std=c++23 -fsyntax-only -IShared -IServer/Source -Ivendor/SFSDK/include` passes for
  `Server/Source/{Modes,Match,Bots,Maps,Server}.cpp`; with `-IClient/Source` it passes for
  `Client/Source/Game/World/{Hud,Objectives}.cpp` and
  `Client/Source/Game/Screens/{Home,Lobby}.cpp`.
- `python3 -m unittest discover -s . -p "test_*.py"` from `game/service`: 53 tests, OK
  (includes `test_domination.py`).
- Existing C++ self-tests re-run on the same tree, all passing: `hud_selftest` 54, `matchrules_selftest`
  69, `weaponmotion_selftest` 45, `deathcam_selftest` 60, `ui_layout_selftest` 4323 (includes the
  fifth Quick Play chip), `hud_v2_selftest` 1912, `minimap_selftest` 70, `perf_selftest` 244,
  `perf_round2_selftest` 12, `feedback_selftest` 127, `transitions_selftest` 1000,
  `rules_selftest` 44, `ffa_selftest` 79, `bot_modes_selftest` 92, `combat_selftest` 47,
  `smooth_selftest` 26, `movement_selftest` 76, `map_nav_test` 58, and
  `fork/consistency_check.py` 326 checks, 0 failed.

## Not verified

- **No Windows build and no in-game play test.** No MSVC/Windows run and no client or server
  run happened here, so the HUD layout, markers, minimap colours, audio cues, bot movement on
  real maps and the feel of the capture times are not seen in play. These need a Windows build
  and a match on each map family.
- No real-map navigation run for Domination paths (the existing `map_nav_test` covers the nav
  graphs, not the Domination goal code).
- Flag placement from `dom_a/b/c` places is not exercised by a real map here (no map in the
  repo has those places yet); the fallback placement is tested in `domination_selftest`.
- No balance tuning: the 10 s / 6 s / +25 % / +1 per second values are the starting numbers.
