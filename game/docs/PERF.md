# Frontborne performance audit: 150 fps target, perf overlay, budget guard

Patches **1860-1867** (in `game/fork/patches/`) plus new files (`Shared/Game/PerfBudget.hpp`, `fork/perf_selftest.cpp`,
this note). No renderer or rendering-mode change, no graphics-setting change, no protocol
change, no Options row (F7 is a fixed key, see below). Target: keep the owner's 150 fps / 9 ping
on a Ryzen 5 1500 with a GTX 1650 Super 4 GB.

**How this audit was done.** Static reading of the per-frame client path
(`Client/Source/Game/World/*.cpp`, `App.cpp` call path, fork headers) and the per-tick server path
(`Server/Source/Match.cpp`, `Bots.cpp`, `Modes.cpp`), with grep for the usual heap patterns
(`std::string`, `std::vector`, `push_back`, `format`, `to_string`, `snprintf`, `std::map`,
`find`, `std::sort`, `erase_if`, `new`/`delete`, filesystem). There is **no profiler here and no
Windows run**. Every item below is marked **certain** (the allocation or lookup is in the source
line, every call) or **estimate** (cost guessed from count and size, not measured). Line numbers
are the pre-fix (main before 1860) lines in the prepared tree.

## Top findings, ranked by estimated per-frame cost

