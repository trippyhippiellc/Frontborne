# Frontborne shot feedback and combat readability (patches 1780-1819)

This pass adds cheap, code-drawn shot feedback on top of the existing client renderer. There are
no new binary assets, no renderer or rendering-mode change, no protocol change and no new
Options rows. All pool state lives in `Shared/Game/Feedback.hpp`; drawing is in
`Client/Source/Game/World/Feedback.cpp`.

## Audit before this pass

Read from `GameWorld.cpp`, `Effects.cpp`, `Arms.cpp`, `Hud.cpp` and `Objectives.cpp`.

| Event | What the player saw before |
|---|---|
| Gun shot (you) | First-person flash: warm point, one of three star sprites, short side flame, about 0.05 s. Tracer: `flare/tail.bmp` beam that ran from the muzzle at 16,000 cm/s, 260 cm long, 4 cm wide, with no fade; only the first 4 pellets of a shotgun made one; stored in an unbounded `std::vector`; maximum life 1.5 s. |
| Gun shot (bot / remote) | Muzzle flash: one `flare/sf_point_fire01` sprite, 34 cm, for about 0.06 s. Tracer: same white beam from the shooter's drawn muzzle (or eye when no gun was drawn); no colour tie to team or weapon class; no fixed cap. |
| Bullet hits wall / floor | `bullet_mark`: one of three bullet-hole decals, plus a dust puff growing to 26 cm, an impact-smoke puff growing to 48 cm for about 1.1 s, and up to five additive sparks on metal or stone. All went into a 400-entry `puffs_` vector. |
| Bullet hits a player | `blood`: red blood puff and cake sprite, plus a wall/floor blood decal; the server `Damage` message triggered the HUD v2 hitmarker (white, red on kill, bigger on head) and the hit tick. There was no small non-blood hit puff and no cloth-versus-armour difference. |
| Kill | HUD v2 red hitmarker, kill feed row, kill effect at the top of the screen, kill sound/announcer; dead body plays its death clip. No short flinch on a remote/bot model when hit. |
| Teammate identification | No name tags over living teammates in TDM, Team Battle or Battle Royale squads. Only the specific objective/captain/spawn-protection markers in `draw_markers` existed. |

## What changed

### Tracers (cap 32, life 0.09 s)
- Every bullet from your guns, bots and remote players now spawns one pooled tracer from the
  muzzle to the hit point, or to maximum range when nothing is hit. Shotgun pellets are no longer
  capped at four; the 32-entry pool overwrites the oldest live entry when a shotgun fills it.
- Drawn as one thin additive beam (`flare/tail.bmp`) from start to end with alpha fade and width
  taper. Width is 2.2 cm for rifles/SMGs/pistols, 2.6 cm for shotguns/MGs, 3.0 cm for snipers.
- Colour by side, so the source of enemy fire reads at once: yours gold, allies cool blue, enemies
  orange-red. The beam starts at your drawn view-model muzzle (or third-person gun muzzle) and at
  another soldier's drawn gun muzzle when his gun was drawn this frame; it falls back to the
  shooter's eye otherwise.

### Muzzle flash (cap 8 pooled, life 0.055 s)
- Slot 0 is reserved for your own first-person burst, so a crowded fight cannot replace it. Slots
  1-7 recycle the oldest world flash. Other players' bursts are small warm point plus star sprites
  at their drawn muzzle.
- Your first-person burst is a small warm point (27 design units), a short star (17) and a thin
  side flame (8 cm), down from the old 38 / 22 / 12 sizes. It sits at the view-model muzzle, stays
  in the view-model pass, and lasts about three frames at 60 fps. The kill cam's existing flash is
  unchanged.

### Impact effects (cap 32, tiny, pooled)
- Wall / floor hits: the bullet-hole decal stays. The old large dust and smoke puffs and spark
  group were replaced by one small dust puff (6 to 21 cm, 0.30 s) and, on metal, concrete or
  tile, one warm additive spark (4.2 or 3.2 to 0.8 cm, 0.16 s).
- Player hits: a small hit puff with zone flavour. Head and chest make warm armour sparks
  (additive, 4.0 to 0.9 cm, 0.18 s); stomach, arms and legs make a pale cloth puff (5 to 18 cm,
  0.26 s). Existing blood puff and blood decal stay.
