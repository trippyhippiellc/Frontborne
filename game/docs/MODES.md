# Frontborne match modes

This page covers the Frontborne game types and their rules as the code plays them. The shared
tables are in `Shared/Game/Rules.hpp` and `Shared/Game/Rules.cpp` (`ModeInfo`, `mode_info`), the
shared rule math in `Shared/Game/MatchRules.hpp`, the map compatibility list in
`Shared/Game/Modes.cpp` (`mode_offers`), the server rules in `Server/Source/Match.cpp` and
`Server/Source/Modes.cpp`, and the client display in `Client/Source/Game/World/`.

## Free-for-All (FFA)

Free-for-All is a new mode (`Mode::FreeForAll`, enum value 13) added in patches 2220-2234.
Every player fights every other player and every bot. There are no teams, no team score and no
team kill check: every other living soldier is an enemy.

| Property | Value | Where |
|---|---|---|
| Teams | none (`ModeInfo::teams == false`, everyone is on `Team::None`) | `Shared/Game/Rules.cpp` |
| Win condition | one player's own kills (`GoalKind::PlayerKills`) | `Shared/Game/Rules.cpp` |
| Kill goal | default 30, range 10..100 in steps of 5 (`goal_label` "Kills") | `Shared/Game/Rules.cpp`, `Shared/Game/MatchRules.hpp` |
| Time limit | default 10 minutes (600 seconds) | `Shared/Game/Rules.cpp` |
| Respawn | yes, same delay as Team Deathmatch (`kRespawnDelay`) | `Server/Source/Match.cpp` |
| Scorestreaks | yes, earned by the killer's own score, same thresholds as Team Deathmatch | `Server/Source/Match.hpp`, `Server/Source/Match.cpp` |
| Maps | every map that offers the standard modes (same list as Team Deathmatch) | `Shared/Game/Modes.cpp` |
| SP / XP | reuses the Team Deathmatch / unranked report path; no new values | `Server/Source/Match.cpp` |
| Menu label | "Free-for-All" (short name "FFA") | `mode_info` |

### Rules

- **No teams.** Each player has their own kills, deaths and points score. Team scores (`red_`,
  `blue_`) stay 0 and are not shown. `Match::enemies` returns true for any two different soldiers
  in FFA (`ffa_are_enemies`), so hit checks, vision scan, anti-cheat, grenades, air strikes and
  sentries treat every other soldier as an enemy. There is no team kill in FFA.
- **Score limit.** A player's kill count reaches the kill goal (`ffa_goal_reached`) and the match
  ends at once (`Match::check_round`). Normal kill points (2 a kill, plus headshot, grenade,
  knife, double and multi bonuses) are credited to the killer only.
- **One winner.** When the match ends (`Match::finish`), the winner is the best standing: kills
  first, then points score, then fewer deaths, then the lower player id (`ffa_better`,
  `ffa_winner_index` in `Shared/Game/MatchRules.hpp`). A full match therefore always has exactly
  one winner.
- **10-minute limit.** The clock runs for the room's `minutes` (10 by default). If nobody reached
  the kill goal when it runs out, the match ends and the best standing wins by the same rule.
- **Respawn.** Like Team Deathmatch: a dead soldier comes back after `kRespawnDelay` at a free
  teamless spawn point of the map. Bots respawn the same way.
- **Solo only.** A Free-for-All player is always alone: there are no sides to join and no party
  size. The Quick Play queue sends team size 1 (`ffa_solo_only`) and the service refuses a party
  of two or more for the `ffa` queue (`service/matchmaking.py`). A custom room can still hold up
  to 16 free-for-all players (default fill in Quick Play: 8 seats, 7 bots).

### Bots

Bots reuse the existing server bot AI (`Server/Source/Bots.cpp`, `Shared/Game/BotModes.hpp`); no
FFA-only bot is added.

- The bot target loop uses `botm::ffa_target_valid(self, other, alive, observer)`: every other
  living soldier is a valid target, bot or human. Team is not part of the rule, so a bot does
  not treat any soldier as a friend or as an old team mate.
- The nearest valid target is taken (the nearest living soldier by distance; `ffa_nearest_target`
  is the same pick as a pure function). Smoke, flash blindness and line of sight work as in the
  other modes.
- Bots respawn like Team Deathmatch and hunt with the shared bot AI. FFA has no objective, so
  `bot_mode_goal` returns false and the normal hunt / fight logic runs.

### HUD and menus

- **Scoreboard (Tab):** one list of every soldier, sorted by points score (then kills, then fewer
  deaths), with name, kills, deaths and ping. No team halves and no team score line.
- **Top bar:** the match clock (time left), your kills and the leader's name and kills, for
  example `YOU 7   LEADER Ghost 12` (or `YOU 7   LEADING` when you lead). The text is rebuilt
  only when your kills or the leader changes; no per-frame allocation.
