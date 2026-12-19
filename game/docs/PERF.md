# Frontborne performance audit: 150 fps target, perf overlay, budget guard

Patches **1860-1867** (Round 1, in `game/fork/patches/`) plus new `Shared/Game/PerfBudget.hpp`,
`fork/perf_selftest.cpp`, this note. No renderer, launcher, Home, Options, minimap or protocol change.
Target: keep the owner's 150 fps / 9 ping on a Ryzen 5 1500 with a GTX 1650 Super 4 GB.

**How this audit was done.** Static reading of the per-frame client path (`Client/Source/Game/World/*.cpp`,
`App.cpp`, fork headers) and per-tick server path (`Server/Source/Match.cpp`, `Bots.cpp`, `Modes.cpp`),
grepping for heap patterns (`std::string`, `std::vector`, `push_back`, `format`, `to_string`, `snprintf`,
`std::map`, `find`, `std::sort`, `erase_if`, `new`/`delete`, filesystem). There is **no profiler here and
no Windows run**. Items are **certain** (the allocation/lookup is in the source line, every call) or
**estimate** (count and size guessed, not measured). Line numbers are pre-fix (main before 1860).

## Round 1 (patches 1860-1867): fixed

Round 1 cached or removed per-frame/per-pose-tick work: HUD weapon art, pose look string copy,
health/ammo/score/round/rating text (`IntText`/`PairText`/`WrapText`), reused row vector, objective mode
line, streak/switch-bar/misc HUD strings, unused `digits()` table; server `look_key()`/`soldier_look()`
(stack key, `string_view` find), pose-history skin copy (move + `assign()`), bot hunt vector (in-place
pick, same rng calls). Already capped: `update_remote`, `collect_lights`, `draw_teammate_tags`, `fb::Pool`
(32/32/8), smoke list. Carried to Round 2 where fixed: scoreboard cells, damage numbers, chat heads,
markers/BR/skills strings, walker map, effect reserves, server vision/snapshot (#S3/#S4). Still skipped
below or unchanged: `Feedback` lookups, `motion()`, `trace_players()`, aim assist (cap 8), `erase_if`,
net graph, `last_shot_`, bot `p.sees`, infrequent bot vectors, per-shot hurt map, modes events.

## Perf overlay (client, F7) and budget guard

- **Overlay:** `F7` toggled in `GameWorld::update_local` (next to Esc), checked against Options binds and
  the client; not added to Options. `perf::Overlay perf_` in `GameWorld`, off by default (`if (!on) return;`).
  Bottom-left above the health plate, stack `snprintf`: `NNN fps N.N ms avg N.N ms worst`,
  `ping N ms players N bots N`, `tracers N impacts N tags N`. Shown while HUD is hidden (`H`), not on
  spectate/recording. Caps `Shared/Game/PerfBudget.hpp`: 32 tracers / 32 impacts / 8 flashes (matched to
  `fb::kMax*`), 104 players, 64 HUD text builds per frame, counter display 9999. `set_counts` clamps;
  `IntText`/`PairText`/`WrapText` rebuild only on change and count `builds()`.

## Round 2 (patches 2060-2099): remaining hot spots

Patches **2060-2068** plus **2069-2070** (Objectives.cpp split across 2066 squad/crate, 2069 markers, 2070
BR/skills), new `Shared/Game/VisionScan.hpp`, `fork/perf_round2_scenario.hpp`,
`fork/perf_round2_selftest.cpp`. No protocol change: `proto::encode_into` writes the same bytes as
`proto::encode`. No renderer, launcher, Home, Options, minimap, bot navigation, grenade or gun change.

### Fixed

| Item | Where | Change |
|---|---|---|
| S3 server vision scan | `Match.cpp` `update_vision`, `Match.hpp`, `Shared/Game/VisionScan.hpp` | One shared scan per tick over reused pointer list `vision_players_` (reserved once). Same ordered pair loop, with a squared-distance reject before any `line_of_sight` ray; guard band keeps the exact 600 cm / 3000 cm comparison. `Player::sees` is `std::unordered_map`, reserved on spawn. |
| S4 snapshot copy | `Match.cpp` `send_snapshot`, `Match.hpp`, `Protocol.hpp` | Shared `snapshot_` and one viewer copy `viewer_snapshot_` reused members: `players.assign()` keeps capacity, no per-viewer `PlayerSnap` vector allocation after the first tick. Parallel `snap_sources_` (reserved once) removes `players_.at` per viewer/target. Viewer mask is `vision::mask_unseen`. `record()` encodes with `encode_into` into a reused writer/buffer. |
| HUD scoreboard cells | `Hud.cpp`, `GameWorld.hpp/.cpp` | One `perf::IntText` per player id and column (`score_cells_`); rebuilds only on value change. |
| HUD damage numbers | `Hud.cpp`, `GameWorld.hpp/.cpp` | `DamageHit::amount_text` and `DamageStack::total_text` (`perf::IntText`); no `std::to_string` per hit per frame. |
| HUD chat heads | `Hud.cpp`, `GameWorld.hpp/.cpp` | `chat_head_cache_[6]` keyed on line time, scope and sender. |
| Marker distances/labels | `Objectives.cpp` `draw_markers` | `%.0fm`, site letter, bomb `0:%02d`, `Console X` use stack buffers; crate item name is `const char*`. Same text. |
| BR panel, crate prompt, skills | `Objectives.cpp` | Squad header and `DOWN %u s` stack `snprintf`; squad name `string_view`; crate `TAKE ...` prompt cached on state, owner, ammo, tier, bind, pad bind/kind, mode and map; undead title/cooldown stack buffers; skill key names cached per slot on bind code. |
| Audio walker lookup | `MatchAudio.hpp` | `walkers_` is `std::unordered_map`, reserved to 128 in the constructor. Same Walker state/step. |
| Effect pools | `Effects.cpp` `load_effect_art` | `cases_` and `puffs_` reserve their caps once. |

All new client caches are cleared in `GameWorld::start_loading` (mode, phase or map change).

### Skipped (with reason)

- **`Feedback.cpp` shooter lookups (#16)**: ordered map find, no allocation; bounded by the 32-tracer /
  8-flash pools and the anchor runs once per tracer lifetime. Changing `players_` would touch all client code.
- **`GameWorld::motion()` (#18)**: transparent `string_view` find, no allocation; key already on stack.
- **`trace_players()` / `hit_mesh_for()` (#17)**: per bullet pellet on a shot, not per frame.
- **`Effects.cpp` `erase_if` (#20)**: in-place removal from bounded containers, no allocation; order kept.
- **`last_shot_` format (#22)**: once per shot, read by tests; kept.
- **Per-viewer encoded packet vector**: `Server::send` moves the vector into the net queue, so that vector
  still allocates per viewer; only the `PlayerSnap` copy and recording encode are reused.

### Checks here

- `perf_selftest`: **244 checks, 0 failed** (unchanged; caps, text caches, overlay window, merged scan).
- `perf_round2_selftest`: **12 checks, 0 failed**. Seeded headless scenario (`perf_round2_scenario.hpp`):
  104 soldiers with positions, 16 seeded walls, teams, observers, downed/not-loaded, recent shots,
  captains and Recon flag, moved over 3 ticks. Old pair loop vs `vision::scan` sees maps identical on all
  3 ticks. Per-viewer snapshot bytes: old `Snapshot mine = snap;` + inline mask + `encode` vs reused copy
  + `vision::mask_unseen` + `encode_into` byte-identical for **279 viewer snapshots**; `encode_into` ==
  `encode` on all 3 shared ticks; `bytes_equal = 282` (279 + 3). Also 4 checks for scoreboard/damage text
  caches: steady frames rebuild no text.
  `g++ -std=c++23 -O2 -IShared fork/perf_round2_selftest.cpp -o perf_round2_selftest`.
- Existing tests on the prepared tree: `hud_v2_selftest` **1864/1864**, `feedback_selftest` **127/127**,
  `combat_selftest` **47/47**.
- `g++ -std=c++23 -fsyntax-only -Wall -Wextra` on every touched file on a fresh prepared tree: clean; only
  pre-existing warnings remain (`unused variable 'w'` in `Match.cpp` shot path, `unused variable 'sw'` in
  `Hud.cpp`, `Screens.hpp` missing initializer).
- `Apply-Fork.py` on a fresh clean checkout of `main` + pinned upstream + Get-Source copies: all patches
  including 2060-2070 apply cleanly (398 files written in the pre-split check; 2066/2069/2070 are the same
  hunks split for upload).

### Not verified

- No MSVC build, no Windows run, no live frame time or ping measurement. The server scan still does the
  same ordered pairs and the same `line_of_sight` rays for pairs outside 600 cm and 3000 cm; the gain is
  removed square roots, map lookups/allocations and per-viewer snapshot vector allocations, not fewer
  gameplay rays.
- Client caches keep the same rendered text by construction; no screen was viewed. Check scoreboard
  numbers, damage stacks, chat heads, BR crate prompt and undead skill keys in a match.
- Bot count assumes bot ids keep the `kBotIdBase` bit (`Rules.hpp`); the server sets it in `Bots.cpp:82`
  and `Server.cpp:1591`.
- Server vision/snapshot cost (S3, S4) was addressed above; still no live measurement.
