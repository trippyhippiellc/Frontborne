# Frontborne map generator

Maps are JSON sources built into shipped Soldier Front formats by `game/tools/mapgen.py` and
packed into `area_900.sff`, beside the shipped `area_001.sff` .. `area_047.sff`. The game's
own loader reads them, so no engine rewrite is needed. `mapgen.py --all` builds every map and
self-checks the bytes; `--install <data folder>` copies the archive and the `frontborne/`
files into a data folder.

## Maps

| Map | id | Size (playable) | ObjectiveType | Offered for |
|---|---|---|---|---|
| Iron Valley | `iron_valley` | 1200 x 1200 m | `BattleRoyale` | Battle Royale (first), TDM, Single Battle, Training |
| Frost Harbor | `frost_harbor` | 1200 x 1200 m | `BattleRoyale` | Battle Royale (first), TDM, Single Battle, Training |
| Foundry | `foundry` | 220 x 200 m | `Deathmatch` | TDM, Single Battle, Training |
| Brickyard | `brickyard` | 150 x 140 m | `Deathmatch` | TDM, Single Battle, Training |
| Highland Ridge | `highland_ridge` | 240 x 220 m | `Deathmatch` | TDM, Single Battle, Training |
| Old Canal | `old_canal` | 190 x 180 m | `Destroy` + 2 Bomb sites | Team Battle (S&D), TDM, Single Battle, Training |
| Power Station | `power_station` | 200 x 190 m | `Destroy` + 2 Bomb sites | Team Battle (S&D), TDM, Single Battle, Training |

All seven are in one archive, `area_900.sff` (35 files, 15.6 MB): each map has
`ground/sf_m_<id>/sf_m_<id>.{map,msf,xml}`, `_c.cft` and `world/sf_m_<id>.wld`.

## Install

```
py -3 tools\mapgen.py --all --install bin\data
```

Writes `<data>/area/area_900.sff`, `<data>/frontborne/maps.json`,
`<data>/frontborne/iron_valley_br_spawns.json` and `<data>/frontborne/frost_harbor_br_spawns.json`.
Patch `0220` makes the game load `area_900.sff`. `game/br_maps.cfg` (root and `game/`) holds the
Battle Royale numbers; `game/Get-Source.ps1` copies it beside the executables.

## Sources

```
game/tools/mapgen.py            CLI: --all, --only id, --install <data>, --verify-data <data>
game/tools/mapgen_lib/          catalog.py (materials, props), builder_terrain.py, builder_structures.py,
                                builder_objects.py (props/scatter), formats.py (file writers), pipeline.py, cli.py
game/maps/iron_valley.json      manifest + iron_valley/*.json parts
game/maps/frost_harbor.json     second Battle Royale map, frost_harbor/*.json parts
game/maps/foundry.json, brickyard.json, highland_ridge.json, old_canal.json, power_station.json
game/maps/out/                  generated archive, maps.json and BR spawn files (build output, not committed)
game/tools/mapload_test.cpp     headless loader check (runs the game's own Shared/SF loader)
game/fork/patches/0220..0223    Round 12 registration (archive load, map rules, App::maps_for)
game/fork/patches/0860..0861    Battle Royale map rotation (server pick_map + Quick Play All Random)
```

## Source JSON format

Manifest: `id`, `title`, `objective` (`BattleRoyale`, `Deathmatch`, `Destroy`), `modes`,
`size` [W, D] in metres, `grid` metres, `background`, `sky`, `sun` {dir, colour, ambient},
optional `parts` (extra JSON files in the same folder whose list values are appended).

* `hills` `{x, z, r, h}` gaussian hills; `water` `{x, z, w, d, level, depth, blend, tex}`;
  `areas` `{name, x, z, w, d, y, blend, ground}` named POIs / flat pads (also BR callouts).
* `roads` `{name, width, tex, points: [[x, z] or [x, z, y], ...]}` flattens the terrain and adds
  collision; `piers` `{x, z, w, d, yaw, y, tex, thick}`; `walls` `{points, h, thick, tex, top}`.
* `buildings` `{x, z, w, d, h, yaw, wall, roof, floor, thick, dy, doors: [{side, at, width, height}],
  open}` hollow buildings with door openings and a collision floor.
* `cover` `{x, z, w, d, h, yaw, tex, dy}` boxes (containers, crates, barriers, stacked with `dy`).
* `landmarks` composite structures built from boxes (no new art): `silo`, `water_tower`,
  `watchtower`, `crane`, `flare_stack`, `pipe_rack`, `gate`, `container_stack`. Each takes
  `x, z, yaw` plus its own sizes (`w`/`h`/`legs`/`jib`/`len`/`cols`/`rows`/`levels`) and
  optional `wall`/`trim` textures. Landmarks are kept clear of scatter and spawns.
* `props` `{name, x, z, yaw, scale}` placed props and `prop_scatter` `{name, x, z, w, d, count,
  seed, scale: [a, b], margin, min_gap}` random scatter that avoids buildings, covers, walls,
  landmarks, spawns and each other.
