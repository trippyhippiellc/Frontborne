# Frontborne bots by mode (Round 2: S&D, Battle Royale, revives and looting)

Patches **1660-1662**, new shared header `game/fork/devcontent/BotModes.hpp` ->
`Shared/Game/BotModes.hpp` (copied by `Get-Source.ps1`), headless self-test
`game/fork/bot_modes_selftest.cpp`. All bot decision logic that this round adds lives in
`Shared/Game/BotModes.hpp` as small pure functions; `Server/Source/Bots.cpp` and
`Server/Source/Modes.cpp` call them, and the self-test calls the same functions with the real
mode constants (`Game/Modes.hpp`, `Game/MatchRules.hpp`, `Game/Rules.hpp`), the real combat model
(`Game/Combat.hpp`) and the real collision mesh.

## Audit before this round

Read from `Server/Source/Bots.cpp`, `Server/Source/Modes.cpp` (`bot_mode_goal`, `br_tick`,
`br_zone`, `br_squads_tick`, `tick_streaks`), `Server/Source/Match.cpp` (`enemies`, `pick_up`,
`drop_weapon`), `Shared/Game/{Rules,Modes,MatchRules}.hpp`.

### Team Deathmatch / Team Battle (generic)

- **Target:** nearest enemy in the bot's own sight table (`p.sees`, filled by the server's
  line-of-sight vision pass), no target through a wall; fires only when the eye-to-target
  collision trace has fraction >= 0.999.
- **Movement:** A* on the map's nav graph. Roles: Rusher goes straight at the objective/hunts;
  Anchor stages ~7 m short of the objective and holds a post near its own spawns in TDM;
  Flanker takes one side lane cell then turns in. `bot_mode_goal` gives the mission goal
  (Blast sites/bomb, Capture/Dual item, Escape zone, Occupy consoles, Pirate strongholds and
  treasure, Horror 2 girl).
- **Landmarks:** not used. Anchor posts and hunt targets came only from spawn points.
- **Scorestreaks:** none. No reaction to an enemy Recon Drone, Sentry Turret or Air Strike.

### Search & Destroy (Team Battle, Blast mission)

- **Attackers:** went to a site by `p.id & 1` and held Use there. The bot did not check whether
  it carried the bomb, so non-carriers stood on the site holding Use with no effect. A dropped
  bomb (state 6) was ignored: bots did not walk to it. There was no line-of-sight check on Use,
  so a bot within `kSiteReach` of the site through a wall could plant through it (the server's
  `within` is flat distance plus height only).
- **Defenders:** before the plant, held a site by `(p.id >> 1) & 1`. On a plant every defender
  ran to the bomb and held Use immediately, even with attackers standing beside the bomb (the
  defuse was cut short whenever the bot was hit or left reach), and with no wall check.
- **Round freeze / round end:** bots only think when `phase_ == Phase::Live`; nothing else
  checked the round state. Nothing changed the loadout.

### Battle Royale

- **Loot:** unarmed bots went for gun crates, armed bots for better guns (damage x rpm, no loot
  tier), ammo for the primary's type, armour and medkits (cap 3 checked, not 4); throwables were
  left alone. Bots auto-took crates they walked onto. Guns dropped by dead soldiers
  (`Objective::Weapon`) were never picked up by bots.
- **Storm:** if outside `0.80 x next radius` the bot ran to the next centre. No time check;
  inside that zone it stayed put. Downed bots were skipped by `bots_tick` entirely.
- **Healing:** `br_tick` made a bot at half health or less start a bandage/large medkit when it
  saw no enemy. Worked, but the rule was inline in `Modes.cpp`, not testable.
- **Downed / revive:** in squads a bot went straight to the first downed squadmate, held Use at
  `0.8 x kBrReviveReach`, and did not check for nearby enemies or line of sight. Downed bots did
  not crawl (`bot_think` skipped `p.downed`).
- **Squads:** `Match::enemies` already treats different squads (and solo soldiers) as enemies;
  bots fought other squads, not only the player's.

### Scorestreak objects (TDM / Team Battle)

