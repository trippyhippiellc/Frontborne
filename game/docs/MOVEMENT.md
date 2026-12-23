# Frontborne movement layer: slide, mantle, tactical sprint, jump feel (Round 17)

Patches **1580-1587** (`Shared/Game/Protocol.hpp`, `Shared/Game/Movement.hpp/.cpp`,
`Server/Source/Match.hpp/.cpp`, `Client/Source/Game/World/GameWorld.hpp/.cpp`, `Hud.cpp`) and
`fork/devcontent/WeaponMotion.hpp` (copied to `Shared/Game/WeaponMotion.hpp` by
`Get-Source.ps1`). New self-test: `game/fork/movement_selftest.cpp`.
Protocol stays **28** at this round; all new button and flag bits fit in the existing `u16` fields
of `Input`. The current protocol on `main` is 40 (see `README.md`).

## Controls (what the player presses)

| Input | Action |
|---|---|
| **Left Shift** (hold, while moving forward) | Run, as before. |
| **Left Shift** twice quickly (0.30 s), then hold | Tactical sprint while moving forward. |
| **Left Ctrl** (hold) | Crouch, as before. Smooth eye change over 0.15 s. |
| **Left Ctrl** (press while sprinting forward) | Slide. Release Ctrl during the slide to stand at its end; hold it to stay crouched. |
| **Space** | Jump, as before. |
| **W** into a ledge 46-105 cm high while running (Shift + W) or jumping forward | Mantle/vault over it. No extra key. |
| Right mouse (aim) or fire | Ends tactical sprint at once (normal movement continues). |

No key is added, removed or swapped. The controls above describe the default "Shift runs" setting
(`always_run` off, which is the current default and what the key migration in Round 8 writes).
If the old hidden `always_run` setting is turned on, Shift is the Walk key and no longer acts as
the sprint/tactical-sprint key; the game does not change that setting.

## Numbers

| Item | Value |
|---|---|
| Normal Shift run (M4A1, `run_speed 708 x 0.95`) | 672.6 cm/s (unchanged) |
| Tactical sprint speed | **1.25x** normal run: 840.8 cm/s with M4A1 (never while sliding) |
| Tactical sprint duration | **6.0 s**, then drops to normal run |
| Tactical sprint recharge | **2.5 s** before another double-tap can start it |
| Tactical sprint double-tap window | **0.30 s** between Shift press edges |
| Tactical sprint ends early | fire, aim, stop moving forward, walk, crouch, slide, mantle, ladder |
| Slide duration | **0.65 s** (at most), 1500 cm/s cap |
| Slide speed curve | starts at **1.32x** base run (about 888 cm/s with M4A1; ~892 from tac sprint), eases to **0.50x** base run (about 336 cm/s) |
| Slide distance (M4A1) | **404 cm** (about 4.0 m) on flat ground |
| Slide eye height | **82 cm** above the feet; view blend 0.10 s down/up |
| Slide hull / hitbox | **crouch hull 141 cm** and the crouch pose flag (`kFlagCrouched`); hitboxes are not shrunk or padded |
| Slide count | **one per sprint**; release Shift or start walking (run credit resets) before the next slide |
| Slide while firing | **allowed**, with **1.35x** the normal cone and **no aiming/scoping** while sliding; the crosshair shows the widened cone exactly |
| Slide ending | after 0.65 s, when blocked to a stop by a wall, or when leaving the ground |
| Mantle ledge height | above a step and **up to 105 cm** (waist height). 46-105 cm mantles on the ground; a 45 cm or lower step is walked up; 106 cm and above (walls) are refused |
| Mantle jump | airborne, any top 2-105 cm above the feet is climbed (a jump into a low ledge) |
| Mantle time | **0.28 s** (34 ticks at 120 Hz = 0.283 s): lift straight up along the face, cross above the top, settle 2 cm |
| Mantle reach | face must be within 62 cm of the feet centre; target feet centre is 6 cm past the edge plus the 18 cm hull half-width |
| Jump gravity / speed | **2200 / 722** (was 2000 / 688) |
| Jump apex | **118.5 cm** (was 118.3 cm, +0.14 cm); jump height is unchanged for map jumps |
| Jump airtime | **0.650 s** at 120 Hz (78 ticks; the client step matches the server tick; was 0.672 s; about 3 % shorter) |
| Camera landing dip | spring 110 stiffness / 20 damping, impulse `min(90, landing_speed x 0.08)`: **1.5 cm** on a normal jump landing, **2.3 cm** at the fastest fall |
| Crouch eye | 164 cm to 127 cm over `duck_time` **0.15 s** (already smooth; unchanged) |
| Hull heights (hitboxes) | standing **178 cm**, crouch **141 cm**, air tuck **118 cm** (unchanged) |

Tactical sprint only starts on the ground and while moving forward in run mode (not the Walk
button, not crouched, not sliding, not firing/aiming). It continues through a normal jump.
Slide starts only on the ground while holding Shift in run mode with forward input, at or above
80 % of the base run speed (and at least 480 cm/s), and not aiming.

## Server authority

The client still predicts its own position and sends it in `Input` (protocol 40, same packet).
The server checks new claims with the same shared code the client uses.

- `Input::buttons` gains `kButtonSprint` (raw Shift), and uses the existing `kButtonFire` /
  `kButtonAim` bits. `Input::flags` gains `kFlagSliding`, `kFlagTacSprint`, `kFlagMantling`
  (bits 12-14 of the existing `u16`). No layout change.
