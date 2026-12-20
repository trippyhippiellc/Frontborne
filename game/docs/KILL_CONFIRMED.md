# Kill Confirmed (KC, patches 2540-2562)

Kill Confirmed is a new team mode (`Mode::KillConfirmed`, enum value 15). Every fallen soldier
drops a dog tag where he fell. Picking up an enemy tag confirms the kill for your side; picking up
your own side's tag denies the enemy. First side to the confirm goal wins, or the higher score when
the 10 minute clock runs out. Soldiers respawn.

Kill Confirmed is a team mode only. The mode list does not define a teamless Kill Confirmed
variant (no separate enum), so there is no solo queue; This PC and the service require a team
room of 2 to 5 players a side.

## Rules and exact values

All tunables are in one header, `Shared/Game/KillConfirmed.hpp` (`namespace lsf::kc`).

| Rule | Value |
|---|---|
| Teams | Red vs Blue, respawn on |
| Tag drop | Every enemy kill, team kill or fall drops a tag at the body (`tag_drops`: no tag for suicide) |
| Tag lifetime | **10 s** (`kTagLifetimeSeconds = 10.0f`); timed out tags send `DogTagExpired` and are removed |
| Pickup | Automatic on the server when a living, loaded, non-observer soldier is within **150 cm** horizontally and **120 cm** vertically (`kTagPickupRadius`, `kTagPickupHeight`); no new message |
| Enemy tag (red) | Confirms the kill: **+1 team score**, **+1 collector score**, **+1 Confirms** column (`kConfirmPoints = kPlayerPoints = 1`) |
| Own tag (blue) | Denies the enemy: **+1 team score** for the collector's side, **+1 collector score**, **+1 Denies** column (`kDenyPoints = 1`) |
| Score cap | Default **75**, selectable **25..200** in steps of **25** (`goal_min/max/step`, `GoalKind::TeamPoints`) |
| Time limit | Default **10 minutes** (`kMinutesDefault = 10`) |
| Live tag cap | **24** (`kMaxLiveTags = 24`); at 24 tags the tag with the least time left (oldest) is evicted when a new one drops |
| Win | First side to the score cap; otherwise the higher score at time up; level score is a draw |
| Allocations | No per-frame allocation: tick scans the fixed cap of 24 tags, `objs_` is reserved to 128 at round start, HUD strings use stack buffers |

The server is authoritative: kills drop the tag in `Match::mode_kill` (Server/Source/Modes.cpp),
`Match::kc_tick` handles expiry and pickup each tick and sends the existing `Score` message plus a
`ModeEvent` (`DogTagConfirmed`, `DogTagDenied`, `DogTagExpired`). Client score is never trusted.

## Tags and HUD

- **World marker:** text marker `TAG <seconds>` at the tag, red for an enemy tag (confirm) and blue
  for your own side's tag (deny). It reuses the existing world label marker path; no new renderer
  path and no new model asset. The marker height and distance use the existing objective label.
- **Minimap:** a red/blue `T` mark at the tag's map position, same colour rule.
- **Tag prompt:** when a live tag is within 3x pickup radius (450 cm), a centred prompt shows
  `ENEMY DOG TAG - GRAB TO CONFIRM` or `FRIENDLY DOG TAG - GRAB TO DENY` with the seconds left.
- **Score strip:** dedicated strip under the objective line shows `RED <n> : <n> BLUE / FIRST TO
  <goal>` and the legend `ENEMY TAG = CONFIRM (RED) / OWN TAG = DENY (BLUE)`.
- **Feed:** `DogTagConfirmed` / `DogTagDenied` lines name the collector and the fallen soldier
  (`<collector> confirmed <victim>'s tag (+1)`); `DogTagExpired` says whether a friendly or enemy
  tag was lost. A confirmed/denied pickup by you plays the existing pickup item cue.
- **Scoreboard:** Kill, Death, **Confirms**, **Denies**, Ping (existing `kOccupyTab` layout with
  the two extra columns labelled from `ModeInfo::columns`).
