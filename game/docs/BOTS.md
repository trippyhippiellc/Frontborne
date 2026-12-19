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
  No protocol change (stays 28).