- Spawned locally from your traced shot for immediate feedback; remote hits spawn from the
  existing `Damage` message. Local `Damage` messages do not double-spawn it.

### Teammate tags (living teammates only, no walls, 24 m)
- Shown in Team Deathmatch and Team Battle (including Search & Destroy, which is Team Battle's
  bomb mission) and in Battle Royale squads only. Off in free-for-all, solo Battle Royale and
  other modes.
- Each living teammate in front of you gets a tiny downward triangle over the head and a 12 px
  bold name in the team colour with a dark outline. No tag for enemies, dead players, hidden or
  escaped players, or yourself.
- **Choice on walls: tags do not show through walls.** One cheap collision ray from your eye to
  the candidate's head checks it; this avoids clutter and gives no wallhack information.
- Range limit is 24 m (2400 cm), with alpha fading from 19 m. Tags within 58 design units of the
  crosshair are hidden, and tags are off while scoped.
- Drawn from `draw_markers` in the background draw list, under the HUD.

### Hit flinch on remote / bot models
- Added. A remote soldier hit by a `Damage` message gets a client-only 0.14 s tilt of the drawn
  body (2.6 degrees at most, direction taken from the shot's side) with a 1.2 cm lift. It decays
  at 7 per second in `update_remote`. It changes only the model draw matrix; hitboxes, aiming and
  server state are untouched. It is not a full skeletal animation.

### Low-ammo, reload and weapon state
- Not changed.

## Caps and lifetimes

| Effect | Pool cap | Lifetime | Allocation on spawn |
|---|---:|---:|---|
| Tracer | 32 | 0.09 s | none |
| Muzzle flash | 8 (slot 0 local) | 0.055 s | none |
| Impact puff / spark | 32 | 0.16 s to 0.30 s | none |

`fb::Pool` uses `std::array` only. On spawn it reuses an inactive slot, else overwrites the oldest
live entry. `feedback_selftest` measures zero heap allocations over 4096 spawn loops after warm-up.

## Events and protocol

No protocol change is needed. Everything uses messages the client already receives:
`ShotFx` (shooter, weapon, origin, end), `Damage` (attacker, victim, amount, zone, from) and
`Kill` (already handled by HUD v2). `ShotFx` does not carry the hit zone or a separate impact
point for a soldier, so the player-hit puff uses `Damage`'s zone and `from`; the local shooter
gets it immediately from its own trace. No event is missing for the work requested.

## Tests and checks

- `game/fork/feedback_selftest.cpp`: 127 checks, 0 failed. It checks caps 32 / 32 / 8, oldest reuse
  at the cap, lifetime expiry, tracer start/end points, team colours and fade, flash local slot,
  impact kinds, teammate tag visibility (ally shown; enemy, dead, hidden, self, wall and crosshair
  hidden), range limit and fade, and zero heap allocation after warm-up.
- `g++ -std=c++23 -fsyntax-only` clean on `GameWorld.cpp`, `Effects.cpp`, `Objectives.cpp`,
  `Watch.cpp`, `Feedback.cpp`, plus the new `Feedback.hpp` through those translation units.
- Existing self-tests re-run: `combat_selftest` 47/47, `hud_v2_selftest` 1864/1864,
  `ui_layout_selftest` 4086/4086, `movement_selftest` 76/76.
- `Apply-Fork.py` on a fresh clean checkout from `main` (setup files staged as `Get-Source.ps1`
  does): 354 files written, our six patches 1780-1785 apply cleanly.

## Files touched

- New: `game/Shared/Game/Feedback.hpp`, `game/Client/Source/Game/World/Feedback.cpp`,
  `game/fork/feedback_selftest.cpp`, `game/docs/FEEDBACK.md`.
- Patched: `cmake/Sources.cmake`, `GameWorld.hpp`, `GameWorld.cpp`, `Effects.cpp`,
  `Objectives.cpp`, `Watch.cpp`.

## Not checked

No MSVC build, no Windows play test, no GPU render check and nobody has seen this at 150 fps.
Flinch feel, tag size and readability, tracer brightness on bright maps, and first-person flash
size need a real play look on the owner's PC.
