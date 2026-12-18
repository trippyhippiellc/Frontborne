# Frontborne maps

Round 12 adds bigger maps: **Iron Valley** (Battle Royale, 1200 x 1200 m), **Foundry** (Team
Deathmatch / Single Battle, 220 x 200 m) and **Old Canal** (Team Battle Search & Destroy,
190 x 180 m). They are made from small JSON sources by `game/tools/mapgen.py` and packed in one
extra archive, `area_900.sff`, that sits beside the shipped `area_001.sff` .. `area_047.sff`.
No engine rewrite: the files are the shipped Soldier Front formats and the game's own loader
reads them.

| Map | id | Size (playable) | ObjectiveType | Offered for |
|---|---|---|---|---|
| Iron Valley | `iron_valley` | 1200 x 1200 m (1.44 km2) | `BattleRoyale` | Battle Royale (first), Team Deathmatch, Single Battle, Training |
| Foundry | `foundry` | 220 x 200 m (0.44 km2) | `Deathmatch` | Team Deathmatch, Single Battle, Training |
| Old Canal | `old_canal` | 190 x 180 m (0.34 km2) | `Destroy` + 2 Bomb sites | Team Battle (Search & Destroy), Team Deathmatch, Single Battle, Training |

For comparison the shipped arenas are about 100 to 130 m across (0.10 to 0.17 km2).

## Files

```
game/maps/iron_valley.json      source manifest: id, size, sky, sun and the list of parts
game/maps/iron_valley/*.json    source parts: terrain/walls, buildings, cover, props, loot+spawns
game/maps/foundry.json          source
game/maps/old_canal.json        source
game/maps/out/area_900.sff      generated archive installed into <data>/area/  (7.2 MB binary)
game/maps/out/maps.json         generated registry: id, title, size, counts, bounds, modes (engine cm)
game/maps/out/iron_valley_br_spawns.json   generated Battle Royale spawn / loot file (engine cm)
game/tools/mapgen.py            the generator entry point (Python 3 standard library only, no add-ons)
game/tools/mapgen_lib/*.py      generator code: catalog.py (shipped texture/prop catalogues), builder_*.py
                                (geometry), formats.py (file writers), pipeline.py (build/verify), cli.py
game/tools/mapload_test.cpp     loads the maps through the game's own loader (Shared/SF/Level.cpp) and checks them
game/br_maps.cfg                Battle Royale config: [map:iron_valley] added (match time, circle, spawn/loot points)
```

Inside `area_900.sff` (15 files, all new keys, nothing shipped is replaced):

```
ground/sf_m_<id>/sf_m_<id>.map      level geometry: sectors, 40-byte vertices, index groups per material
ground/sf_m_<id>/sf_m_<id>.msf      texture table: shipped texture paths + footstep sound ids + repeats
ground/sf_m_<id>/sf_m_<id>_c.cft    collision mesh (u16 indices, shared vertices)
ground/sf_m_<id>/sf_m_<id>.xml      world script: objective, spawns, bomb sites, sector label
world/sf_m_<id>.wld                 placed props (trees, containers, lamps...), sky faces, sun light
```

## How the maps work in this client

* **Scale.** Map files are in Soldier Front units; 1 unit = 0.5 cm, so 1 m = 200 units. The engine
  works in centimetres (file value x 0.5). Sources and docs use metres: x east, z north, y up.
* **Geometry** (`<id>.map`): version 6, u32 type 1, sector list; each sector has a 256-byte name,
  16 bytes, u32 records (0), u32 lightmaps (0). A global portal count (0) follows, then per
  sector: vertex count, vertices (40 bytes: pos3, normal3, uv0 2, uv1 2), group count, groups
  (material index u32, index count u32, u16 indices, face count u32, face normals float3).
  Indices are 16-bit, so a sector holds at most 65535 vertices; the generator splits big maps
  on a grid of sectors (Iron Valley: 3 x 3 = nine `SECTOR_01..09`, each with its own vertex
  pool and per-material batches). Small maps are one sector.
* **Materials** (`<id>.msf`): text, `[Version] :  6`, `[Mapping Source Count] :  N`, then one line
  per material: `Texture\<folder>\<file>  <sound id>`. The texture is looked up by key in the
  area archives; nothing is embedded. Sound ids: 0 soil, 1 metal, 2 grass, 3 water, 5 wood,
  8 concrete, 12 sand (footsteps and bullet impacts).
* **Lighting**: no lightmaps (sector lightmap count 0, every batch has `lightmap = -1`), so the
  level is lit like props by the map's sun: one directional light in the `.wld` environment block
  (`light_.sun_direction/sun_colour/ambient`), plus the fog set in `GameWorld.cpp` (below).