- **Kill feed and scorestreaks:** unchanged. Scorestreaks go to the killer; the streak slots show
  for FFA as they do for Team Deathmatch.
- **Loading screen:** shows `FREE-FOR-ALL` (the mode name in capitals).
- **Menus:** Home > Quick Play > **FREE-FOR-ALL** (solo; PLAY starts an 8-seat This PC match with
  bots, or queues the `ffa` Quick Play queue when signed in to the service). The old room screen
  (Custom / Private room, Make Room) also offers Free-for-All in its game type selector, with the
  kill goal and time selectors.
- **Match end:** `YOU WIN` when you are the winner, `YOU LOSE` otherwise.

### Protocol

`kProtocolVersion` goes from 37 to 38 (`Shared/Game/Rules.hpp`). No new message and no new field
is added: player records already carry a team byte (`Team::None`), `Score` already carries one
row per player, and `MatchOver::winner_player` already names the winner of a teamless match. The
bump is needed because `RoomSettings::mode` gains the new value `FreeForAll = 13`; an older peer
would treat 13 as unknown and fall back to team 0.

### Not covered

- No separate FFA ranking, rating or leaderboard (unranked only, like the other Quick Play modes).
- No team-based FFA variants (no factions, no squad FFA).
- No Windows build or in-game play test yet; see the selftest `fork/ffa_selftest.cpp`.

## Domination (DOM)

Domination is a new team mode (`Mode::Domination`, enum value 14) added in patches 2380-2399.
Two sides fight over three flags, A, B and C. A soldier stands on a flag to capture it; every
flag a side holds scores one point a second. The first side to the score cap (default 200) or
the higher score when the 10 minute clock runs out wins; a tie goes to the side holding more
flags. Soldiers respawn. The full rules, values, flag placement, bot behaviour and the list of
things not verified are in `game/docs/DOMINATION.md`; all tunables are in
`Shared/Game/Domination.hpp`.

## Kill Confirmed (KC)

Kill Confirmed is a new team mode (`Mode::KillConfirmed`, enum value 15) added in patches
2540-2562. Every fallen soldier drops a dog tag; an enemy tag confirms the kill (+1 score),
your own side's tag denies the enemy (+1 for your team). Tags last 10 seconds, the score cap is
75 (25..200 by 25), the clock is 10 minutes and soldiers respawn. Teams only (the mode list has
no solo variant). Full rules, values, bot policy and unverified items are in
`game/docs/KILL_CONFIRMED.md`; all tunables are in `Shared/Game/KillConfirmed.hpp`.

## Gun Game (GG)

Gun Game is a new free-for-all mode (`Mode::GunGame`, enum value 16) added in patches 2540-2562.
8 to 12 players climb one fixed ladder of 14 real guns, light to heavy, ending with the knife;
each kill moves one gun up, a knife kill wins at once, and a knife death drops one gun. Random
respawns, no custom loadouts or attachments, 10 minute clock. Full rules, ladder, bot behaviour
and unverified items are in `game/docs/GUNGAME.md`; all tunables are in `Shared/Game/GunGame.hpp`.

Both modes raise `kProtocolVersion` to **40** because 17 modes widen the mode bitmasks to `u32`
(see `game/README.md`).

## Other modes (unchanged)

The existing game types keep their own rules and values. TDM, Search & Destroy and Battle Royale
are covered by the existing self-tests (`matchrules_selftest`, `bot_modes_selftest`,
`combat_selftest`, `hud_v2_selftest`, `ui_layout_selftest`), and FFA adds no per-frame work to
them.

| Mode | Teams | Goal | Respawn |
|---|---|---|---|
| Team Battle (Search & Destroy and the map's other missions) | yes | rounds to win (default 5, 3 minutes a round) | no (round) |
| Team Deathmatch | yes | team points (default 100, 10 minutes) | yes |
| Single Battle | no | own kills (default 30, 10 minutes) | yes |
| Sniper Mode | yes | team kills (default 30, 10 minutes) | yes |
| Capture the Captain / Captain Mode | yes | rounds to win | yes (round) |
| Horror Mode / Horror Mode 2 | yes (humans vs undead) | rounds | depends |
| Training | no | none | yes |
| Team Slayer | yes | team points | yes |
| Occupy | yes | rounds to win | no (round) |
| Kill Confirmed | yes | team confirms (default 75, 10 minutes) | yes |
| Gun Game | no | climb the 14-gun ladder; knife kill wins (10 minutes) | yes |
| Pirate Mode | yes | team points | yes |
| Battle Royale | no (squads optional) | last one standing, 15 minutes | no |
| **Free-for-All** | **no** | **own kills, default 30, 10 minutes** | **yes** |
| **Domination** | **yes** | **team points from 3 held flags (default 200, 10 minutes)** | **yes** |

Single Battle (the original's free-for-all game type) is left exactly as it was, including its
own selftest values.