* `loot` `{name, x, z, radius, tier}` BR loot spots (`tier` 3 = landmark); `spawns` `{red,
  blue, personal: {points, scatter}}`; `objectives` `{type: "Bomb", file, x, z, y}`.

`frost_harbor/terrain.json` holds 32 landmarks: 6 silos, 3 water towers, 5 watchtowers, 3 gantry
cranes, 3 flare stacks, 3 pipe racks, 2 gates and 7 container stacks (one wooden at Fish Works).

## Frost Harbor (second Battle Royale map, snow and ice, 1200 x 1200 m)

Different silhouette from Iron Valley: a 44 m Lookout Ridge hill in the middle, a frozen bay in
the NE corner with wooden piers and three gantry cranes reaching over it, a walled refinery with
silos, pipe racks and flare stacks in the SE, a wooden cannery village in the NW and a brick
harbor town in the SW. Background `concrete` patches and `sand`/`dirt2` snow-dirt drifts, sky
`morning2`, cold sun and ambient.

* **Harbor Town** (-300, -300): town hall, 19 m church tower, shops, apartments, houses, cafe,
  market square, water tower, benches, planters; red spawn ring.
* **Fish Works** (-320, 310): 42 m cannery hall, ice house, foreman house, net shed, storehouse,
  three silos, 22 m flare stack, water tower, wooden fence with a gate, frozen pier.
* **Container Port** (330, 300): two warehouses, port office, 12 m tower, three gantry cranes
  (21/19/18 m, jibs 28/24/24 m), six container stacks, water tower, three piers, watchtower.
* **Ice Refinery** (310, -320): walled compound (metal walls, south gate with a gate landmark):
  refinery hall, control room, three barracks, armory, pump house, shed, three silos, 26 m and
  20 m flare stacks, three pipe racks, two watchtowers, fluid tanks.
* **Lookout Ridge** (0, 20): 44 m hill with a switchback road, station, 19 m tower, bunker, shed,
  two wooden watchtowers, concrete cover on the crest.
* 14 outlying shacks, ring road with spurs, roadside barrier pairs every ~80 m, 458 props
  (snow pines, harbor trees, rocks, lamps, containers, trucks, tanks), 97 loot spots, 120
  spread personal spawns, 24 red + 24 blue team spawns (Town / south of the Refinery gate).
* 36,584 render tris in 95 batches, 36,068 collision tris, 46 buildings, 166 explicit covers,
  32 landmarks, archive 6.0 MB.

### `[map:frost_harbor]` in `game/br_maps.cfg`

Match 1800 s, drop 25 s, 60 participants, circle 640 m -> 35 m, 8 phases, final 35 m, 120 spawn
points, 97 loot points (min/max 60/160), 5 POIs: Harbor Town (-30000, 200, -30000) r 17600;
Fish Works (-32000, 120, 31000) r 17600; Container Port (33000, 80, 30000) r 17600; Ice Refinery
(31000, 100, -32000) r 17600; Lookout Ridge (0, 4400, 2000) r 10000 (engine cm).

### Battle Royale map choice

`App::maps_for` (patch `0223`) lists the open maps first. With two open maps, Battle Royale
Quick Play asks for All Random (patch `0861`, `Pages.cpp`) and `MapCache::pick_map` (patch
`0860`, `Maps.cpp`) limits the Battle Royale pool to maps with `MapRules::battle_royale` when
there are any. Matches rotate between Iron Valley and Frost Harbor and never draw a small map.
With one open map, or a map picked explicitly in the lobby, nothing changes.

## Brickyard (tight close-quarters TDM, 150 x 140 m)

* Three lanes east-west (Mid Lane, North Lane, South Lane at z = 0, +40, -40) and two narrow
  cross cuts at x = +-20.5 m. Ten brick buildings (three per lane row, two each at the north
  and south ends, all with doors on the lane sides) plus outer walls form the lanes.
* Containers, crates, barriers, drums and two stacked container landmarks sit in the lanes.
* Red spawns a line at x = -72 m, blue at +72 m (12 each); 8 personal spawns. 3,042 render tris
  in 18 batches, 2,934 collision tris, 38 covers, 89 props, sky `afternoon2`, dirt/pavement.

## Highland Ridge (mid-range TDM with verticality, 240 x 220 m)

* 16 m central hill with a flat 15.2 m Summit pad: summit lodge (four doors), 15 m radio tower,
  bunker, metal store, watchtower and concrete/wood covers on the crest.
* Ring road around the hill with four climbing spurs; **West Yard** (red side) and **East
  Depot** (blue side) each have two buildings, a watchtower, container stacks and a water tower
  behind; **North Post** and **South Post** hold a shed and a watchtower.
* Red spawns at x = -102 m, blue at +102 m (12 each); 8 personal spawns. 5,314 render tris in
  26 batches, 5,146 collision tris, 46 covers, 180 props, 9 landmarks, sky `afternoon`.

