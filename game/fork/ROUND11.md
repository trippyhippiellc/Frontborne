# Round 11: true body-part hitboxes

(The `game/README.md` file on `main` still ends at Round 10; this file holds the Round 11 notes.
The README's layout line and round count were not changed in this round.)

**What was wrong before.** Every soldier was three axis-aligned boxes around the standing hull
(head, torso, legs) in `Shared/Game/Ballistics.cpp` (`ray_soldier`), used by the game's
`trace_players`, the server's bot trace and `blind_wall_shot`. The server's shot check
(`Server/Source/Match.cpp`) also rebuilt a zone from the hit point's height, accepted the
client's zone whenever the point was near the body, and used a wide knife test (front half of
the body within reach, plus a 240 cm third-person reach increase on the client). Round 9 made
the boxes wider (26 cm half-width, 30 cm head), so a ray that passed beside the head, over a
shoulder, between the legs or between arm and torso still counted as a hit.

**The new hit model: the drawn soldier's own mesh.** New shared pair
`Shared/Game/SoldierHit.hpp/.cpp` (copied from `fork/devcontent/` by `Get-Source.ps1`, added
to `cmake/Sources.cmake`), used by the game, the server and the self-test:

- `build_hit_mesh(model)` takes the character model the game draws that soldier with
  (`sf::load_force` with the parts worn, or `sf::load_undead`) and keeps every skinned
  triangle, its vertices with their four bone weights, and each bone's bind matrix. Every
  triangle is assigned to a `BodyPart` from the biped bone name its vertices are skinned to:
  Head, Neck, Chest, Stomach, Pelvis, UpperArm L/R, Forearm L/R, Hand L/R, Thigh L/R,
  Calf L/R, Foot L/R. Triangles are grouped per bone chunk (each with its own AABB).
- `ray_soldier_mesh(mesh, skin, position, yaw, from, dir, max_dist, t, zone, part)` skins the
  vertices of the chunks the ray's AABB enters with the same `skin` matrices the renderer
  draws with (`sf::skin_matrices` of the current pose) and the same world matrix
  (`yaw(yaw - 90) * translation(position)`, `kSoldierBodyFacing`), then tests the ray against
  those triangles exactly. Nearest hit wins; the zone is `hit_zone_of(part)`: Head/Neck ->
  Head, Chest -> Chest, Stomach/Pelvis -> Stomach, arms/hands -> Arms, legs/feet -> Legs.
  There is no padding: a ray 1 cm outside the visible body misses; a ray touching a surface
  triangle hits that triangle's part.
- `knife_soldier_mesh(...)`: any part of the soldier within `reach` of the attacker's eye and
  inside a 65 degree cone around his look direction (`kKnifeArcDeg`), nearest point wins.
  Nothing behind the attacker, nothing on the ground, no camera-based reach.
- The pose state machine moved out of `GameWorld::pose_body` into `pose_soldier` here, verbatim:
  legs by clip/pace/turn, arms by weapon grip/draw/fire/reload/swing, crouch/jump/death, bow
  for big heads. `SoldierPose` lives in `PlayerView` on the game and in `Match::Player` on the
  server; `soldier_pose_clips()` and `undead_pose_clip()` list the clips both load.
- `representative_soldier_model()` / `representative_hit_mesh()`: a plain 178 cm biped
  (21 bones, 17 boxes, 204 triangles) for the self-test and for a server without character
  data (used only when no posed body exists).

**Client.** `trace_players` uses `ray_soldier_mesh` with each player's own look mesh (cached
per look, built in the loader; `hit_mesh_for`) and his current pose skin: the body hit is
the body drawn, in first and third person. Melee in `fire()` uses `trace_knife_players` from
the local player's eye (`position + eye_height_by_flags`) along his aim, with `melee_range`
and no third-person bonus (the 240 cm bonus stays for bullets only). `Match.hpp`/`Bots.cpp`:
the server advances every living soldier's `pose_soldier` each tick (20 Hz) and keeps the last
0.45 s of posed bodies (skin matrices, position, yaw). A reported hit is checked with its own
ray (`hit_ray_recent`, nearest hit point to the report within 40 cm, the pose the shooter saw)
or the knife arc (`knife_recent`); the zone always comes from the part hit. A ray that passes
outside the body at every recent pose is refused (`blocked`). Bots' `trace_soldiers` and
`blind_wall_shot` use `hit_ray`. Damage multipliers are unchanged (`hit_damage`: head >
chest > limbs) and the HUD part comes from the server's `Damage.zone`.