- **Loading screen / result screen:** `KILL CONFIRMED` from `mode_name`; result screen shows
  `KILL CONFIRMED / MATCH COMPLETE` and `RED TEAM WINS`, `BLUE TEAM WINS` or `DRAW`.
- **Quick Play:** 7th chip on Home (`KILL CONFIRMED`, team sizes 2..5, 2v2..5v5; This PC fills
  the room with bots) and service queue key `kc` (`Kill Confirmed`, team mode, team size 2 to 5,
  max players `2 * (team_size + 1)`).

## Bots

`Match::bot_mode_goal` uses `kc::bot_should_seek` and `kc::bot_at_tag` with the existing `BotNav`
path planner to walk to the nearest live tag when the path is close and safe:

- seek range **1400 cm** (`kBotSeekRange = 1400.0f`);
- an enemy seen within **700 cm** (`kBotSafeEnemy = 700.0f`) or health below **35%**
  (`kBotMinHealth = 0.35f`) makes the tag unsafe, so the bot fights instead;
- stop radius **110 cm** (`kBotStopRadius = 110.0f`); pickup itself is the server proximity rule.

Bots use the same tag, timeout and score rules as humans. `always_objective` includes Kill
Confirmed so objective bots keep collecting tags after the opening.

## Files and patches (2540-2562)

- `Shared/Game/KillConfirmed.hpp` (new): every tunable and pure helper (drop, expiry, pickup,
  cap/winner, bot policy).
- `game/fork/killconfirmed_selftest.cpp` (new): **61 checks, 0 failed**.
- `game/service/test_killconfirmed.py` (new): team-size rejection, team queue + bot fill, two
  humans paired on opposite sides.
- `game/fork/patches/2540..2562`: rules/protocol/server/client wiring (shared with Gun Game):
  2540 `Rules.hpp`, 2541 `Protocol.hpp`, 2542 `Rules.cpp`, 2543 `Modes.hpp`, 2544 `Modes.cpp`,
  2545 `UiLayout.hpp`, 2546 `Match.hpp`, 2547 `Match.cpp`, 2548 `Modes.cpp` (server),
  2549 `Bots.cpp`, 2550 `Server.cpp`, 2551 `App.cpp`, 2552/2553 `Session.hpp/.cpp`,
  2554 `Staff.cpp`, 2555 `Home.cpp`, 2556 `Lobby.cpp`, 2557 `Transitions.cpp`,
  2558 `Match.cpp` (client), 2559 `Hud.cpp`, 2560 `Objectives.cpp`,
  2561 `ui_layout_selftest.cpp`, 2562 `domination_selftest.cpp`.
- `game/Get-Source.ps1`: devcontent list adds `KillConfirmed.hpp`, `GunGame.hpp`.
- `game/docs/MODES.md`, `game/README.md`, `game/fork/README.md`: mode list and test rows.

## Protocol

`kProtocolVersion` goes **39 -> 40**. This is a real wire-format change: adding two modes
(Count is now 17) exceeds the 16-bit mode masks in `ChannelInfo::modes` and
`ServerGames::modes_off`, which are widened to `u32` (serialized with `s.u32`), and
`ChannelDef::modes` / mode-mask signatures become `u32`. No new message and no new field is
added for Kill Confirmed: tags reuse existing `ObjectiveNow` state with `Objective::DogTag`
(`team` = fallen soldier's side, `who` = victim id, `timer` = seconds left) and three new
`ModeEventKind` values (`DogTagConfirmed`, `DogTagDenied`, `DogTagExpired`).

## Not verified

- No Windows build and no in-game play test on Windows were run here. All checks ran on Linux
  (g++ 13.3 syntax/compile and headless tests).
- Tag world marker uses the existing text marker; there is no dedicated dog-tag mesh in the map
  set, so no new model was added.
- No dedicated Kill Confirmed bot accuracy tuning or real-map nav run beyond the shared
  `map_nav_test` (58 checks, 0 failed on the 7 generated maps).
- HUD layout was not viewed on screen (no renderer run here).