| # | Where | What | Kind | Fixed? |
|---|---|---|---|---|
| 1 | `Client/Source/Game/World/Hud.cpp:131-142` `weapon_art()` | `sf::lower(art_model(w))`, a `std::vector<std::string>` of 2-3 keys, and `data().resolve()` table lookups on every call. Called for every kill-feed row (`Hud.cpp:406`), the weapon box (`Hud.cpp:661`), each switch-bar panel (`Hud.cpp:620-640`, and a second resolve at `Hud.cpp:727-728`), and each kit icon (`Hud.cpp:688`): 6-10+ heap-allocating calls per frame in a busy HUD. | certain | **yes**: cached per weapon id + kind in `weapon_art_cache_`, and the switch-bar "named art" test cached in `weapon_named_cache_` (`weapon_has_named_art`) |
| 2 | `Client/Source/Game/World/GameWorld.cpp:2402` `pose_body()` | `const std::string look = p.look;` copies the look string for every posed player every frame (heap when the look is longer than SSO, e.g. many parts or `undead:...`). `render()` poses all players. | certain | **yes**: `const std::string& look = p.look;` |
| 3 | `Hud.cpp:546,562,641,643` health/ammo plates | `std::to_string(hp)`, `eng::str::format("ARMOR %u")`, `std::to_string(c) + " / " + std::to_string(r)`, `eng::str::upper(w->name)` built every frame. `silhouette_key()` (`Hud.cpp:122-130,545`) builds a `std::string` every frame too. `std::to_string(red_score_)`/`blue_score_` and `format("ROUND %u")` at `Hud.cpp:221-224`, rating text at `Hud.cpp:232`. | certain | **yes**: `perf::IntText` / `perf::PairText` / `perf::WrapText` caches (rebuild only on change), force name and weapon name cached on id, silhouette key written into a reused member string |
| 4 | `Hud.cpp:581-585,1225-1228` team list and scoreboard, `Death.cpp:391` round summary | `std::vector<const PlayerView*> rows` created, filled from `players_` and sorted on every frame the list is drawn (scoreboard: while Tab is held, up to 104 rows). | certain (alloc + sort) | **partly**: the vector is now the reused `GameWorld::row_scratch()` (reserved once to 104); sorts stay (small lists, scoreboard only while open) |
| 5 | `Client/Source/Game/World/Objectives.cpp:701` `draw_objectives()` | `mode_line()` builds a fresh string every frame for every non-BR mode (`eng::str::format` or string concatenations). | certain | **yes**: objective line cached in `mode_line_text_`, keyed on the values it reads (`mode_line_key_`); rebuilt only when a shown value changes |
| 6 | `Hud.cpp:928-929,935` streaks | `Input::binding_name()` for two keys every frame, `"[" + cyc + "]"` concatenation, `format("NEXT %u PTS")`. | certain | **yes**: key names cached on the bind code, `WrapText` for NEXT |
| 7 | `Hud.cpp:689,717,742,754-757` switch bar | `std::to_string` for each key badge and cell slot, `"x" + std::to_string(n)`, and `std::vector<int> thrown` per frame while the bar shows. | certain | **yes**: static digit keys, `WrapText` for the count, fixed stack array for the throwable cells |
| 8 | `Hud.cpp:488,603,563` misc HUD strings | hit-zone art key `format("inf/hitzone/hitzone_%s%d.tga")`, team header `format("%s %d/%d")`, armor text. | certain | **yes**: stack `snprintf` key, cached header and text |
| 9 | `Hud.cpp:98-116` `digits()` | `std::string key = std::string("inf/") + c + ".tga"` per digit. The helper has no callers in the current tree (legacy), so this is zero cost today. | certain, unused | **yes**: static key table, `string_view` fallback |
| 10 | `Hud.cpp:1234-1248` scoreboard cells | `value_of()` does `std::to_string` for every cell of every row (up to 104 x 5) on every frame the scoreboard is open. | certain | **no** (short-lived UI while Tab is held; caching 520 cells needs a bigger state change, see "Not fixed") |
| 11 | `Hud.cpp:1420-1445` damage numbers | `std::to_string` for the total and each hit per stack, while a stack is alive (3 s). | certain, short-lived | **no** (note for a later pass) |
| 12 | `Hud.cpp:1086` chat lines | `head = "(Team) " + from + ": "` built per visible line per frame while chat lines are on screen (10 s). | certain, short-lived | **no** |
| 13 | `Objectives.cpp:948-1010` `draw_markers()` | `eng::str::format("%.0fm")` per objective marker per frame, `std::string(1, 'A'+i)`, `format("0:%02d")` for a planted bomb. | certain | **no** (small; one stack buffer rewrite would fix it, left for a follow-up to keep this patch focused) |
| 14 | `Objectives.cpp:1137-1150` `draw_skills()`, `Objectives.cpp:850-860` BR panel | `format("   rank %u")`, `binding_name` per skill per frame (undead only); BR squad header `format("SQUAD / %s")`, `format("DOWN %u s")`, crate prompt `"TAKE " + upper(...)` per frame (BR only). | certain, mode-specific | **no** |
| 15 | `Client/Source/Game/World/MatchAudio.cpp` `track()` (`MatchAudio.hpp:127`) | `walkers_[who]` is a `std::map<u32, Walker>` lookup for every player every frame (`GameWorld::update_remote`), plus `draws_`/`shots_` map lookups on events. | certain map lookup in a frame loop | **no** (one lookup per player per frame, map of at most 104 entries; a flat array is a larger change in an audio file owned by other patches) |
| 16 | `Client/Source/Game/World/Feedback.cpp:46,70` | `players_.find(shooter)` per active tracer/flash per frame (up to 32 + 8). | certain map lookup | **no** (bounded by the 32-tracer cap; tracer anchoring runs once per tracer anyway) |
| 17 | `GameWorld.cpp:2081-2126` `trace_players()` / `hit_mesh_for()` | `std::map<std::string, SoldierHitMesh>::find` per player per bullet pellet when you fire. Not per frame. | certain, per shot | **no** |
| 18 | `GameWorld.cpp:2336-2346` `motion()` | `motions_.find(std::string_view)` (`std::map<std::string, ...>`) per clip per posed soldier per frame. The stack key was already fixed in Round 13; the map lookup stays. | certain | **no** (a small ordered-map find, no allocation) |
| 19 | `GameWorld.cpp:1354-1398` aim assist candidate scan | One pass over all players per frame only when a gamepad is in hand; keeps the nearest 8 and does at most 8 rays plus smoke checks. No heap. | certain (pad path only) | **no** (already capped by `aa::kMaxTargets = 8`) |
| 20 | `Effects.cpp:322-332` | `std::erase_if` over `cases_`, `puffs_`, `marks_`, `blasts_` each frame; `push_back` without `reserve` on spawn. Pools are bounded by short lifetimes (0.1-16 s). | estimate (small) | **no** |
| 21 | `Death.cpp:413-420` net graph | Bounded `std::deque` push/pop at 20 Hz, only when `show_netgraph`. | certain, cheap | **no** (unchanged) |
| 22 | `GameWorld.cpp:2197` `fire()` | `last_shot_ = eng::str::format(...)` every shot (a test/diagnostic string, one heap build per shot). | certain, per shot | **no** (kept for tests that read `last_shot()`) |
| 23 | Pure headers: `HudFeedback.hpp`, `Transitions.hpp`, `ThirdPersonCamera.hpp`, `WeaponMotion.hpp`, `AimAssist.hpp`, `HudLayout.hpp`, `UiLayout.hpp`, `DeathCam.hpp`, `Combat.hpp` | Checked by grep: no strings, no vectors, no map, no heap in the per-frame helpers; `hudv2::br_text` writes into stack buffers. `OptionsModel` lookups are plain struct fields and array indexing (`Settings::bind(Action)`), not maps. | certain (clean) | n/a |
| 24 | Filesystem per frame | None in the client frame path (`Settings::save`, recordings, audio load are event-time). Server recording is per message, not per tick. | certain (clean) | n/a |

