# Frag grenades (throwables round 1, patches 1700-1714)

Server-authoritative built-in frag grenade (M67 / first `GrenadeKind::Frag` weapon id), separate
from the original throwable-slot weapons. Rules live in `Shared/Game/Frag.hpp`, the server side in
`Server/Source/Match.cpp` (`on_frag_action`, `tick_frags`, `frag_blast`).

## Numbers

| Value | Number |
| --- | --- |
| Fuse | 3.0 s from release |
| Cook | hold G; subtracts hold time from the fuse (0.5 s cooked = 2.5 s left); 3.0 s in hand explodes at the thrower |
| Blast radius | 550 cm (5.5 m) |
| Damage | 120 at the centre to 20 at the rim, linear; 0 outside |
| Self damage | x0.75 |
| Throw speed | 1150 cm/s along the camera aim + 150 cm/s upward (fixed medium overhand lob) |
| Gravity | 980 cm/s² |
| Bounce | normal speed x0.40, tangential x0.70 on impact; rolling contact x0.985 a step; rests below 25 cm/s |
| Collision sphere | 5 cm |
| Fixed step | 1/120 s, at most 30 steps a server tick |
| Caps | 16 live in a match, 2 live per player, 0.5 s between throws |
| Carry | 1 frag each life, refilled on every spawn (all modes, including BR) |

## Controls

- Keyboard: **G** default (`throw_frag` action): hold to cook, release to throw. Pick up weapon
  moved from G to **K** by default.
- Controller: **Start** (`eng::kPadStart`). Both are rebindable like other actions and appear on
  Options > Controls > Keybinds.

## Behaviour

- Client sends `Msg::FragAction` (`op 0` start cook, `op 1` release). The server owns the count,
  cook clock, aim (its own `yaw`/`pitch`/position), throw origin, flight, fuse, blast and damage. A
  client cannot set its explosion position or throw without a live frag, while dead/downed, during
  cooldown, or over a cap.
- Explosion uses `proto::HitZone` hitboxes from the victim's real posed body mesh (representative
  body when no character data), no padding; distance is measured to the hit point on the body.
  A map wall between blast and body blocks it. `Damage.from` is the blast point, so existing damage
  arcs point at the explosion.
- Killing blow carries `kKillGrenade`, so normal kill feed, score (`KillScore`: 2 + 1) and XP flow.
- S&D (`TeamBattle` + `Mission::Blast`): no blast damage at all during the opening 2 s freeze
  (`round_started_` window); the planted bomb is only an objective and is never touched by blasts.
  Round end and match end clear live and cooking frags; post-match throws are ignored.
- BR: starts with 1 frag per life like other modes; a downed soldier cannot throw (and cooking is
  cancelled by going down). Enemy blasts shorten a downed soldier's bleed-out through the normal
  downed-damage path; self blasts do not hurt a downed soldier.
- Bots: a small avoidance rule in `Bots.cpp::bot_think` overrides their movement directly away
  from any live frag within 85% of the blast radius. Bots do not throw frags in this round.
- Client renders the server's projectile with the shared fixed-step flight math using the existing
  simple grenade mesh (fixed array, no heap), plays the throw/fire cue and the explosion cue
  (`MatchAudio::explosion`: archive `Explosion`, else new `frag_explode` cue), shows the throwable counts above
  the ammo plate (`FRAG xN [G]`; smoke and flash lines in `docs/THROWABLES.md`), a fuse bar while
  cooking, and a short `FRAG OUT` cue using the shared HUD boxes.
- Protocol: `Msg::FragAction` (client) and `Msg::FragFx` (server: id, owner, op 0 thrown / 1
  exploded, weapon, origin, velocity, fuse, owner frags left); `kProtocolVersion` is **38** now (37 since
  throwables round 2 added the smoke grenade and the flashbang, see `docs/THROWABLES.md`; round 1
  landed at 36; Free-for-All raised it to 38).