## Power Station (Search & Destroy, 200 x 190 m, 2 bomb sites)

* **Site A** inside the Turbine Hall at (-6, 48), 40 x 24 m with north/south/east/west doors and
  two interior covers (cover_metal). **Site B** in the walled Substation yard at (8, -48), walls
  with north and east gates, transformer covers and containers.
* **Mid**: control room with four doors, water towers and pipe racks east and west; side
  buildings west (admin, generator room) and east (pump house, storehouse).
* North/South lanes, west/east loops and mid stubs give both teams the same two rotations to
  each site. Red spawns the west corridor, blue the east corridor (12 each); 10 personal spawns.
* 5,152 render tris in 25 batches, 5,040 collision tris, 51 covers, 134 props, 12 landmarks,
  objectives `Bomb_01.osf` at (-6, 48) and `Bomb_02.osf` at (8, -48).

## Cost (measured from the generator and the loader's report)

| Map | Render tris | Batches | Props | Collision tris | Archive |
|---|---|---|---|---|---|
| Iron Valley | 33 992 | 89 | 435 | 33 518 | 5.6 MB |
| Frost Harbor | 36 584 | 95 | 458 | 36 068 | 6.0 MB |
| Foundry | 5 052 | 25 | 109 | 4 956 | 0.85 MB |
| Brickyard | 3 042 | 18 | 89 | 2 934 | 0.52 MB |
| Highland Ridge | 5 314 | 26 | 180 | 5 146 | 0.90 MB |
| Old Canal | 4 656 | 25 | 88 | 4 460 | 0.78 MB |
| Power Station | 5 152 | 25 | 134 | 5 040 | 0.87 MB |
| all seven | | | | | 15.6 MB |

Shipped Crossroad for reference: 19 705 render tris, 227 batches, 283 props, 11 770 collision
tris.

## Checks run here

* `python3 game/tools/mapgen.py --all`: all seven maps build and pass the self-check (format
  rules, counts, index ranges, archive round trip); `--install /tmp/inst` writes
  `area/area_900.sff` (35 files, 15 557 940 bytes) and `frontborne/{maps.json,
  iron_valley_br_spawns.json,frost_harbor_br_spawns.json}`.
* `game/tools/mapload_test.cpp` built with g++ 13.3 (`-std=c++23 -O1`) against the game's loader
  (`Shared/SF/{Data,Level,Image,Lma,Model,SoundTables,Tables}.cpp`, `Shared/Engine/Core/{Log,
  Strings}.cpp`, `Shared/Engine/Asset/ImageDecode.cpp`, `Shared/Engine/Physics/CollisionMesh.cpp`,
  `vendor/SFSDK/src/data/*.cpp`). All seven load: Iron Valley 9 sectors/33 992 tris, Frost
  Harbor 9/36 584, Foundry 1/5 052, Brickyard 1/3 042, Highland Ridge 1/5 314, Old Canal
  1/4 656 (2 Bomb objectives), Power Station 1/5 152 (2 Bomb objectives); spawns stand on
  collision geometry (168/168 Iron Valley, 168/168 Frost Harbor, 32/32 Brickyard, 32/32
  Highland Ridge, 34/34 Power Station, 40/40 Foundry, 34/34 Old Canal). The test data folder
  had no shipped data pack (textures, sky, prop .osf/.val), so the texture/sky existence checks
  and prop-mesh checks were reported as missing and `mapgen --verify-data` could not run; they
  need the full data folder.
* `game/br_maps.cfg` read with the Battle Royale rules' own parser (`Shared/Game/Rules.hpp`
  from patches 0182/0185): `[map:iron_valley]` and `[map:frost_harbor]` each give match 1800 s,
  drop 25 s, 60 participants, zone 640 m, final 35 m, 120 spawns, 5 POIs, 8 phases (1775 s
  after drop), loot 87 / 97; Foundry stays at the defaults. `[map:frost_harbor]` POIs parse at
  the expected engine-cm positions.
* `game/fork/Apply-Fork.py` applied all patches (275 + 5 death flow + 2 new = 282 files
  written) to a clean upstream 9c3c278 tree: zero failed.
* `g++ -std=c++23 -fsyntax-only` on the patched `Server/Source/Maps.cpp` and
  `Client/Source/Game/Screens/Pages.cpp`: no errors.
* Source-level layout check of the four new maps: no cover or prop inside a building or across a
  doorway, no wall across a doorway, no red/blue spawn inside or next to a cover, building, prop,
  wall or landmark (Power Station has two deliberate covers inside the Turbine Hall, away from
  its doors).
* Not tested here (needs Windows + Visual Studio): the MSVC build, running the client, seeing the
  maps on screen, the 150 fps baseline, first-person near-plane clipping on the big maps, the BR
  lobby / Quick Play rotation in a real match, bot navigation on the new collision.