- Every living client `Input` goes through `check_special_move` (`Shared/Game/Movement.cpp`)
  before its position is clamped or stored:
  - **Slide**: a new slide needs the previous accepted state on the ground, not crouched, not
    sliding/mantling, Shift held, not walking, not aiming, at least 480 cm/s, and slide credit
    available. One slide per sprint is enforced: the credit returns only when Shift is released
    or walking starts. A slide continuation is refused after `0.65 s + 0.22 s` packet grace and
    above `1500 + 40 cm/s`.
  - **Mantle**: a new mantle needs the previous accepted state not crouched/sliding/mantling; on
    the ground the current packet must not be walking. `find_mantle` must find a real face
    within 62 cm, a walkable top within 105 cm, standing room on top, no overhang and a clear
    lift/cross path using the map's own `CollisionMesh`. The claimed position must be inside the
    path box (`from..to` plus 34 cm slack). Continuations are refused after
    `0.28 s + 0.25 s` grace or outside that box. A vertical wall, open air, a crouched claim,
    a walking claim, a path off the target or a fake high teleport does not pass.
  - A refused claim increments the player's `bad_actions` and the whole `Input` packet is
    ignored; the next honest packet continues. `review_outliers` already reports bad actions.
- Positions are then clamped by the existing speed/lag allowance. Slide is capped below the
  existing 1600 cm/s server speed cap; mantle vertical speed peaks around 1040 cm/s, also below
  the caps. The existing anti-cheat checks are otherwise unchanged.
- The client's camera/shot eye during a slide is 45 cm lower than the server's crouch-flagged
  eye. Shot-origin tolerance is 450 cm and throw tolerance 240 cm, so this stays inside the
  existing checks. Hitboxes still come from the posed soldier mesh, crouch-flagged.

## Visuals and camera

- **First person, tactical sprint**: the gun stays up instead of taking the lowered running clip,
  and `WeaponMotion` fades the normal sprint pose to a forward pose: gun moved about 4.2 cm
  forward, 1.4 cm toward the centre and 1.2 cm up, muzzle slightly raised. Procedural only.
- **Third person, tactical sprint**: the shared movement state runs the normal forward run
  animation at 1.25x speed with the weapon up. No new animation clip is invented.
- **Slide**: the soldier uses the existing crouch hull/pose (third person: fast crouch run clip),
  the camera eye drops to 82 cm, and the third-person camera takes the same lower eye input.
  Hitboxes match the crouched body exactly.
- **Mantle**: position follows the shared up-cross-settle path, on_ground is false while
  climbing, so the existing airborne clip plays and the third-person camera tracks the path.
- **Landing**: `GameWorld` adds a light damped spring offset to the camera eye (`land_dip_`);
  it is visual only. The existing weapon dip and 0.18 s landing slow remain.
- **HUD**: the health plate's spare row shows a gold `TACTICAL SPRINT` bar while tactical sprint
  runs, or a dim `TAC SPRINT RECHARGE` bar while it recharges. Otherwise it still says `VITALS`.
  No Options row was added and no layout file was changed.

## Bots, modes and performance

- Bots use the same `simulate_move`, so they can mantle low ledges automatically; they press no
  Shift double-tap or Ctrl slide, so bot movement keeps its current pace and routes. Bot code
  was not changed except that it shares the new movement rules through `Movement.cpp`.
- BR storm speed rules, S&D round logic, combat/weapon numbers and damage are untouched.
- `simulate_move` does no allocation; the new work is a few floats and, only on a mantle look,
  a handful of existing box/ray collision queries (`find_mantle`). The spring and view-model
  pose are constant work per frame. No frame-rate timing was measured on the target PC.

## Tests

The client runs its own movement on a fixed 120 Hz step, the same rate as the server tick
(patches 2604-2608). `game/fork/movement_selftest.cpp` builds with only `Movement.cpp` and
`CollisionMesh.cpp`:

```
g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/movement_selftest.cpp \
    Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp -o movement_selftest
./movement_selftest
```

It checks 76 items: hull heights and smooth crouch, tac sprint speed/timeout/recharge/drop on
fire and aim, slide start/speed/duration/distance/eye/hull/stand-up/one-per-sprint/wall stop,
mantle at 46/60/100/105 cm, refusal at 106/120/300 cm, step at 40 cm, no hull overlap during
mantle, jump-into-ledge, honest and fake slide/mantle authority claims, jump apex/airtime and
the camera dip spring.

Existing checks on the same tree: `smooth_selftest` 26/26, `combat_selftest` 47/47,
`weaponmotion_selftest` 45/45, `hitbox_selftest` 46/46.

## What was checked here and what was not

Checked here (Linux, g++ 13.3, no MSVC, no GPU, no game data):
- `movement_selftest` **76 checks, 0 failed**; `smooth_selftest` 26/26; `combat_selftest` 47/47;
  `weaponmotion_selftest` 45/45; `hitbox_selftest` 46/46.
- `g++ -std=c++23 -fsyntax-only` on every changed C++ file:
  `Shared/Game/Movement.cpp`, `Server/Source/Match.cpp`, `Client/Source/Game/World/GameWorld.cpp`,
  `Client/Source/Game/World/Hud.cpp`; headers compile through those files. `WeaponMotion.hpp`
  compiles through `weaponmotion_selftest`.
- `Apply-Fork.py` on a fresh clean checkout of `main` (file count in the round report).

Not checked here:
- No MSVC build or link of `Frontborne.exe` / `FrontborneServer.exe`; no Windows run.
- Nobody felt the movement in game. View-model forward pose, third-person mantle/slide visuals,
  HUD meter placement and camera dip at real frame rates were not seen in game.
- The real map collision geometry was not tested for mantles; the self-test uses synthetic
  boxes and a floor. Check that common map crates, low walls and railings are climbable and tall
  walls are not before relying on it.
- No live-server two-client test of slide/mantle claims under lag; the authority checks are
  tested directly through `check_special_move`.