## Server per-tick findings

| # | Where | What | Kind | Fixed? |
|---|---|---|---|---|
| S1 | `Server/Source/Match.cpp:498-516` `look_key()` + `soldier_look()` | Builds `std::string`, `std::vector<u16>`, `std::sort` and `to_string` per part on every call; called for **every living soldier** in `update_soldier_poses` (each 20 Hz pose tick, `Match.cpp:747`) and for every candidate in `hit_ray` on shots. | certain, per player per pose tick | **yes**: key built in a stack buffer (`Match::LookKey`), `hit_looks_` uses `std::less<>` and `find(string_view)` (no string copy); same key text as before |
| S2 | `Server/Source/Match.cpp:594-601` `update_soldier_poses()` | `PoseFrame frame; frame.skin = p.pose_skin;` copies a `std::vector<Mat4>` (all bones) into the history for every living soldier every pose tick, allocating each time. | certain, per player per pose tick | **yes**: the oldest expired frame's skin buffer is moved into the new frame and refilled with `assign()`, so the steady state allocates nothing |
| S3 | `Server/Source/Match.cpp:1933-1946` `update_vision()` | O(n^2) pair scan over `players_` each snapshot (20 Hz); up to 15 sight ray traces per pair (`line_of_sight`: 3 eyes x 5 points) and a `std::map` insert into `v.sees[tid]` per visible pair. At 104 players that is ~10 700 pairs per snapshot. In a normal 12-player room ~132 pairs. | certain O(n^2), cost estimate | **no** (vision is a gameplay rule; merging it with the snapshot scan / a spatial grid is a bigger change than a safe patch) |
| S4 | `Server/Source/Match.cpp:1950-1958,1961-2002` `tells()` / `send_snapshot()` | `who.sees.find(target.id)` (`std::map`) per viewer/target; `Snapshot mine = snap;` copies the whole snapshot (vector of up to 104 `PlayerSnap`) and allocates per non-bot viewer each 20 Hz snapshot; `encode(mine)` allocates per viewer. | certain | **no** (needs a protocol-neutral snapshot buffer reuse; noted for the next server pass) |
| S5 | `Server/Source/Bots.cpp:362-371` `bot_goal()` hunt branch | `std::vector<Vec3> far` heap-allocated and filled (all places or all spawns) on every hunt call, which happens per hunting bot per 30 Hz bot step. | certain, per bot per tick | **yes**: count and pick in place, same rng calls and same point, no vector |
| S6 | `Server/Source/Bots.cpp:463` and `bot_think` | `p.sees.find(id)` `std::map` lookup per enemy per bot per 30 Hz step; the enemy loop itself is O(bots x players). `bot_fire -> trace_soldiers` scans all players per shot. | certain, inherent AI cost | **no** (noted) |
| S7 | `Server/Source/Bots.cpp:252-345` `bot_goal` | `std::vector<int> path` etc. inside `nearest_cells`/`find_path` loops, and `std::vector<const sf::LevelSpawn*> own` at the anchor hold timer. Gated by objective change / 7 s timer, not every step. | certain, infrequent | **no** |
| S8 | `Server/Source/Match.cpp:1733-1790` shot handling | `std::map<u32, Hurt> total` built per shot (heap per shot, not per tick). | certain, per shot | **no** |
| S9 | `Server/Source/Modes.cpp` | `mode_tick` and BR ticks: allocations found (`List<Player*> humans`, `guns`, nav pools, `br_safe_nodes_`) run on events, zone phases or round starts, not per tick. Not audited line by line; no per-tick allocation pattern found by grep in the tick bodies. | estimate | **no** (not changed) |

