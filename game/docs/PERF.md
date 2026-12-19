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
| Marker distances/labels | `Objectives.cpc!€‘É…İ}µ…É­•ÉÍ€ğ€”¸Á™µ€°Í¥Ñ”±•ÑÑ•È°‰½µˆ€Àè”ÀÉ‘€°½¹Í½±”a€ÕÍ”ÍÑ…¬‰Õ™™•ÉÌìÉ…Ñ”¥Ñ•´¹…µ”¥Ì½¹ÍĞ¡…È©€¸M…µ”Ñ•áĞ¸ğ)ğ	HÁ…¹•°°É…Ñ”ÁÉ½µÁĞ°Í­¥±±Ìğ=‰©•Ñ¥Ù•Ì¹ÁÁ€ğMÅÕ…¡•…‘•È…¹=]8€•ÔÍ€ÍÑ…¬Í¹ÁÉ¥¹Ñ™€ìÍÅÕ…¹…µ”ÍÑÉ¥¹}Ù¥•İ€ìÉ…Ñ”Q-€¸¸¹€ÁÉ½µÁĞ…¡•½¸ÍÑ…Ñ”°½İ¹•È°…µµ¼°Ñ¥•È°‰¥¹°Á…‰¥¹½­¥¹°µ½‘”…¹µ…ÀìÕ¹‘•…Ñ¥Ñ±”½½½±‘½İ¸ÍÑ…¬‰Õ™™•ÉÌìÍ­¥±°­•ä¹…µ•Ì…¡•Á•ÈÍ±½Ğ½¸‰¥¹½‘”¸ğ)ğÕ‘¥¼İ…±­•È±½½­ÕÀğ5…Ñ¡Õ‘¥¼¹¡ÁÁ€ğİ…±­•ÉÍ}€¥ÌÍÑèéÕ¹½É‘•É•‘}µ…Á€°É•Í•ÉÙ•Ñ¼€ÄÈà¥¸Ñ¡”½¹ÍÑÉÕÑ½È¸M…µ”]…±­•ÈÍÑ…Ñ”½ÍÑ•À¸ğ)ğ™™•ĞÁ½½±Ìğ™™•ÑÌ¹ÁÁ€±½…‘}•™™•Ñ}…ÉÑ€ğ…Í•Í}€…¹ÁÕ™™Í}€É•Í•ÉÙ”Ñ¡•¥È…ÁÌ½¹”¸ğ()±°¹•Ü±¥•¹Ğ…¡•Ì…É”±•…É•¥¸…µ•]½É±èéÍÑ…ÉÑ}±½…‘¥¹€€¡µ½‘”°Á¡…Í”½Èµ…À¡…¹”¤¸((ŒŒŒM­¥ÁÁ•€¡İ¥Ñ É•…Í½¸¤((´€¨©••‘‰…¬¹ÁÁ€Í¡½½Ñ•È±½½­ÕÁÌ€ ŒÄØ¤¨¨è½É‘•É•µ…À™¥¹°¹¼…±±½…Ñ¥½¸ì‰½Õ¹‘•‰äÑ¡”€ÌÈµÑÉ…•È€¼(€€àµ™±…Í Á½½±Ì…¹Ñ¡”…¹¡½ÈÉÕ¹Ì½¹”Á•ÈÑÉ…•È±¥™•Ñ¥µ”¸¡…¹¥¹œÁ±…å•ÉÍ}€İ½Õ±Ñ½Õ …±°±¥•¹Ğ½‘”¸(´€¨©…µ•]½É±èéµ½Ñ¥½¸ ¥€€ ŒÄà¤¨¨èÑÉ…¹ÍÁ…É•¹ĞÍÑÉ¥¹}Ù¥•İ€™¥¹°¹¼…±±½…Ñ¥½¸ì­•ä…±É•…‘ä½¸ÍÑ…¬¸(´€¨©ÑÉ…•}Á±…å•ÉÌ ¥€€¼¡¥Ñ}µ•Í¡}™½È ¥€€ ŒÄÜ¤¨¨èÁ•È‰Õ±±•ĞÁ•±±•Ğ½¸„Í¡½Ğ°¹½ĞÁ•È™É…µ”¸(´€¨©™™•ÑÌ¹ÁÁ€•É…Í•}¥™€€ ŒÈÀ¤¨¨è¥¸µÁ±…”É•µ½Ù…°™É½´‰½Õ¹‘•½¹Ñ…¥¹•ÉÌ°¹¼…±±½…Ñ¥½¸ì½É‘•È­•ÁĞ¸(´€¨©±…ÍÑ}Í¡½Ñ}€™½Éµ…Ğ€ ŒÈÈ¤¨¨è½¹”Á•ÈÍ¡½Ğ°É•…‰äÑ•ÍÑÌì­•ÁĞ¸(´€¨©A•ÈµÙ¥•İ•È•¹½‘•Á…­•ĞÙ•Ñ½È¨¨èM•ÉÙ•ÈèéÍ•¹‘€µ½Ù•ÌÑ¡”Ù•Ñ½È¥¹Ñ¼Ñ¡”¹•ĞÅÕ•Õ”°Í¼Ñ¡…ĞÙ•Ñ½È(€ÍÑ¥±°…±±½…Ñ•ÌÁ•ÈÙ¥•İ•Èì½¹±äÑ¡”A±…å•ÉM¹…Á€½Áä…¹É•½É‘¥¹œ•¹½‘”…É”É•ÕÍ•¸((ŒŒŒ¡•­Ì¡•É”((´Á•É™}Í•±™Ñ•ÍÑ€è€¨¨ÈĞĞ¡•­Ì°€À™…¥±•¨¨€¡Õ¹¡…¹•ì…ÁÌ°Ñ•áĞ…¡•Ì°½Ù•É±…äİ¥¹‘½Ü°µ•É•Í…¸¤¸(´Á•É™}É½Õ¹É}Í•±™Ñ•ÍÑ€è€¨¨ÄÈ¡•­Ì°€À™…¥±•¨¨¸M••‘•¡•…‘±•ÍÌÍ•¹…É¥¼€¡Á•É™}É½Õ¹É}Í•¹…É¥¼¹¡ÁÁ€¤è(€€ÄÀĞÍ½±‘¥•ÉÌİ¥Ñ Á½Í¥Ñ¥½¹Ì°€ÄØÍ••‘•İ…±±Ì°Ñ•…µÌ°½‰Í•ÉÙ•ÉÌ°‘½İ¹•½¹½Ğµ±½…‘•°É••¹ĞÍ¡½ÑÌ°(€…ÁÑ…¥¹Ì…¹I•½¸™±…œ°µ½Ù•½Ù•È€ÌÑ¥­Ì¸=±Á…¥È±½½ÀÙÌÙ¥Í¥½¸èéÍ…¹€Í••Ìµ…ÁÌ¥‘•¹Ñ¥…°½¸…±°(€€ÌÑ¥­Ì¸A•ÈµÙ¥•İ•ÈÍ¹…ÁÍ¡½Ğ‰åÑ•Ìè½±M¹…ÁÍ¡½Ğµ¥¹”€ôÍ¹…Àí€€¬¥¹±¥¹”µ…Í¬€¬•¹½‘•€ÙÌÉ•ÕÍ•½Áä(€€¬Ù¥Í¥½¸èéµ…Í­}Õ¹Í••¹€€¬•¹½‘•}¥¹Ñ½€‰åÑ”µ¥‘•¹Ñ¥…°™½È€¨¨ÈÜäÙ¥•İ•ÈÍ¹…ÁÍ¡½ÑÌ¨¨ì•¹½‘•}¥¹Ñ½€€ôô(€•¹½‘•€½¸…±°€ÌÍ¡…É•Ñ¥­Ìì‰åÑ•Í}•ÅÕ…°€ô€ÈàÉ€€ ÈÜä€¬€Ì¤¸±Í¼€Ğ¡•­Ì™½ÈÍ½É•‰½…É½‘…µ…”Ñ•áĞ(€…¡•ÌèÍÑ•…‘ä™É…µ•ÌÉ•‰Õ¥±¹¼Ñ•áĞ¸(€œ¬¬€µÍÑõŒ¬¬ÈÌ€µ<È€µ%M¡…É•™½É¬½Á•É™}É½Õ¹É}Í•±™Ñ•ÍĞ¹ÁÀ€µ¼Á•É™}É½Õ¹É}Í•±™Ñ•ÍÑ€¸(´á¥ÍÑ¥¹œÑ•ÍÑÌ½¸Ñ¡”ÁÉ•Á…É•ÑÉ•”è¡Õ‘}ØÉ}Í•±™Ñ•ÍÑ€€¨¨ÄàØĞ¼ÄàØĞ¨¨°™••‘‰…­}Í•±™Ñ•ÍÑ€€¨¨ÄÈÜ¼ÄÈÜ¨¨°(€½µ‰…Ñ}Í•±™Ñ•ÍÑ€€¨¨ĞÜ¼ĞÜ¨¨¸(´œ¬¬€µÍÑõŒ¬¬ÈÌ€µ™Íå¹Ñ…àµ½¹±ä€µ]…±°€µ]•áÑÉ…€½¸•Ù•ÉäÑ½Õ¡•™¥±”½¸„™É•Í ÁÉ•Á…É•ÑÉ•”è±•…¸ì½¹±ä(€ÁÉ”µ•á¥ÍÑ¥¹œİ…É¹¥¹ÌÉ•µ…¥¸€¡Õ¹ÕÍ•Ù…É¥…‰±”€Ü€¥¸5…Ñ ¹ÁÁ€Í¡½ĞÁ…Ñ °Õ¹ÕÍ•Ù…É¥…‰±”€ÍÜ€¥¸(€!Õ¹ÁÁ€°MÉ••¹Ì¹¡ÁÁ€µ¥ÍÍ¥¹œ¥¹¥Ñ¥…±¥é•È¤¸(´ÁÁ±äµ½É¬¹Áå€½¸„™É•Í ±•…¸¡•­½ÕĞ½˜µ…¥¹€€¬Á¥¹¹•ÕÁÍÑÉ•…´€¬•ĞµM½ÕÉ”½Á¥•Ìè…±°Á…Ñ¡•Ì(€¥¹±Õ‘¥¹œ€ÈÀØÀ´ÈÀÜÀ…ÁÁ±ä±•…¹±ä€ Ìäà™¥±•ÌİÉ¥ÑÑ•¸¥¸Ñ¡”ÁÉ”µÍÁ±¥Ğ¡•¬ì€ÈÀØØ¼ÈÀØä¼ÈÀÜÀ…É”Ñ¡”Í…µ”(€¡Õ¹­ÌÍÁ±¥Ğ™½ÈÕÁ±½…¤¸((ŒŒŒ9½ĞÙ•É¥™¥•((´9¼5MY‰Õ¥±°¹¼]¥¹‘½İÌÉÕ¸°¹¼±¥Ù”™É…µ”Ñ¥µ”½ÈÁ¥¹œµ•…ÍÕÉ•µ•¹Ğ¸Q¡”Í•ÉÙ•ÈÍ…¸ÍÑ¥±°‘½•ÌÑ¡”(€Í…µ”½É‘•É•Á…¥ÉÌ…¹Ñ¡”Í…µ”±¥¹•}½™}Í¥¡Ñ€É…åÌ™½ÈÁ…¥ÉÌ½ÕÑÍ¥‘”€ØÀÀ´…¹€ÌÀÀÀ´ìÑ¡”…¥¸¥Ì(€É•µ½Ù•ÍÅÕ…É”É½½ÑÌ°µ…À±½½­ÕÁÌ½…±±½…Ñ¥½¹Ì…¹Á•ÈµÙ¥•İ•ÈÍ¹…ÁÍ¡½ĞÙ•Ñ½È…±±½…Ñ¥½¹Ì°¹½Ğ™•İ•È(€…µ•Á±…äÉ…åÌ¸(´±¥•¹Ğ…¡•Ì­••ÀÑ¡”Í…µ”É•¹‘•É•Ñ•áĞ‰ä½¹ÍÑÉÕÑ¥½¸ì¹¼ÍÉ••¸İ…ÌÙ¥•İ•¸¡•¬Í½É•‰½…É(€¹Õµ‰•ÉÌ°‘…µ…”ÍÑ…­Ì°¡…Ğ¡•…‘Ì°	HÉ…Ñ”ÁÉ½µÁĞ…¹Õ¹‘•…Í­¥±°­•åÌ¥¸„µ…Ñ ¸(´	½Ğ½Õ¹Ğ…ÍÍÕµ•Ì‰½Ğ¥‘Ì­••ÀÑ¡”­	½Ñ%‘	…Í•€‰¥Ğ€¡IÕ±•Ì¹¡ÁÁ€¤ìÑ¡”Í•ÉÙ•ÈÍ•ÑÌ¥Ğ¥¸	½ÑÌ¹ÁÀèàÉ€(€…¹M•ÉÙ•È¹ÁÀèÄÔäÅ€¸(´M•ÉÙ•ÈÙ¥Í¥½¸½Í¹…ÁÍ¡½Ğ½ÍĞ€¡LÌ°LĞ¤İ…Ì…‘‘É•ÍÍ•…‰½Ù”ìÍÑ¥±°¹¼±¥Ù”µ•…ÍÕÉ•µ•¹Ğ¸