**Tests** (`game/fork/hitbox_selftest.cpp`, built with `SoldierHit.cpp`, a weapon stub,
`Model.cpp`, `Lma.cpp`, `Data.cpp`, core string/log/file/time and SFSDK `asset_library.cpp`,
`archive.cpp`, `mrg.cpp`, `sff.cpp`). Result: **46 checks, 0 failed**.
- Standing (at yaw 30): rays on the surface of each part hit the right part and zone (head,
  neck, chest, stomach, pelvis, left upper arm, left forearm, right hand, left thigh, right
  calf, left foot, head from behind, chest from the side), all at 281-300 cm from the eye.
- 1 cm outside: beside head, above head, over shoulder, between legs, between arm and torso,
  beside arm, beside foot, under foot, behind back: all miss (9/9).
- Crouched (`l_ds` synthetic clip, hips 25 cm down, knees bent): body top 153.0 cm; a ray at
  standing head height misses; crouched head hit (Head, 300.0 cm); 1 cm above the crouched
  head misses; crouched chest hit (Chest, 299.0 cm).
- Mid-stride (`l_urf_01`, legs split 35 deg): foot front reach 47.2 cm vs 15.0 cm standing;
  ray on the leading foot triangle centroid hits FootL/Legs at 150.0 cm; a ray stopping 1 cm
  short of it misses; low between the legs misses; head still Head.
- Knife: eye 70 cm in front hits Chest with the blade 59.0 cm from the eye; 130 cm hits at
  119.0 cm; 132 cm (1 cm past reach) misses; 200 cm misses; victim behind the attacker misses;
  attacker facing away (victim behind) misses; stabbing from behind hits Chest at 50.0 cm;
  swing down away from the body misses; at the feet hits Legs; high over the head misses;
  swung at the sky misses.
- Cost: 20,000 rays against the 204-triangle body average about 1.2 us per shot (1.15-1.60 us
  across runs) on the Linux VM at -O2. The real character mesh has more triangles (a few
  hundred to a few thousand); the chunk AABB cull keeps the per-shot test to the few chunks on
  the ray, so the cost stays a small fraction of a millisecond (and the same for the server's
  hit checks). The server additionally runs one `pose_soldier` per living soldier per 20 Hz
  tick, which is a fraction of the existing per-tick bot and vision work.

**Not checked on Linux:** the MSVC 14.44 build and link (checked with `g++ -std=c++23
-fsyntax-only` on all changed files), the real shipped soldier mesh (no data pack in the
workspace; the self-test's real-data section runs with `./hitbox_selftest <data dir>`), and
in-game behaviour (no Windows, GPU or data). The dev registry's saved prop behaviours
(pickup, weapon_spawn) were not started this round; props are still visual placements.

**Checks for Windows:** build with VS 2022, then in a match with a bot or a second player:
shoot the head, shoulders, arms (holding a gun), legs and feet and confirm the hit and its
zone; deliberately near-miss 1 cm beside the head, over a shoulder, between the legs, between
arm and torso and beside the foot and confirm no hit and no blood; repeat in first and third
person; stab in front (hit) and turn away from a target in reach (no hit); check a bot's shots
and a knife swing against an enemy behind a thin wall.

**Deliverables:** 95 patches 0084-0093 (Ballistics.cpp/.hpp, cmake/Sources.cmake, GameWorld.hpp/
.cpp, Objectives.cpp, Radar.cpp, Match.hpp/.cpp, Bots.cpp; 0088 is split into 0088a/0088b/0088c
for GameWorld.cpp so each file fits the upload size), new
`fork/devcontent/SoldierHit.hpp/.cpp`, rewritten `fork/hitbox_selftest.cpp`, `Get-Source.ps1`
(one line: copies the two new files), this file.
