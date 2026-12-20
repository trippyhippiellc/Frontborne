# Gun Game (GG, patches 2540-2562)

Gun Game is a new free-for-all mode (`Mode::GunGame`, enum value 16). Every player starts on the
first gun of one fixed ladder of real weapons and moves one gun up on each kill, ending with the
knife. A kill with the knife (the last gun) wins at once. Dying with the knife drops the player
back one gun. Soldiers respawn at a random spawn point. No custom loadouts or attachments.

## Rules and exact values

All tunables are in `Shared/Game/GunGame.hpp` (`namespace lsf::gg`).

| Rule | Value |
|---|---|
| Teams | None: free-for-all, 8 to **12** players (`kMinPlayers = 8`, `kMaxPlayers = 12`) |
| Ladder | 14 guns (`kLadderSize = 14`), light to heavy, ending with the knife |
| Start | Index 0 (`glock23`) |
| Kill advance | Every kill moves one index up (`kill_result`), server sends `Rearm` slot 0 |
| Last gun win | A kill at index 13 (knife) wins at once (`kill_result(...).won == true`); match finishes |
| Knife death | Death while holding the knife drops to index 12 (`death_index`); any other death keeps the gun |
| Respawn | Yes, random spawn point (`mode_spawn`: random yaw + random spawn index); gun = current `gg_index` |
| Loadout | Server forces one slot only (ladder weapon), clears attachments; custom loadout and attachments ignored |
| Time limit | Default **10 minutes** (`kMinutesDefault = 10`); time up winner: highest ladder index, then more kills, then fewer deaths, then lower player id (`gg::better`) |
| Goal | `GoalKind::None`, no score cap; scoreboard column is `Gun` |
| Room rules | `sanitize` clamps seats to 8..12; team balance, free join and observers off |
| Allocations | Per-player byte `Player::gg_index`; no new message, no per-frame allocation; HUD strings use stack buffers |

### The ladder (index 0..13, real weapon table rows)

| # | Model | Weapon | Class |
|---|---|---|---|
| 0 | `glock23` | Glock23 (id 41) | Pistol |
| 1 | `beretta` | Beretta | Pistol |
| 2 | `mp5` | MP5 | SMG |
| 3 | `uzi` | Uzi | SMG |
| 4 | `spas12` | SPAS12 | Shotgun |
| 5 | `m4a1` | M4A1 | Rifle |
| 6 | `ak74` | AK74 | Rifle |
| 7 | `aug` | AUG | Rifle |
| 8 | `hk416` | HK416 | Rifle |
| 9 | `m249` | M249 | Machine gun |
| 10 | `m134` | M134 | Machine gun |
| 11 | `awp` | AWP | Sniper |
| 12 | `m200` | M200 | Sniper |
| 13 | `m9` | M9 Knife (id 54) | Knife |

All 14 models exist in `Shared/Game/Rules.cpp` (`weapon_by_model`), are unique, and are verified
by `gungame_selftest`.

## Server authority, hands and hits

- `Player::gg_index` is the server's single source of truth for the ladder position.
- On spawn and on every change, `Match::gg_change_gun` sets `p.loadout = kNoLoadout`,
  `p.loadout[0] = gg::weapon_id_at(idx)`, clears `attach`, resets clip/reserve, resets bot fire
  state, and sends `Rearm` (`player`, `slot = 0`, `weapon`, `clip`, `reserve`, no attachments).
  The server's hit checks, bot damage and snapshots use that same `p.loadout[0]`, and the client
  replaces slot 0 in its hands from `Rearm`, so all three agree.
- The server sends the ladder index to clients by reusing existing `RoleNow.rank` for every
  Gun Game player in `ModeState` (`send_mode_state`); no new field. The client reads it through
  `role_of(id)->rank` to show the current and next gun.
- Gun drops are disabled in Gun Game. Kill advance happens in `Match::mode_kill`; a knife death
  demotes and emits `GunGameDemoted`. A knife kill sets `gg_winner_` and `check_round` calls
  `finish` at once with `MatchOver::winner_player`.
- Bots follow the same ladder: `bot_think`/`bot_fire` use `p.loadout[0]` (and melee support for
  the knife), so bot accuracy and damage already suit the gun they carry; bots take the same
  advance and knife-demotion rules.

## HUD and feed

- **Current and next gun:** under the objective line `GUN <n> / 14 <weapon name>` and
  `NEXT: <weapon name>`, or `LAST GUN - A KNIFE KILL WINS THE MATCH` on the knife; a slim ladder
  progress bar. Names come from `gg::weapon_name_at(role_of(me_)->rank)`.
- **Feed:** standard kill feed for every kill; `GunGameAdvance` / `GunGameDemoted` mode notes for
  you (`Advanced to <gun>`, `Knife death: back to <gun>`) and a `DROPPED ONE GUN` banner on a
  knife death.
- **Scoreboard:** Kill, Death, **Gun**, Ping (existing `kDeathmatchTab` layout with the `Gun`
  column labelled from `ModeInfo::columns`; the value is ladder index + 1).
- **Loading screen / result screen:** `GUN GAME` from `mode_name`; result screen shows
  `GUN GAME / MATCH COMPLETE` and `WINNER: <soldier> / KNIFE KILL`; game banner shows `YOU WIN`
  or `YOU LOSE`.
- **Quick Play:** 7th chip on Home (`GUN GAME`, solo, This PC starts 12 seats with bots) and
  service queue key `gg` (`Gun Game`, solo only team size 1, max players 12, solo queue).

## Files and patches (2540-2562)

- `Shared/Game/GunGame.hpp` (new): ladder, player limits, pure advance/demotion/standing helpers.
- `game/fork/gungame_selftest.cpp` (new): **103 checks, 0 failed**.
- `game/service/test_gungame.py` (new): team size > 1 rejected, solo queue fills 12 seats,
  two solo humans on team 0.
- `game/fork/patches/2540..2562`: same list as `game/docs/KILL_CONFIRMED.md` (shared rules,
  protocol and client/server wiring).
- `game/Get-Source.ps1`: devcontent list adds `GunGame.hpp` and `KillConfirmed.hpp`.

## Protocol

`kProtocolVersion` goes **39 -> 40** because this round adds two modes (Count 17). The 16-bit
mode bitmasks in `ChannelInfo::modes` and `ServerGames::modes_off` are widened to `u32` and
serialized with `s.u32` (wire-format change); `ChannelDef::modes` and mode-mask function
signatures become `u32`. Gun Game itself adds no message and no field: it reuses `Rearm` for
weapon changes, `RoleNow.rank` for the ladder index, `Score`/`MatchOver` rows for the `Gun`
column, and new `ModeEventKind` values (`GunGameAdvance`, `GunGameDemoted`).

## Not verified

- No Windows build and no in-game play test on Windows were run here; checks ran on Linux
  (g++ 13.3 compile/syntax and headless tests).
- Client hand state and hit agreement were verified at the code/syntax and pure-rule level, not
  in a live networked match.
- Knife melee bot damage and ladder timing were not tuned in play; the shared `map_nav_test`
  (58 checks, 0 failed on the 7 generated maps) covers nav only.
- HUD layout and the knife model in hand were not viewed on screen (no renderer run here).