- **Recon Drone:** not a world object. The server only sets `recon_until` and sends `kFlagRadar`
  in the snapshot; there is nothing to shoot at, for players or bots.
- **Sentry Turret:** server-owned list `sentries_` with no health; it shoots every 0.5 s for
  12 damage in 11 m and can be destroyed by nothing. Bots ignored it.
- **Air Strike:** server-owned list `strikes_` with a 4 s warning at a mark, radius 9 m. Bots
  ignored the warning.

## What bots do now (this round)

### Search & Destroy

- **Attacking team**
  - Dropped bomb (`state 6`, carrier fell): the nearest living attacker (flattened XZ
    distance) goes to the bomb and takes it up by walking over it (`sd_bot_goes_for_bomb`).
  - Carrier: picks a site by `p.id & 1` (both sites get tried), walks there on the nav graph,
    stands within `0.8 x kSiteReach` and holds Use only with a clear line from eye to the site
    (`sd_attacker_holds_use`, `Match::bot_use_clear`). The plant runs on the server's own timer:
    **5.0 s** (`kPlantSeconds`), same as a player.
  - Non-carriers go to the site as well but never hold Use for a plant; during a plant they
    move to the bomb to cover the planter; after the plant they defend the bomb at its mark.
- **Defending team**
  - Before the plant: split over the sites and hold them.
  - Plant under way: move to the bomb and fight the planter.
  - Planted (fuse **35 s**): defuse with Use at `0.8 x kDefuseReach`, only with a clear line,
    after the site is clear (no attacker seen within 7 m of the bomb), or when the fuse forces it
    (`fuse_left <= 3.5 s + 1.5 s margin`, `sd_defender_defuses`). A defuse already started is
    kept. Defuse time is **3.5 s** (`kKitDefuseSeconds`), same as a player with the defender's
    kit.
- **Round state:** no plant, defuse, pickup or Use hold outside `Phase::Live` (round freeze,
  round over and loading); bots only think on the server's live phase. No loadout change: bots
  keep the issued starter kit.
- **Walls:** `Match::bot_use_clear` traces from the bot's eye to 40 cm above the mark with the
  map's collision mesh; a hit more than 90 cm short of the mark blocks Use. This also gates
  revive, treasure and girl interactions.

### Battle Royale

- **Storm:** `br_rotate_now` rotates toward the next circle when the bot is outside
  `0.80 x next radius`, when it is already taking storm damage, or when the remaining time to
  the end of the coming shrink is too short to cover the gap at 600 cm/s. It never waits to be
  hurt. Downed bots with no standing mate crawl toward the zone when the storm is on them.
- **Loot:** shared `br_crate_helps` decides crates: a gun when unarmed or clearly stronger
  (damage x rpm x loot tier multiplier, 15 % margin), matching-type ammo when not full, armour
  under 100, bandages and large medkits under the carry cap of 4 (was 3). Throwable crates are
  still left to the humans. An unarmed bot also walks to a gun lying on the floor
  (`Objective::Weapon`, `br_wants_ground_gun`) and picks it up within `kPickUpReach`; an armed
  bot does not swap-loop. Loot outside the next circle is skipped after the drop.
- **Healing:** `br_should_heal` / `br_want_large_heal` drive `br_tick`: half health or less,
  carrying a heal, not already healing, no enemy in the bot's sight table; large medkit when it
  fits the missing health (4.0 s, 75 HP), else bandage (2.5 s, 35 HP).
- **Squads and revives:** a bot with a downed squadmate goes to him when it is safe (no enemy
  seen within 12 m of the mate within the bot's sight table, or the bleed timer is nearly out,
  4 s). Inside `0.8 x kBrReviveReach` with a clear line it holds Use when safe
  (`br_should_revive`); revive takes **3.0 s** (`kBrReviveSeconds`) and brings the mate back at
  **50 HP**. Never during the drop grace and never through a wall.
- **Downed bots:** `bots_tick` now gives downed BR bots `bot_crawl` at 30 Hz: crawl at
  **150 cm/s** (`kBrCrawlSpeed`) toward the nearest standing squadmate, or toward the safe
  centre when the storm covers them and they have no mate; otherwise stay down. They never fire
  or use anything while down and bleed out after 30 s as the rules say.
