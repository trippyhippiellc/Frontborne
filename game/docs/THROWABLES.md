# Throwables (round 2: smoke grenade and flashbang, patches 2140-2179)

Built-in throwables the player carries and throws in a match: **frag** (round 1, unchanged, see
`fork/FRAG.md`), **smoke grenade** and **flashbang**. All three are server-authoritative, like the
frag: the server owns the count, cooldown, fuse, flight, cloud and blind time. Rules live in
`Shared/Game/Throwables.hpp` (copied from `fork/devcontent/Throwables.hpp` by `Get-Source.ps1`);
the server side is in `Server/Source/Match.cpp` (`on_smoke_action`, `on_flash_action`,
`tick_throwables`, `pop_smoke`, `explode_flash`, `flash_blast`, `smoke_blocks`).

## Numbers

| Value | Number |
| --- | --- |
| Carry | 1 frag, 1 smoke, 1 flash each life; refilled on every spawn (all modes, including BR) |
| Throw (all kinds) | same as frag: 1150 cm/s along the server's aim + 150 cm/s up, gravity 980 cm/s² |
| Bounce | same as frag: normal x0.40, tangent x0.70; rests below 25 cm/s |
| Fixed step | 1/120 s, at most 30 steps a server tick |
| Caps | 16 live per type in a match, 2 live per player per type, 0.5 s between throws of a type |
| **Smoke fuse** | 1.6 s from release; the cloud starts where the canister pops |
| **Smoke radius** | 475 cm; grows linearly from 0 to 475 cm in 1.5 s |
| **Smoke life** | 15.0 s from the pop; the drawing fades over the last 1.5 s |
| **Smoke sphere** | centre 120 cm above the pop point |
| **Flash fuse** | 1.6 s from release; goes off where it is at the end of the fuse |
| **Flash blind distance** | full (2.5 s) at 300 cm or closer, linear to 0 at 900 cm, none past 900 cm |
| **Flash blind facing** | 1.0 looking straight at it (dot >= 0.8), linear down to 0.08 facing straight away |
| **Flash blind time** | `2.5 s x distance falloff x facing falloff`, max 2.5 s; below 0.05 s does nothing |
| **Flash teammates** | x0.85 for teammates (the thrower himself takes the full value) |

## Controls

- **G** (`throw_frag`, default, pad **Start**): throws the selected throwable. On the frag it is
  unchanged: hold to cook, release to throw. On smoke and flash a press throws at once (no cook).
- **J** (`throw_cycle`, default, no pad button): cycles frag -> smoke -> flash. It does not clash
  with the existing defaults (G frag, K pickup, M map, Tab scores, E use, R reload, F drop,
  Shift/Ctrl/Space movement, X/C/Z radio, T spray, O mission, H help, B blood, V/N streak keys,
  1-4 weapons, 5-7 horror items, F1-F12). On a controller the frag/selected throwable stays on
  **Start**; there is no free pad button for cycling, so a pad player uses the frag only.
- Both are rows in `Client/Source/Game/Settings.cpp` (`kActions`), so they are saved/loaded and
  rebindable like the other actions; both appear on Options > Controls > Keybinds.
- HUD: above the ammo plate, three lines `FRAG xN`, `SMOKE xN`, `FLASH xN`; the selected one is
  lit in gold with its throw key, and the cycle key (`J: next`) is under them. The frag fuse bar,
  the `FRAG OUT` / `SMOKE OUT` / `FLASH OUT` cue stay on the shared HUD boxes.

## Behaviour

