# Frontborne training range

The training range is a solo place to try every gun, look at every soldier look and practice
aim and throwables. Nothing there counts: no rank, no statistics, no K/D, no shop and no weapon
wear. It uses the existing **Training** game type (`Mode::Training`, value 7, no teams, no score
goal, no timer) and adds the `training_range` map and the range rules in `Shared/Game/Training.hpp`
(patches 2420-2459).

## How to enter

1. Start the game and open **Home**.
2. Click the **TRAINING** tile (next to Quick Play and Battle Royale). The card reads
   `SOLO RANGE / NOTHING COUNTS`.
3. The Training panel shows the line **NOTHING HERE COUNTS: NO RANK, NO STATS, NO K/D, NO SHOP.**
4. Click **PLAY**. The game starts a local This PC match: solo (one seat), `Mode::Training`,
   map `training_range`, no bots that fire back.

The service never makes a room for it: the queue mode `training` is refused
(`service/matchmaking.py`), the room is solo only (`sanitize` cuts it to one seat) and the match
end skips the report, rewards and wear (existing Training rules).

## The map (`game/maps/training_range.json`)

A flat 90 x 80 m walled yard with a concrete firing pad and a metal firing lane. The map is built
by `game/tools/mapgen.py` like the other maps (id `training_range`, offered only for
`training`).

* **Firing line**: the player starts at (0, -20) facing north every time (spawn index 0).
* **25 m lane**: four still steel plates at z = +5, 2.5 m apart (x = -3.75, -1.25, 1.25, 3.75),
  with steel plate covers in front of a concrete backstop.
* **50 m lane**: four still steel plates at z = +30, same spacing, same backstop.
* **Moving targets**: one slow rail target (1.5 m/s) at the 25 m lane (x = 6.5) and one fast rail
  target (4 m/s) at the 50 m lane (x = -6.5). The speed scale is `training::move_scale`
  (`clamp_move_scale`), adjustable from the dev console in code; see "Not verified" below.
* **Weapon wall**: a metal wall panel at (-6, -18.5) next to the firing pad.
* **Throwable bay**: three wooden bins at (5..7, -18.5): frag, smoke and flashbang.
* **Mannequin row**: ten personal spawn points at z = -8, x evenly spaced from -7 to +7, one for
  each look in `Cosmetics.hpp`, facing the player.

## What is in it

* **Targets and hit feedback**: the lane plates are range actors (`[TARGET] 1..10`, target bots
  with `BotSkill::Target` that stand still and never fire). A hit uses the existing hit feedback:
  the hit marker, the ping (`audio_->hit_confirm`) and the "ENEMY" hit-zone diagram on the right
  showing the part hit (head / body / arm / leg).
* **Weapon wall**: stand within 220 cm of the panel and hold **Use**. The gun in hand cycles
  through every weapon the game knows: the base roster (`weapons()`, including the six pack guns
  82-87) and the session's pack / remake weapons when installed (`dev::append_weapons`). The
  server sends the new gun with the existing `Rearm` message. Ammo is unlimited (the reserve is
  topped up) and the normal magazine and reload are kept.
* **Mannequins**: one standing soldier per look id in `Cosmetics.hpp`, derived from `looks()`
  (never a fixed list). Each carries its look id (`Spawn.look`) and name `[LOOK] <look name>`,
  and uses the same body-model path as a real player (`look_model`, e.g. LOOK08 -> `v3recon`), so
  a look whose model fails to load shows the normal missing-model marker instead of crashing.
* **Throwable bay**: stand within 220 cm of the bins and hold **Use**. You get one frag, one
  smoke and one flashbang again (the normal carry of each life).
* **HUD strip**: an always-on line at the top centre shows `TRAINING  HITS n  BEST <HEAD|BODY|LIMB|NONE>
  <weapon name>  [K] RESET  USE AT WALL: NEXT GUN`. **K** resets the target hit count and best
  zone.
* **Range light (day/night)**: skipped. The map uses the normal day bake; no new renderer mode.

No new renderer mode, model or material is added. The range reuses the existing soldier models,
hit feedback and `Rearm` message; the per-frame path adds one text line and one hit counter.

## Tests

* `fork/training_selftest.cpp` (65 checks): mode rules (solo only, no stats, no shop, no service
  room, no report), weapon wall over the real weapon list including pack guns 82-87, target lanes
  and hit board, hit-zone mapping to the existing feedback parts, look mannequins derived from
  `Cosmetics.hpp`, throwable bins, and `maps/training_range.json` validity.
* `tools/mapload_test.cpp`: the default map list now includes `training_range` (runs with a data
  folder).
* `tools/maplayout_check.py`: `--only training_range` checks spawn safety, connectivity and the
  red/blue sightline (passes here).
* `service/test_training.py`: the service refuses the `training` queue mode for every team size.
* `fork/consistency_check.py` and the full existing selftest set.

## Not verified on Windows

* Not built with MSVC 2022 and not run in the game here. The client and server patches were only
  compiled as far as the shared self-tests and `g++ -fsyntax-only` checks on this Linux machine.
* The moving targets are data in `Training.hpp` (speed, rail position); the server places the two
  moving-range actors with the other range actors, but there is no rail motion code in the renderer
  or server tick on Windows yet. Check the two `[TARGET]` actors at the lane ends.
* The weapon wall and throwable bins use the existing **Use** action; confirm the Use key prompt
  and the `Rearm` gun swap in a live Windows match.
* The HUD strip is drawn with the existing HUD text helper; check its position at 16:9 and 4:3.
* The range actors are target bots (soldier models), not separate plate geometry; the plate
  covers are map geometry. Confirm the look and name labels read well.
* The dev-console speed control is a shared value (`training::move_scale`); it has no in-game
  console command wired yet.