Per-frame work that is already inside a cap and needed no change: `GameWorld::update_remote`
(one Hermite sample per player, `deque` pop_front when old), `collect_lights` (players + lamps,
one sight ray per flash/beam lamp), `draw_teammate_tags` (one pass over players, one ray per
candidate over 40 cm, now counted for the overlay), `fb::Pool` (fixed arrays, zero allocation on
spawn, 32 tracers / 32 impacts / 8 flashes), smoke list (checked per grenade/shot, small).

## What was not fixed and why

- **Server vision O(n^2) and snapshot copy (S3, S4)**: they are gameplay/network code with real
  rules attached (who sees whom, per-viewer hidden flags). A safe fix needs a shared scan or a
  reserved buffer plus a second look at the tell rules; not a small patch. This is the largest
  remaining server cost in a full 104-player Battle Royale room.
- **Per-cell scoreboard / damage number / chat strings (10, 11, 12)**: they exist only for short
  UI transients (Tab held, 3 s hits, 10 s chat), not in the steady frame. Caching them would add
  state per row; left for a later pass.
- **Marker distance text and BR/skills strings (13, 14)**: small per-frame formats in specific
  modes; easy follow-ups, left out to keep this patch set reviewable.
- **`MatchAudio` walker map and feedback shooter lookups (15, 16)**: certain map lookups, but
  each is one small ordered-map find inside an already capped per-frame loop; replacing them
  changes audio/feedback files owned by other patch ranges for a few microseconds.
- **Aim assist, `motion()`, `trace_players()` (17-19)**: already capped (8 targets) or per-shot,
  no allocation.

## Perf overlay (client, F7)

- **Key:** `F7`, toggled in `GameWorld::update_local` (`GameWorld.cpp`, next to Esc). Checked
  against `Options.cpp` binds and the client: F3-F6 are chat, F8-F10 are the Dev Console
  (`--dev` only), F1/F2/F11/F12 are unused; F7 is free. `Options.cpp` was **not** touched
  (adding a row would not be a one-line change), so F7 is a fixed, documented key.
- **State:** `perf::Overlay perf_` in `GameWorld` (`Shared/Game/PerfBudget.hpp`). Off by default.
  When off: `perf_.frame()` is one `if (!on) return;` per frame in `update()`, and `draw_hud()`
  checks `perf_.on` once; no scan, no text, no draw. When toggled off it resets.
- **What it shows** (bottom-left corner, above the health plate, same slate card / gold bar /
  `ui::font_bold` 12 px as the HUD; three lines, built with stack `snprintf`):
  1. `NNN fps   N.N ms avg   N.N ms worst` — frames per second, average frame time and worst
     frame time over the last completed 1-second window (from `update(dt)`).
  2. `ping N ms   players N   bots N` — 0 ms offline; players and bots from one pass over
     `players_` (`is_bot_id`, `Rules.hpp:214`); bots are counted by their id range, no protocol
     field was added.
  3. `tracers N   impacts N   tags N` — live pooled tracers and impacts (`fb::Pool` counts) and
     teammate tags drawn this frame (`tags_drawn_`, set by `draw_teammate_tags`).