* **Collision** (`<id>_c.cft`): version 6, one mesh: vertices float3, u16 indices, face normals.
  The generator writes the terrain grid, road tops and floor/pier slabs as walkable surfaces plus
  walls, boxes, roofs and water basin floors. The loader also adds every prop's `_c.val` hull.
* **Props** (`world/<id>.wld`, version 15): object name table, one sector with 128-byte object
  records (position, scale, euler, row-major world matrix with row 3 = translation, bounds, name
  index), then the sky (six face names, `morning2\right.bmp` ...) and the environment block (one
  directional light). The loader finds `object/**/<name>.val` + `_c.val` + `.osf` by name.
* **Gameplay** (`<id>.xml`): `ObjectiveType`, `WorldFileName`, `SpawnPersonal` / `SpawnTeam_Red` /
  `SpawnTeam_Blue` (each `SpawnData` = X, Y, Z, Angle in file units; `Angle = engine yaw - 90`),
  `MissionObjectInfo/MissionObjectData Type="Bomb" FileName="Bomb_01.osf"` for the two Old Canal
  bomb sites, `SectorInfo` title. `map_rules()` turns `BattleRoyale` into `MapRules::battle_royale`,
  `Deathmatch` into `deathmatch`, and `Destroy` + Bomb objects into `Mission::Blast` (Search &
  Destroy), exactly like the shipped maps.
* **Discovery**: any `.sff` in `<data>\area` is read, highest archive number first. A new archive
  with new keys needs no list edited: the map list (`App::maps_for`, lobby, server) is built from
  the archive contents. The folder name must end in `_900` (the loader parses trailing digits).
