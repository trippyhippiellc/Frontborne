# Frontborne controller aim, response curve and aim assist (patches 1820-1829)

## Audit: how the pad played before this pass

- **Reading the pad.** `Client/Source/Game/App.hpp` exposes `App::pad_in_hand()` (the engine
  `eng::Gamepad` in `Client/Source/Engine/Platform/Gamepad.cpp`): the pad must be connected,
  switched on in Options (`Settings::PadSettings::enabled`, key `pad`), and the game window in
  front. `App` also keeps `pad()` for the Options tester.
- **Moving and looking.** `GameWorld::update_local()` in
  `Client/Source/Game/World/GameWorld.cpp` reads the sticks directly:
  - left stick moves (`lx`/`ly`, or the right stick when `swap_sticks` is on);
  - right stick looks (`rx`/`ry`, or the left stick when `swap_sticks` is on);
  - `tp::shape_stick(x, y, dead, smooth)` in `Shared/Game/ThirdPersonCamera.hpp` removes a
    radial dead zone (`pad_dead_move` / `pad_dead_look`, 0..0.4 of travel, on top of the pad's
    own dead zone) and rescales the rest to 0..1; when `smooth` ("Smooth stick", key
    `pad_curve = smooth|linear`) is on, the stick length is squared.
  - the look rate is `kPadTurnRate` (220 deg/s) times `pad.look` (0.20..3.00, default 1.00),
    times the scope / ADS slow factor (`look_slow`), times `dt`. Up/down is multiplied by
    `pad.look_vertical` (0.30..1.50, default 0.75) and may be inverted (`pad_invert`).
  - The mouse and touch look paths are separate code above/below the pad block.
- **Buttons.** Everything else is a button bound per action (`Settings::PadSettings::binds`,
  default map in `Client/Source/Game/Settings.cpp`: RT fire, LT scope/ADS, A jump, B crouch,
  X reload/use, Y next weapon, LB/RB throwables/last weapon, d-pad radio/camera, Back scores,
  L3 sprint, R3 shoulder swap, Start menu). `GameWorld::binding_down/pressed` checks the key,
  the touch button and then the pad button; `pad_eaten_` masks buttons while the radio list is
  open.
- **Firing.** RT is `Action::Shoot`, read through `binding_down(Action::Shoot)` in the movement
  input block, and `GameWorld::fire()` sends the same `Shoot` packet as the mouse. The server
  validates fire rate, ammo, origin, range and hits; the client predicts nothing for damage.
- **Aim assist before this pass.** There was none. The Options Controller page even said
  "No aim assist." The only aim shaping was the dead zone, optional stick squaring and the
  scope/ADS sensitivity slow.
- **Bots.** Bots are server-side (`Server/Source/Bots.cpp`) and use their own aim math
  (`Shared/Game/Combat.hpp`). They never read the controller or this client code.

## What this pass adds

All new aim math is header-only in `Shared/Game/AimAssist.hpp` (kept in the repo at
`game/Shared/Game/AimAssist.hpp`, like `Feedback.hpp`). The client and the headless test
(`game/fork/aimassist_selftest.cpp`) call the same functions.

### Look response curve (right stick only, pads only)

`PadSettings::curve` / `pad_aim_curve`: **Linear**, **Exponential** (default), **Dynamic**.
`aa::shape_curve()` runs after the dead zone and keeps the stick direction:

| Curve | Shape | Note |
|---|---|---|
| Linear | `y = t` | Old "Smooth stick" off |
| Exponential | `y = t^2` | Default; identical to the old "Smooth stick" on |
| Dynamic | `y = 0.25 t + 0.75 t^3` | Finer near the centre, fast toward the edge |

The old `Smooth stick` row is replaced by the new `Aim response` row. `pad_curve` is still
written (`linear` / `smooth`) and read when `pad_aim_curve` is missing, so old settings files
keep their feel. Look speed, up/down, dead zone, invert and swap-stick rows are unchanged and
still work. The spectator free-look in `Death.cpp` still uses `pad.smooth`, which is kept in
sync (true unless the curve is Linear).

### Aim assist (gamepad only, never mouse or touch)