- **Smoke.** The canister flies, bounces, lands and pops at the end of the 1.6 s fuse. The cloud is
  a sphere of up to 475 cm radius centred 120 cm above the pop point. A sight line (eye to body
  point, the server's `line_of_sight` and its close-range 600 cm rule) that passes through the
  sphere is blocked until the cloud ends (15 s). This is the same check used for walls, so server
  visibility / spotted / snapshot telling, shot validation (`point_open`) and bots all respect it.
  Bots treat the cloud as a no-see, no-shoot zone: no target through it and no trigger pull through
  it. Smoke does not block movement or bullets' collision; it only blocks sight and flash.
  The client draws 12 layered billboards a cloud inside the sphere, growing 1.5 s and fading over
  the last 1.5 s (fixed 16 clouds, 192 sprites worst case, no heap, no per-frame RNG) and greys the
  screen while the eye is inside the cloud.
- **Flashbang.** At the end of the 1.6 s fuse every soldier still in the match (enemies, teammates
  and the thrower) with a line of sight to the blast (map walls and smoke clouds block it) gets
  `blind_seconds(distance to eye, dot(look direction, direction to blast))`; teammates get x0.85.
  The server stores `blind_until` on the soldier and sends `Msg::FlashBlind` to that soldier's
  peer only. The client applies the white-out overlay (`flashed_until_`, already in `Hud.cpp`)
  and plays the ringing cue. A blinded bot drops its target, does not fire and its aim wanders until
  the blind clock runs out. A flashbang does no damage.
- **S&D freeze** (TeamBattle + Mission::Blast, first 2 s): like the frag's blast, the flash blinds
  nobody during the freeze, and a smoke cloud does not block sight until the freeze ends.
- **Round and match end:** round end and match end clear flying and popped smokes, flashes and all
  blinds (`clear_frags()`); post-match throws are ignored. BR downed soldiers cannot throw; a dead
  soldier cannot throw. Throws are validated like the frag: live soldier, not downed, count > 0,
  cooldown elapsed, caps not reached, origin taken from the server's own eye and aim (a wall at
  arm's reach keeps the throw at the eye). No client position or velocity is trusted.
- **Frag:** unchanged. Same numbers, same `on_frag_action`, same `FragFx` op 0/1 for kind 0.

## Protocol (37)

`kProtocolVersion` is **40** now (was **37** when this round landed; Free-for-All raised it to 38, Gunsmith to 39, Kill Confirmed and Gun Game to 40). Changed together on client and server:

- `Msg::FragAction` gains `kind` (`u8`: 0 frag, 1 smoke, 2 flash). `op` keeps its meaning for the
  frag (0 start cook, 1 release); smoke and flash use `op 1` only.
- `Msg::FragFx` gains `kind`, `smokes_left`, `flashes_left`; op 0 = thrown (all kinds), op 1 =
  gone off / popped (frag blast, smoke cloud centre, flash detonation).
- New `Msg::FlashBlind` (server -> blinded soldier): `player`, `seconds`.
- `Game/Throwables.hpp` is a new header (copied by `Get-Source.ps1`).

## Audio

Generated cues (deterministic, `tools/audio_extra.py`, written to `audio/manifest.json` and
`audio/*.wav` by `tools/gen_audio.py`): `smoke_pop` (canister thud and gas), `smoke_hiss` (cloud
hiss), `flash_bang` (detonation) and `flash_ring` (the blinded ringing). `MatchAudio::explosion`
keeps the archive names (`SmokeGrenadeImpact`, `FlashBang`) when they exist and falls back to
`smoke_pop` + `smoke_hiss` and `flash_bang`; `MatchAudio::flash_blind(seconds)` plays `flash_ring`
in your own head for the blind the server gave you. `audio_check.py` and `audio_check2.py` pass.

## Tests and limits

- `fork/grenade_selftest.cpp` (frag, unchanged): 59 checks, 0 failed.
- `fork/throwables_selftest.cpp` (new): 94 checks, 0 failed. Covers shared numbers, smoke lifetime
  and growth, a sight line through the cloud blocked and around it clear (sphere helper and the
  real `line_of_sight`), smoke expiry, caps/cooldown/downed/post-match rejection, flash blind by
  distance, facing, teammates, self, walls and smoke, flash fuse/caps/cooldown, S&D freeze for
  both, and a blinded bot (blind clock set, bot ticks without firing, clock expires).
- `hud_v2_selftest` 1864, `hud_selftest` 54, `bot_modes_selftest` 92, `perf_selftest` 244: 0 failed.
- Not verified here: no MSVC build and no Windows play run, so the on-screen HUD layout, the white
  flash, the smoke billboards and the new audio were not seen or heard in the game; the client
  files were checked with `g++ -std=c++23 -fsyntax-only -Wall -Wextra` only.