- **Squads fight each other:** unchanged server rule (`Match::enemies` compares squad ids);
  audited and covered by the policy (revive only own squad; enemy-near checks ignore own squad).

### Team Deathmatch / Team Battle

- Roles Rusher / Anchor / Flanker and the Easy / Normal / Hard tuning are unchanged.
- **Landmarks:** Anchor posts and hunt destinations now use the map's named places
  (`ServerMap::places`) when the map has them (70 % of anchor posts, half of hunts), else the
  existing spawn-side points. Nav lanes are unchanged.
- **Air Strike:** when an enemy strike warning circle covers the bot, it turns and runs to
  `kStrikeRadius + 180 cm` away from the mark (`bot_in_strike`, `bot_strike_escape`), unless it
  is holding Use on an objective.
- **Sentry Turret:** when the bot is inside an enemy sentry's 11 m range and the sentry has a
  clear sight line to it, it leaves the range (`bot_in_sentry`, `bot_sentry_escape`) unless it
  is holding Use or fighting. It cannot destroy the turret: sentries have no health in the
  server rules.
- **Recon Drone:** left out. It is a radar reveal (`recon_until`), not a world object; there is
  no drone to shoot. Adding one would need new server state and a protocol field.
- Bots still do not call in their own scorestreaks (only players send `UseStreak`). Left out
  on purpose: it would add bot-only decisions with no requirement behind them.

## Fairness and difficulty