Called only inside the pad look block of `GameWorld::update_local()`:

1. Build a fixed array of the **8 nearest** eligible enemies (no heap).
2. Line of sight: a collision ray from the eye to the body centre must be clear, and a live
   smoke cloud (sphere of 220 cm radius at the cloud centre, 120 cm up) must not cross the line.
3. `aa::evaluate()` picks the valid target closest to the crosshair and returns the slowdown and
   the magnetism for this frame.

Numbers (constants in `AimAssist.hpp`):

| Item | Value |
|---|---|
| Cone | 5 degrees half-angle from the aim ray to body centre (10 degree full cone) |
| Range | 1 cm to **35 m**; full strength inside 15 m, linear fade from 15 m to 35 m |
| Slowdown | Look rate (yaw and pitch) multiplied by `1 - slowdown`; `slowdown = strength * closeness * range * mode`, capped at **60 %**; `closeness = 1 - (angle / 5 deg)^2`; default strength 35 % gives **35 %** slowdown at the crosshair |
| Magnetism | Pull toward the body centre, only while the stick is held and past the idle threshold (shaped length > 0.02); rate = `18 deg/s * strength * closeness * range * mode * stick_magnitude`, capped at **18 deg/s** (default strength 35 % gives about 6.3 deg/s); the step never passes the target, and there is no pull at the crosshair |
| ADS | Assist scale `mode = 0.5` at full iron-sight ADS, `1.0` at the hip (strongest hip-firing close) |
| Sniper scope | `scoped` (sniper rifle through its scope): **light slowdown only** at 50 % of the normal slowdown, **no magnetism** |
| Strength 0 (Off) | Returns inactive: no slowdown, no pull |
| Idle stick | No pull (no auto-turn) |
| Excluded targets | Dead, downed (`kFlagDowned`), hidden, same team (`teams` mode), same Battle Royale squad, behind a wall, inside/behind smoke, out of cone, out of range |

### Options rows (Controls > Controller)

- **Aim response**: Linear / Exponential / Dynamic, default **Exponential**.
- **Aim assist**: slider **0..100 %**, step **5 %**, default **35 %** (0 = Off).

Both live inside the existing Controller page (`Choice`/range rows use the existing
OptionsModel ranges: `opt::kPadAimAssist{0,100,5}`, `opt::defaults::kPadAimAssist = 35`,
`opt::defaults::kPadAimCurve = 1`). `Settings::load()` clamps the percent to 0..100 and reads
`pad_aim_curve` (falling back to old `pad_curve`); `Settings::save()` writes
`pad_aim_assist` and `pad_aim_curve`. The page Default button (Controller section reset
`e.pad = d.pad`) resets both with the rest of the Controller page.

### Fairness and server rules

- Aim assist only changes `yaw_` and `pitch_` on the local client, i.e. where the player is
  looking. `GameWorld::fire()` still sends the same `Shoot` message; the server still checks
  fire rate, ammo, origin, range, line of sight and hit zones.
- No protocol change, no renderer change, no hitbox change, no extra hit registration.
- Bots (server-side) are unchanged and never use the assist.

### Performance

Once per frame for the pad look path: one scan of `players_` (no allocation), at most 8
candidate collision traces and smoke distance checks, then a few dozen floating-point
operations. Mouse and keyboard look does not run any of it.

### Checks

- `game/fork/aimassist_selftest.cpp`: pure functions with fake targets (mouse no assist, wall,
  smoke, teammate, dead/downed, cone/range, slowdown and magnetism caps, idle stick, sniper
  scope, strength Off, candidate cap, settings save/load/clamp/reset).
- Existing self-tests re-run: `options_selftest`, `combat_selftest`, `ui_layout_selftest`,
  `movement_selftest`.
- `g++ -std=c++23 -fsyntax-only` on `Settings.cpp`, `Options.cpp`, `GameWorld.cpp` and the
  header-only `AimAssist.hpp` (via the self-test compile).
- `Apply-Fork.py` on a fresh pinned upstream tree.
- Not checked here: no MSVC build, no Windows play, nobody has held a pad in the game; the
  Options page layout was checked by the existing layout self-test and box math, not viewed on
  screen.