- The overlay also shows while the HUD is hidden (`H`), and in the normal HUD path. It is not
  drawn while spectating/watching a recording (`draw_watch_hud` path).

## Budget guard (`Shared/Game/PerfBudget.hpp`)

- Caps: `kMaxActiveTracers = 32`, `kMaxActiveImpacts = 32`, `kMaxActiveFlashes = 8` (taken from
  `fb::kMaxTracers/kMaxImpacts/kMaxFlashes` and `static_assert`-locked), `kMaxPlayersScanned =
  104` (`Rules.hpp kMaxMatchPlayers`), `kMaxHudTextBuildsPerFrame = 64`, `kMaxCounterDisplay =
  9999`. `perf::Overlay::set_counts` clamps every counter to its cap. The overlay's player scan
  uses `perf::PlayerCounts` (one pass, players and bots together).
- Text caches `perf::IntText`, `perf::PairText`, `perf::WrapText`: a string is rebuilt only when
  its value changes; `builds()` counts rebuilds so the self-test can prove it.
- Headless self-test: `game/fork/perf_selftest.cpp` (`g++ -std=c++23 -O2 -IShared
  fork/perf_selftest.cpp -o perf_selftest && ./perf_selftest`): **244 checks, 0 failed**. Covers:
  caps, text cache rebuild-only-on-change and identical text to `std::to_string`, overlay off
  costs nothing, window rolls each second (fps / avg / worst recomputed, open-window sums reset),
  counters clamp and clear on reset, merged player scan visits every player once and counts bots.

## Checks run here

- `perf_selftest`: 244 checks, 0 failed.
- Existing self-tests re-run: `feedback_selftest` 127/127, `hud_v2_selftest` 1864/1864,
  `weaponmotion_selftest` 45/45. (`aimassist_selftest` needs `Settings.cpp` linked; it is not
  touched by this pass.)
- `g++ -std=c++23 -fsyntax-only -Wall -Wextra` on every touched C++ file (prepared tree):
  `Client/Source/Game/World/Hud.cpp`, `GameWorld.cpp`, `Death.cpp`, `Objectives.cpp`,
  `Feedback.cpp`, `Server/Source/Match.cpp`, `Bots.cpp` (headers through them). Clean; the only
  warnings are pre-existing (`unused variable 'sw'` in `Hud.cpp` scoreboard footer, `unused
  variable 'w'` in `Match.cpp` shot path, `Screens.hpp` missing initializer). These are
  Windows-only client/server files in the full build; they were syntax-checked on Linux with
  g++ and the vendor headers from the pinned upstream archive.
- `Apply-Fork.py` on a fresh clean checkout of `main` (setup files staged as `Get-Source.ps1`
  does, at commit `493b9e0` which also carries patches 1980-1982): **370 files written**, all
  patches including ours 1860-1867 apply cleanly. The syntax check and self-tests above ran on
  that freshly prepared tree.

## Not checked

- No MSVC build, no Windows run, no GPU frame, no real fps measurement. Nobody has seen this at
  150 fps; the fixes remove allocations and repeated lookups, they do not change look or feel.
- The HUD text cache could show stale text only if a cached input is not in its key (e.g. rating
  label is keyed on label + rating; team header on side/alive/total; objective line on mode,
  side, goal, counts, phase, ceil(phase_left), BR alive/kills and each role's player/role/alive/
  side). Watch for any stale label after a config change in the match.
- Bot count assumes bot ids keep the `kBotIdBase` bit (`Rules.hpp`); the server sets it in
  `Bots.cpp:82` and `Server.cpp:1591`.
- Server vision/snapshot cost (S3, S4) is unchanged and unmeasured.