- No new aim or hit assistance. Bots see only `p.sees` (the server's vision pass), fire only
  with a line of sight (`fire_line_clear`, trace fraction >= 0.999), use the same shared cone,
  recoil, ADS, reload, movement (`simulate_move`), weapon damage and body hit trace as before,
  and plant/defuse/revive/heal on the server's own timers. No hitbox change.
- `Game/Combat.hpp` skill tiers and roles are untouched. Kill times are unchanged (measured
  below).

## Performance

- Bot thinking stays on the existing fixed **30 Hz** accumulator (`FixedStep`, at most two
  steps per server tick), not per frame. Downed-bot crawl uses the same 30 Hz step.
- The new policy functions allocate nothing. The new per-step reads are small loops over the
  player map, the crate list and the (usually empty) strike/sentry lists; the crate policy
  replaces the old per-repath-only search without adding a new allocation. Existing repath,
  cover and lane searches are unchanged (timed, every ~0.5-7 s, not per step).

## Numbers measured (headless, Linux g++ 13.3, `bot_modes_selftest`, 92 checks, 0 failures)

| Item | Measured |
|---|---|
| S&D plant time | 5.0 s (`kPlantSeconds`); round sim planted 5.03 s after Use began (ticks at 30 Hz) |
| S&D defuse time | 3.5 s (`kKitDefuseSeconds`); clear defuse finished 3.53 s after it began |
| S&D forced defuse | starts when the fuse has 5.0 s left (3.5 + 1.5 margin), done 1.5 s before the blast |
| S&D frozen / round over | no plant or defuse starts in 10 s of ticks |
| S&D through a wall | Use-line blocked (wall hit ~150 cm short of the mark); no plant, defuse or revive |
| BR storm rotation | 25 min plan, 120 m start -> 30 m final, 600 cm/s: rotating bot 0 storm ticks; naive bot (moves only when the current circle shrinks past it) first hurt at 228.2 s, 1332 storm ticks |
| BR revive | 3.0 s hold, 50 HP back; blocked by an enemy seen near (unless <= 3.5 s bleed left) and by a wall |
| BR crawl | 150 cm/s; downed bot crawls to a mate, else to the safe circle, else stays |
| BR loot | unarmed bot 1000 cm from a gun crate reaches pickup reach in 1.40 s; skips ammo it cannot use |
| Line of sight to fire | open trace fraction 1.000 (may fire); wall fraction 0.500 (no shot) |
| Kill times (M4A1, 15 m, 60 seeds per tier) | Easy 2.382 s, Normal 1.774 s, Hard 0.993 s (COMBAT.md 2.38 / 1.77 / 0.99) |
| Thinking timer | 2 s of 120 Hz ticks -> 60 bot steps, at most 1 per tick in that run (limit 2); 0 heap allocations in a 2000-step policy/combat loop |

## Checks

- `bot_modes_selftest`: 92 checks, 0 failed.
- `g++ -std=c++23 -fsyntax-only -IShared -IServer/Source -Ivendor/SFSDK/include` on
  `Server/Source/Bots.cpp` and `Server/Source/Modes.cpp` (which include `Match.hpp` and
  `Game/BotModes.hpp`): pass.
- Existing self-tests re-run on the same prepared tree: see the round report; `rules_selftest`,
  `matchrules_selftest`, `combat_selftest`, `weaponmotion_selftest`, `smooth_selftest` unchanged.
- `Apply-Fork.py` on a fresh clean checkout of `main` with upstream base: all patches applied
  (see the round report for the file count).

## Not checked here

- No MSVC build of `Frontborne.exe` / `FrontborneServer.exe`; no Windows run.
- Nobody has watched bots play a real match on a real map with the server running. The
  self-test drives the shared policy and rule helpers, not a live `Match` object (no game map
  data or network stack on this machine). In particular: nav routing to sites/crates, bot use
  of stairs/drops and real storm positions on a real map are unverified by eye.

## Files touched

- New: `game/fork/devcontent/BotModes.hpp` (copied to `Shared/Game/BotModes.hpp`),
  `game/fork/bot_modes_selftest.cpp`, `game/docs/BOTS.md`.
- Patches: `1660-Server_Source_Match.hpp.patch`, `1661-Server_Source_Bots.cpp.patch`,
  `1662-Server_Source_Modes.cpp.patch`.
- Fork layer: `game/Get-Source.ps1` (adds `BotModes.hpp` to the copied devcontent list).
- No renderer, Home/Options/UiLayout/HudFeedback, map generator or model file touched.
  No protocol change in this round (the protocol was 28 then; current protocol is 38).

## Round 3: real-map navigation and stuck-proof movement (patches 1940-1943)

### Audit: how a bot moved before this round

- Bots moved with the shared player movement (`simulate_move` over the collision mesh), steered by
  `NavFollower` (`Shared/Game/Navigation.hpp/.cpp`) along a path of cells in `NavGraph`, a grid of
  walkable floor cells built from the collision mesh at map load. `bot_goal` picked a target cell,
  `find_path` ran A* over the grid's links (walk / one-way drop / jump; ladders never linked), and
  `NavFollower::steer` aimed at the furthest cell ahead it could walk to in a straight line.
- A building between the bot and a target: the grid path went round it cell by cell, but the
  follower's straight-line pull had no hull-clearance test of its own, so at a door jamb or the
  inside corner of a room it zig-zagged or pressed into the corner until the stuck timer fired.
- A raised deck or ramp: a deck was only reachable where the grid had a walk/drop/jump link; the
  follower could walk off a deck edge only as a drop link. Ramps linked where the step between
  adjacent cells was within step height; steep scaffolds and ladder-only posts had no link at all.
- A fence or crate: the grid did not link across it, so the path went round when there was room,
  but a bot pushed sideways by combat, spawning, or another bot had no local avoidance probe and
  simply pressed against the fence.
- The map border had no rule: a bot heading for an out-of-bounds or edge goal kept pushing at the
  edge (only the collision mesh stopped it). Ladders were never linked, so a goal only reachable
  by ladder was unreachable and the bot stalled, re-planned every few seconds, and after many
  cycles wandered for 12 s.
- Stuck detection was movement only: less than 60 cm of travel in 1.5 s called `unstick` (a
  0.5 s back-off/sidestep/hop) up to 4 times, then `wander_until = now + 12 s`. A bot circling a
  node, or turning back to the node it had just left after a re-path, counted as "moving".
- Re-paths happened on a 2.5-6 s timer (not on a moved target), and `on_ladder` was not handled in
  bot movement at all.

### What the helper does (Shared/Game/BotNav.hpp, source game/fork/devcontent/BotNav.hpp)

- A small waypoint graph per map in fixed arrays (`kMaxNodes` 4096, `kMaxLinks` 32768, max 12 links
  per node, path 64 points). Built once per map load on the map worker in `Maps.cpp`; no heap
  allocation in build, plan or steer. Seeds come from the map's own data: spawns, objectives
  (bomb sites), named places/zones, NPC and ammo spots, the map centre (3x3), then a grid over
  the map bounds that probes every floor in a column (street, deck, roof), so room under raised
  decks and upper floors both get nodes. No waypoint list is needed in the archive.
- Links: the hull's corridor (1 cm wider than the hull, 47..108 cm above the floor) swept clear
  along the line, the floor tracked every 2.5 m within 150 cm of the chord, rise per sample
  within step height + 2 cm: level ground is a Walk, a step up to 45 cm a Step, a climb on a ramp
  a Ramp. A way down an edge more than a step is a one-way Drop link (the reverse is not linked).
  Ladders are not linked at all, so bots route around them.
- Planning: A* over the graph, then a greedy string-pull from where the bot actually stands. If
  the target itself is walkable from the bot the route is one point (straight steering, no
  waypoint detours while it has a line).
- Steering: waypoint arrival 90 cm (45 cm at the target, height within 160 cm); it will not cut a
  corner early unless the straight line to the next waypoint is already clear (door jambs); a
  160 cm hull probe avoids obstacles by trying +-35/70/105 degree bearings (walkable slopes are
  not obstacles), backs away when boxed in; inside 120 cm of the map border it turns back toward
  the middle. On a ladder it lets go (jump off along the ladder normal) and plans again.
- Every mode uses it: `bot_think` takes the floor point of `bot_goal`'s cell and asks the helper
  for the route, so TDM/Team Battle anchors and hunts, S&D site approach and bomb/crate/revive
  targets, and BR rotations and loot runs all use the same route. A target in plain sight is the
  straight single-point route. The old `NavFollower`/`NavGraph` stays as fallback if a plan fails.
- Re-plan: goal refreshed every 1.0-1.5 s; a route is kept until it is walked out, the goal cell
  or its floor position moves more than 60 cm, or the bot is stuck; a new plan is at least
  `kReplanSeconds` (0.75 s) apart. No periodic re-plan while a route is working.
- Stuck: `kStuckMoveCm` 35 cm in `kStuckSeconds` 1.5 s of travel, or no closer to the current
  waypoint by 35 cm in 1.5 s (circling something), nudges sideways for `kNudgeSeconds` 0.45 s
  (alternating sides), skips the waypoint when there is another, and plans again.

### Map data fixed

- `old_canal.json`: personal spawns `[-2.5, 4, 0]` and `[-3.5, -58, 0]` sat at y = -225, the canal
  bed under the bridges; moved to `[-25, 4, 0]` and `[-25, -58, 0]` on dry ground.
- `highland_ridge.json`: personal spawns `[-102, -46]` and `[102, 46]` were on the 1.8 m loading
  dock decks between rails and crates; moved to `[-96, -37]` and `[96, 37]` in the open West Yard /
  East Depot, and the hull no longer freezes on a flush platform top.
- `mapgen_lib/builder_objects.py`: `scatter_spawns` (BR loose spawns) now rejects a spot when the
  terrain changes by more than 70 cm within 2 m, so no spawn lands on a cliff ledge (this found one
  unreachable spawn on Iron Valley).

### Graph sizes (built on the map worker, Linux g++ 13.3, -O1, one core)

| Map | Nodes | Links | Cell | Seeds added | Build |
|---|---:|---:|---:|---:|---:|
| iron_valley | 3019 | 20921 | 2224 cm | 128 | 501 ms |
| frost_harbor | 3016 | 20843 | 2224 cm | 128 | 537 ms |
| foundry | 2063 | 12260 | 500 cm | 18 | 68 ms |
| brickyard | 1007 | 5248 | 500 cm | 18 | 28 ms |
| highland_ridge | 2209 | 13637 | 500 cm | 32 | 68 ms |
| old_canal | 1620 | 8471 | 500 cm | 21 | 43 ms |
| power_station | 1653 | 10040 | 500 cm | 22 | 55 ms |

### Map nav test (`game/tools/map_nav_test.cpp`, 58 checks, 0 failed)

Run on the 7 generated maps (`python3 tools/mapgen.py --all --install <data>` then
`map_nav_test <data>`). Each map checks: every spawn route to the middle and to >= 1 POI (and to
every bomb site on S&D/Team Battle), no route segment through a wall at walk height, simulated
bots (real `simulate_move` at 30 Hz along routes) reach the goal in time and stay in bounds, a bot
50 cm behind a wall corner recovers within 3 s.

| Map | Spawns reach middle / POI | Site routes | Route segments / wall hits | Simulated bots | Corner recovery | Stuck nudges |
|---|---|---|---|---|---|---:|
| iron_valley | 168/168 | n/a | 5671 / 0 | 12/12 | 0 candidates | 0 |
| frost_harbor | 168/168 | n/a | 8455 / 0 | 12/12 | 0 candidates | 0 |
| foundry | 40/40 | n/a | 1087 / 0 | 12/12 | 2/2 (worst 0.10 s) | 0 |
| brickyard | 32/32 | n/a | 770 / 0 | 12/12 | 4/4 (worst 0.23 s) | 0 |
| highland_ridge | 32/32 | n/a | 1377 / 0 | 12/12 | 6/6 (worst 0.13 s) | 2 |
| old_canal | 34/34 | 34/34 all sites | 549 / 0 | 18/18 | 2/2 (worst 0.10 s) | 0 |
| power_station | 42/42 | 42/42 all sites | 579 / 0 | 18/18 | 0 candidates | 2 |

The BR maps are 1200 x 1200 m (grid cell 2224 cm, nodes only where a floor fits) and build in about
0.5 s on one worker; the small maps build in 30-70 ms. Corner recovery candidates: the test looks for a
node with a wall 120 cm away in a cardinal direction and solid floor 50 cm behind the corner; the
three larger/open maps had no node matching that probe, so 0/0 is "no candidate", not a failure.

### Checks

- `map_nav_test` on all 7 maps: 58 checks, 0 failed.
- `bot_modes_selftest`: 92 checks, 0 failed.
- `rules_selftest`: 44 checks, 0 failures.
- `matchrules_selftest`: 69 checks, 0 failed.
- `combat_selftest`: 47 checks, 0 failed.
- `mapload_test` on the same data folder: all 7 maps load, 0 failed (with the texture pack
  installed).
- `g++ -std=c++23 -fsyntax-only -IShared -IServer/Source -Ivendor/SFSDK/include` on
  `Server/Source/Bots.cpp`, `Server/Source/Modes.cpp`, `Server/Source/Maps.cpp`: pass.
- `Apply-Fork.py` on a fresh clean checkout of `main` with the pinned upstream base: all patches
  applied, see round report for the file count.
- No protocol change in this round (protocol was 28 then; current protocol is 38); no renderer, Home/Options/HudFeedback/UiLayout or client visuals
  touched.

### Not checked here

- No MSVC build of `Frontborne.exe` or `FrontborneServer.exe`; no Windows run.
- Nobody has watched bots play a real match on a real map with the server running. The map nav
  test drives the helper and the real movement code headlessly on the generated collision meshes;
  a live `Match` with clients, combat, loot and the storm is unverified by eye.

### Files touched (round 3)

- New: `game/fork/devcontent/BotNav.hpp` (copied to `Shared/Game/BotNav.hpp`),
  `game/tools/map_nav_test.cpp`.
- Patches: `1940-Server_Source_Maps.hpp.patch`, `1941-Server_Source_Maps.cpp.patch`,
  `1942-Server_Source_Bots.hpp.patch`, `1943-Server_Source_Bots.cpp.patch`.
- Fork layer: `game/Get-Source.ps1` (adds `BotNav.hpp` to the devcontent list).
- Maps: `game/maps/old_canal.json`, `game/maps/highland_ridge.json`,
  `game/tools/mapgen_lib/builder_objects.py`.
- Docs: `game/docs/BOTS.md`.