* **What limited map size before**: the real limits were only the 16-bit index per sector (65535
  vertices, worked around by sectors), the camera far plane (60 m... 600 m, `Camera::zfar = 60000`
  cm), the fog and the small shipped layouts (their authors' choice). Coordinates, collision,
  navigation grid and network positions hold 1.2 km without any other change. The only code cap
  raised is the camera range and fog for maps wider than 600 m (`0220`).

## Code changes (patches 0220-0223)

* `0220-Client_Source_Game_World_GameWorld.cpp.patch`: after the level is loaded, a map whose
  bounds span more than 600 m gets `camera_.znear = 10 cm`, `camera_.zfar = diag * 1.15 + 200 m`
  (Iron Valley: 2150 m) and haze `light_.fog_density = 1.1 / diag`, `light_.fog_colour =
  {0.62, 0.70, 0.80}`. The renderer's fog is `1 - exp(-(d * density)^2)`: 30 % at half the
  diagonal, 70 % at the far corner. Small maps are reset to the stock 5 cm .. 600 m view and no
  fog, so the shipped maps are untouched.
* `0221-Shared_Game_Modes.hpp.patch`, `0222-Shared_Game_Modes.cpp.patch`: `MapRules::battle_royale`
  is set when the world script says `BattleRoyale`.
* `0223-Client_Source_Game_App.cpp.patch`: `App::maps_for(Mode::BattleRoyale)` puts Battle Royale
  maps first, so Quick Play Battle Royale and the lobby list pick Iron Valley; the small maps
  stay in the list after it.

## Using the generator

```
py -3 game\tools\mapgen.py --all                          generate every game/maps/*.json -> game/maps/out
py -3 game\tools\mapgen.py --all --install game\bin\data install area_900.sff into <data>\area, maps.json and
                                                          iron_valley_br_spawns.json into <data>\frontborne
py -3 game\tools\mapgen.py --map game\maps\my_map.json --out some\dir
py -3 game\tools\mapgen.py --all --verify-data game\bin\data   check textures/props/sky against the data pack
```

On this Linux box the generator is `python3 game/tools/mapgen.py --all`. Each run re-reads the
files it wrote with an independent reader (counts, index ranges, finite floats, archive round
trip) before writing the archive. Re-running it on the PC rebuilds `area_900.sff` identically
(seeded scatter, no clock or random state). The `out\` files are build outputs, not in git: the
JSON sources, the generator and `game/br_maps.cfg` are the committed sources.

**Windows steps for the owner**

1. Run `game\tools\mapgen.py --all --install game\bin\data` (needs `game\bin\data\area` to exist,
   i.e. the normal build / data junction created by the launcher). If `game\bin\data` is not
   there yet, install into `..\play-soldier-front\data` or re-run after the first build.
   The shipped data folder is only added to: `area\area_900.sff` and `frontborne\*.json`.
2. Start the game. Battle Royale Quick Play now picks Iron Valley; Make Room lists Foundry (Team
   Deathmatch / Single Battle), Old Canal (Team Battle) and Iron Valley under the modes above.
3. To remove: delete `data\area\area_900.sff` (and `data\frontborne\`).

## JSON source format (short)

Top level: `id`, `title`, `objective` (BattleRoyale | Destroy | Deathmatch), `modes` (for maps.json),
`size` [width, depth] in metres, `grid` terrain cell metres, `background` material, `sky` folder,
`sun` {dir, colour, ambient}. A source can also list `parts`: JSON files beside it whose list
values are appended to the same top-level keys (Iron Valley: `iron_valley/terrain.json`,
`buildings.json`, `cover.json`, `props.json`, `loot.json`), so each piece stays short.

* `areas`: `{name, x, z, w, d, y, blend, ground}` named flat pads (title from `name` shown in the
  engine's title and written to `br_spawns.json`).
* `hills`: `{x, z, r, h}` gaussian hill added to the base height.
* `water`: `{x, z, w, d, level, depth, blend}` basin: terrain dips to `level - depth`, a water
  plane sits at `level`.
* `patches`: `{x, z, w, d, tex}` ground texture patches on the terrain cells.
* `roads`: `{name, width, tex, points: [[x, z] or [x, z, y], ...]}` strip lifted 16 cm, terrain
  flattened to it over 12 m, top is collision. `piers`: `{x, z, w, d, y, yaw, tex, thick}` slabs
  over water with posts.
* `buildings`: `{x, z, w, d, h, yaw, wall, roof, floor, thick, dy, open, doors: [{side, at, width,
  height}]}` hollow walls with door openings, floor slab lifted 18 cm, roof slab with underside.
* `walls`: `{points: [[x, z], ...], h, thick, tex, top}` run of boxes. `cover`: `{x, z, w, d, h,
  yaw, tex, dy}` boxes (containers, crates, barriers, stacked with `dy`). `props`: `{name, x, z,
  yaw, scale, dy}` shipped `.val` props (trees, rocks, street lights, containers, trucks, drums,
  benches, fuel tanks, weapon boxes). `prop_scatter`: `{name, x, z, w, d, count, seed, scale,
  min_gap, margin, avoid_roads}` deterministic scatter that skips buildings, roads, water, walls
  and other props.
* `loot`: `{name, x, z, radius, tier}` loot spots (BR file only; the Battle Royale server still
  places its crates on navigation nodes itself).
* `spawns`: `red` / `blue`: lists of `[x, z, yaw]` (or `{x, z, yaw}`); `personal`: `{points:
  [...], scatter: {count, min_dist, margin, seed}}`. `objectives`: `[{type, file, x, z}]` for
  bomb sites. `zones`: evacuation circles (unused by these maps).

The texture and prop catalogues (shipped paths, sound ids, metres per repeat, prop base lift)
are the `MATERIALS` and `PROPS` tables in `game/tools/mapgen_lib/catalog.py`.

## Battle Royale spawn / loot file

The Battle Royale rules (patches 0180-0195) read `br_maps.cfg`, one `[map:<id>]` section per
map, with optional `spawn_points` and `loot_points` (`"x,y,z;x,y,z"`, engine centimetres). This
round adds the `[map:iron_valley]` section to `game/br_maps.cfg`:

```
[map:iron_valley]
match_seconds = 1800        # 30 minute match (the zone plan scales to fill it)
drop_seconds = 25
participants = 60
zone_radius_m = 640         # start circle: the whole valley around the radar hill
final_radius_m = 35
loot_density = 1.0
loot_min = 60
loot_max = 160
spawn_points = <120 points> # the spread personal spawns, 46 m apart
loot_points = <87 points>   # the named loot spots, tier 3 = landmarks
```

Read back with the BR rules' own parser (`br_read_config_file` + `br_zone_plan`): match 1800 s,
drop 25 s, 8 phases summing to exactly 1800 s, circle 640 m -> 35 m, 120 spawn points, 87 loot
points; Foundry and Crossroad keep the `[default]` values (1500 s, no hand-placed points).

The same points are also in `game/maps/out/iron_valley_br_spawns.json` (installed as
`<data>\frontborne\iron_valley_br_spawns.json` beside `maps.json`), with names, tiers, areas and
yaw for tools or a future loot system:

```json
{
 "format": "frontborne.br_spawns.v1",
 "map": "iron_valley", "title": "Iron Valley",
 "units": "engine centimetres; x east, y up (floor), z north; yaw degrees (0 faces +Z, grows right)",
 "map_size_m": [1200, 1200],
 "match_seconds_suggested": 1800,
 "spawns": [{"id": 0, "x": -41230.0, "y": 231.0, "z": -39810.0, "yaw": 135.0}, "... 120 points, 46 m apart"],
 "loot_spots": [{"name": "Town Hall", "x": -30000.0, "y": 200.0, "z": -33600.0, "radius": 1800.0, "tier": 3}, "... 87 spots"],
 "areas": [{"name": "Town", "x": -30000.0, "z": -30000.0, "width": 25000.0, "depth": 25000.0, "radius": 17678.0}, "... 5 areas"]
}
```

`tier` 1..3 says how rich a spot is (3 = landmark). The map also carries the same 120 spawns in
the format the client already reads (`SpawnPersonal` in the map's `.xml`), so ordinary
`Team::Any` spawn rules work with or without `br_maps.cfg`. The generator prints the points; if
a map source changes, paste the new lists into `br_maps.cfg` (or let a small script do it).

## Iron Valley layout (1200 x 1200 m, playable to the edges, sea in the SE corner)

* **Town** (-300, -300): town hall, church with 19 m tower, apartments, shops, market square,
  benches and planters; roads enter from the ring road.
* **Military Base** (300, -330): walled compound with gates, hangar, HQ, three barracks, armory,
  watchtowers, trucks, armored cars, fuel tanks.
* **Farms** (-330, 300): barn, two farmhouses, silos, hay shed, fenced fields, dirt patches.
* **Radar Hill** (0, 40): 38 m hill with a switchback road from the ring, radar station, 19 m
  tower, bunker, shed, rocks.
* **Docks** (355, 330): three warehouses, wooden piers into the sea, stacked containers, trucks.
* 14 outlying shacks, a ring road with 8 spurs/lanes (Town Spur, Base Spur, Farms Spur, Hill
  Switchback, Docks Spur, West/East Lane, North Track), roadside barriers every ~85 m, 435 props
  (about 145 trees, bushes, rocks, lamps, containers, vehicles), 87 loot spots, 120 spread
  personal spawns, 24 red + 24 blue team spawns in Town / Base.

## Cost (measured from the generated archive and the loader's report)

| Map | Render tris (level) | Render batches (level + prop) | Props | Collision tris | Archive size |
|---|---|---|---|---|---|
| Iron Valley | 33 992 | 89 (+15 prop) | 435 | 33 518 + hulls | 7.2 MB total archive |
| Foundry | 5 052 | 25 (+12 prop) | 109 | 4 956 + hulls | (all three in one archive) |
| Old Canal | 4 656 | 25 (+10 prop) | 88 | 4 460 + hulls | |
| shipped Crossroad (reference) | 19 705 | 227 | 283 | 11 770 | |

The renderer draws every batch each frame without culling and the shipped Crossroad already
draws 227 batches and 283 props. Iron Valley draws fewer batches (about 104) than Crossroad,
34k level triangles, and about 60k triangles with its props (trees are 261 triangles each);
textures are the shipped ones. The big-map changes are one near/far pair and two fog values per
map load, nothing per frame. At 2150 m far plane with a 10 cm near plane the 24-bit depth buffer
still resolves about 13 cm at 600 m.

## Checks run here

* `python3 game/tools/mapgen.py --all --verify-data /tmp/sfapk/assets/data` : all textures, props,
  sky faces exist in the shipped data pack; self-check passes (format rules, counts, index
  ranges, archive round trip). The archive is byte-identical before and after the generator was
  split into `mapgen_lib/` and the Iron Valley source into parts (same SHA-256).
* `game/tools/mapload_test.cpp` built with g++ 13.3 against the game's loader (`Shared/SF/*.cpp`
  + `vendor/SFSDK`): all three maps load with 0 missing textures, 0 props without mesh, expected
  sectors/batches/collision, sky and sun set, spawns on the collision surface, Old Canal's 2 Bomb
  objectives; a shipped map (Crossroad) still loads from the same data folder.
* Rules test with the patched `Shared/Game/Modes.cpp`: Iron Valley `battle_royale=1`, offered for
  Battle Royale / TDM / Single Battle / Training; Foundry `deathmatch=1`; Old Canal `Mission::Blast`
  with 2 sites, offered for Team Battle like Crossroad.
* `game/br_maps.cfg` read with the Battle Royale rules' own parser (patched `Shared/Game/Rules.hpp`
  from patches 0182/0185): `[map:iron_valley]` gives match 1800 s, 60 participants, circle 640 m
  to 35 m, 8 phases totalling 1800 s, 120 spawn points, 87 loot points; Foundry and Crossroad
  stay at the defaults.
* `game/fork/Apply-Fork.py` applied all patches (including the Battle Royale 0180-0195 and
  0220-0223) to a clean upstream tree: "Fork applied (126 files written)."
* `g++ -std=c++23 -fsyntax-only` on Shared/Game/Modes.cpp, Client/Source/Game/App.cpp and
  Client/Source/Game/World/GameWorld.cpp: no errors.
* Not tested here (needs Windows + Visual Studio): the MSVC build, running the client, seeing the
  maps on screen, frame rate and the 150 fps baseline, first-person weapon near-plane clipping at
  10 cm on the big map, the server browser / BR lobby picking Iron Valley, real matches and
  navigation on the new collision.
