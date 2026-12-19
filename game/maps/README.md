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

All seven are in one archive, `area_900.sff` (35 files, 18.0 MB): each map has
`ground/sf_m_<id>/sf_m_<id>.{map,msf,xml}`, `_c.cft` and `world/sf_m_<id>.wld`.

Every map is a full lane layout with flank routes, built cover (chest height 1.15-1.3 m and full
height 1.85-2.6 m), enterable or roofless structures, raised platforms with ramps, and landmarks
for callouts. Teams are mirror-fair (TDM / S&D, reflection across x = 0) or rotation-fair
(Highland Ridge, 180 degrees), and no spawn looks straight at an enemy spawn.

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
                                builder_extras.py (raised platforms with ramps), builder_objects.py
                                (props/scatter), formats.py (file writers), pipeline.py, cli.py
game/maps/iron_valley.json      manifest + iron_valley/*.json parts
game/maps/frost_harbor.json     second Battle Royale map, frost_harbor/*.json parts
game/maps/foundry.json, brickyard.json, highland_ridge.json, old_canal.json, power_station.json
game/maps/out/                  generated archive, maps.json and BR spawn files (build output, not committed)
game/maps/iron_valley/compounds.json, frost_harbor/compounds.json   between-POI compounds, pier links, cover
game/tools/mapload_test.cpp     headless loader check (runs the game's own Shared/SF loader)
game/tools/map_preview.py       top-down preview PNG per map + overview sheet (standard library only)
game/tools/maplayout_check.py   source-level checks: spawn safety, connectivity, spawn sightlines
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
* `platforms` `{x, z, w, d, h, yaw, tex, side, ramp_tex, ramps: [{side, at, width, len}], rails,
  rail_h, rail}` raised decks on posts with sloped ramps; the deck and ramps are render and
  collision geometry, optional low rails close every edge that has no ramp.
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
* **Six between-POI compounds** (`frost_harbor/compounds.json`, snow ground `sand` / frozen
  `pavement`): Snowbound Cabins (-80, -330), Ice Fishing Camp (-470, 30), Frozen Depot
  (60, 330), East Checkpoint (440, 40), Snow Farm (72, -338) and Pines Rest Stop (150, -300).
  Each has two or three buildings (one roofless shell), a landmark (watchtower / container
  stack / water tower / silos / gate), fences, chest cover, props and two loot spots, so
  rotations between POIs have cover. Snow drifts (`sand`) and frozen flats (`pavement`) were
  added around them, and the Container Port piers now reach the shore over two new wooden decks.
* 14 outlying shacks, ring road with spurs, roadside barrier pairs every ~80 m, 497 props
  (snow pines, harbor trees, rocks, lamps, containers, trucks, tanks), 109 loot spots, 120
  spread personal spawns, 24 red + 24 blue team spawns (Town / south of the Refinery gate).
* 39,126 render tris in 104 batches, 38,506 collision tris, 61 buildings, 199 explicit covers,
  45 landmarks, 24 walls, archive 6.4 MB.

## Iron Valley (first Battle Royale map, 1200 x 1200 m)

Five POIs as before (Town, Military Base, Farms, Radar Hill, Docks) with their original
buildings, landmarks and loot. New in `iron_valley/compounds.json`:

* **Six between-POI compounds**: Truck Stop (-90, -300), Quarry Camp (-470, 40), Rail Siding
  (110, 300), Highway Checkpoint (430, 70), South Farmstead (60, -340) and Pump Station
  (150, -130). Each has two or three buildings (one roofless shell), a landmark (water tower,
  watchtower, silos, gate, container stack, pipe rack), walls or fences, chest cover, props
  and two loot spots.
* **Docks pier links**: three new wooden decks (x = 452-455, z = 300 / 345 / 392) join the bay
  piers to the Docks shore, so the pier loot is reachable.
* Extra roadside cover on the lanes and spurs, and one Town cover moved off the red spawn ring.
* 36,382 render tris in 104 batches, 35,812 collision tris, 61 buildings, 169 covers, 45
  landmarks, 20 walls, 467 props, 99 loot spots, archive 5.9 MB.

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

## Foundry (three-lane steelworks TDM, 220 x 200 m)

* **Mid**: the walk-through Foundry Hall (72 x 36 m, five doors, six 13 m pillars and interior
  cover) with the Hall Forecourt south of it and the walk-through Pump House at the south end.
* **North lane**: between the Hall and the perimeter road: north shed, blast furnace tower
  (26 m), brick chimney (36 m), container stack, platform deck (ramp south); **south lane**: pump
  store, storehouse, admin, container stack and a platform deck (ramp east).
* **East / West cross**: Smelter Shed, pipe-rack bridge landmark, loading-dock platform (ramp
  west), water tower, flare stack, and the spawn-gate warehouses behind 3.4 m screen walls.
* Red spawns at x = -101.5 m, blue at +101.5 m (16 each); 8 personal spawns. 7,422 render tris
  in 27 batches, 7,142 collision tris, 90 covers (46 chest, 20 full), 6 platforms, 10
  landmarks, 120 props, sky `afternoon2`.

## Brickyard (tight close-quarters TDM, 150 x 140 m)

* Three lanes east-west: **Mid Lane** (z = 0, with the walk-through brick kiln tower at the
  centre), **North Lane** (z = +44) and **South Lane** (z = -44), joined by two cross streets
  (x = +-23.5 m), two inner alleys and a 4 m centre gap between the inner blocks.
* Rows of brick buildings with through doors and interior floors line the lanes; the north end
  is a roofless drying shed. Spawn ends are brick warehouses; 3.2 m screen walls at x = +-58 m
  keep spawns out of the lanes' sightlines.
* Loaded north bay deck (ramp south) and corner scaffold decks (ramp west, rails), container
  stack and water-tower landmarks, containers, crates, barriers and 73 covers in all.
* Red spawns a line at x = -67 m, blue at +67 m (12 each); 8 personal spawns. 4,522 render tris
  in 22 batches, 4,302 collision tris, 17 buildings, 3 platforms, 7 landmarks, 77 props, sky
  `afternoon2`, dirt/pavement.

## Highland Ridge (mid-range TDM with verticality, 240 x 220 m)

* 16 m central hill with a flat 15.2 m **Summit** pad: walk-through summit lodge (four doors),
  15 m radio tower, bunker, store, watchtowers and concrete/wood covers on the crest.
* Ring road around the hill with four climbing spurs; **West Yard** (red side) and **East
  Depot** (blue side) each have two buildings, a loading-dock platform (ramp, rails), a
  watchtower, container stacks and a water tower behind; **North Post** and **South Post** hold
  a walk-through shed, a second shed, a raised deck (ramp) and a watchtower, ringed by fences.
* Red spawns at x = -102 m, blue at +102 m (12 each, backed by boundary walls); 8 personal
  spawns. 6,742 render tris in 28 batches, 6,494 collision tris, 80 covers, 4 platforms, 12
  landmarks, 176 props, sky `afternoon`.

## Old Canal (Search & Destroy, 190 x 180 m, 2 bomb sites)

The canal runs north-south down the centre line (x = 0), so the two banks are mirror images.

* **Three bridges**: North Quay bridge (z = +56), Mid Street bridge (z = +8) and South Quay
  bridge (z = -58), each with low parapets and cover on the deck; two wooden footbridges at
  z = +-82 give the flank crossings. Lock walls run along both canal edges with gaps at the
  bridge heads; canal-side land is blocked by water, so the crossings are the lanes.
* **Site A** inside the West Warehouse at (-62, 70); **Site B** inside the East Warehouse at
  (62, 70) (both on the north quay, with interior cover). Tannery, market shed, mid shop, south
  warehouse, south shop, lock tower (14 m), far-south storehouse and cafe, pump house, roofless
  north-east shell.
* **Landmarks**: water tower, container stacks, watchtower, silo, loading-dock platforms with
  ramps (south storehouse and bank yard).
* Red spawns at x = -88 m, blue at +88 m (12 each) behind brick screen walls; 10 personal
  spawns. 7,610 render tris in 26 batches, 7,262 collision tris, 129 covers, 4 platforms, 10
  landmarks, 102 props, sky `afternoon`, objectives `Bomb_01.osf` at (-62, 70) and
  `Bomb_02.osf` at (62, 70).

## Power Station (Search & Destroy, 200 x 190 m, 2 bomb sites)

* **Site A** inside the walk-through Turbine Hall at (0, 52), 40 x 24 m with north/south/east/
  west doors, turbine blocks and interior cover. **Site B** in the walled Substation yard at
  (0, -52): 3.2 m concrete walls with a north opening and a south gate landmark, transformer
  covers, containers and two raised decks inside.
* **Mid**: walk-through control room at (0, 0) with four doors; north and south pipe-rack
  bridges at z = +-26; a raised centre deck with ramps east and west.
* North/South lanes, west/east loops (two gate landmarks on each loop), a cross street at
  x = +-44 m and side buildings (admin, generator room, pump house, storehouse, switch house,
  guard house), water towers, flare stacks, watchtowers, container stacks and loading-dock
  platforms (ramp south).
* Red spawns the west corridor at x = -90.5 m, blue the east corridor at x = +90.5 m (16 each)
  behind 3.4 m screen walls; 10 personal spawns.
* 7,106 render tris in 24 batches, 6,884 collision tris, 100 covers, 5 platforms, 20 landmarks,
  154 props, sky `afternoon2`, objectives `Bomb_01.osf` at (0, 52) and `Bomb_02.osf` at
  (0, -52).

## Cost (measured from the generator and the loader's report)

| Map | Render tris (before -> after) | Batches | Props (before -> after) | Collision tris | Archive |
|---|---|---|---|---|---|
| Iron Valley | 33 992 -> 36 382 | 104 | 435 -> 467 | 35 812 | 5.9 MB |
| Frost Harbor | 36 584 -> 39 126 | 104 | 458 -> 497 | 38 506 | 6.4 MB |
| Foundry | 5 052 -> 7 422 | 27 | 109 -> 120 | 7 142 | 1.0 MB |
| Brickyard | 3 042 -> 4 522 | 22 | 89 -> 77 | 4 302 | 0.7 MB |
| Highland Ridge | 5 314 -> 6 742 | 28 | 180 -> 176 | 6 494 | 1.0 MB |
| Old Canal | 4 656 -> 7 610 | 26 | 88 -> 102 | 7 262 | 1.0 MB |
| Power Station | 5 152 -> 7 106 | 24 | 134 -> 154 | 6 884 | 1.0 MB |
| all seven | | | | | 18.0 MB |

Shipped Crossroad for reference: 19 705 render tris, 227 batches, 283 props, 11 770 collision
tris.

## Previews and layout checks

* `python3 game/tools/map_preview.py [--out DIR] [--only id]` builds each map with the generator
  and writes a top-down preview PNG per map plus `overview.png` (palette PNGs, 4-10 KB each,
  overview about 27 KB). Default folder `game/maps/out/previews` (build output, not committed).
* `python3 game/tools/maplayout_check.py [--only id]` builds each map and checks: no team or
  personal spawn inside a building, cover, wall, platform ramp or landmark foot; all spawns,
  bomb sites, loot and building doors are reachable on one connected walkable grid (water
  blocked except under piers/decks); and on the five TDM / S&D maps no red spawn sees a blue
  spawn along a straight eye-height line. It prints cover counts (chest 1.0-1.5 m, full >= 2 m).

## Checks run here

* `python3 game/tools/mapgen.py --all`: all seven maps build and pass the self-check (format
  rules, counts, index ranges, archive round trip); `--install /tmp/inst --no-textures` writes
  `area/area_900.sff` (35 files, 18 043 104 bytes) and `frontborne/{maps.json,
  iron_valley_br_spawns.json,frost_harbor_br_spawns.json}`. Two builds give the same SHA-256.
* `python3 game/tools/maplayout_check.py`: all seven maps OK (spawn safety, connectivity,
  spawn sightlines).
* `game/tools/mapload_test.cpp` built with g++ 13.3 (`-std=c++23 -O1`) against the game's loader
  (`Shared/SF/{Data,Level,Image,Lma,Model,SoundTables,Tables}.cpp`, `Shared/Engine/Core/{Log,
  Strings}.cpp`,   `Shared/Engine/Asset/ImageDecode.cpp`, `Shared/Engine/Physics/CollisionMesh.cpp`,
  `vendor/SFSDK/src/data/*.cpp`). All seven load: Iron Valley 9 sectors/36 382 tris, Frost
  Harbor 9/39 126, Foundry 1/7 422, Brickyard 1/4 522, Highland Ridge 1/6 742, Old Canal
  1/7 610 (2 Bomb objectives), Power Station 1/7 106 (2 Bomb objectives); spawns stand on
  collision geometry (168/168 Iron Valley, 168/168 Frost Harbor, 32/32 Brickyard, 32/32
  Highland Ridge, 34/34 Old Canal, 42/42 Power Station, 40/40 Foundry). The test data folder
  had no shipped data pack (textures, sky, prop .osf/.val), so the texture/sky existence checks
  and prop-mesh checks were reported as missing and `mapgen --verify-data` could not run; they
  need the full data folder. `mapload_test` was built here from upstream 9c3c278 with
  `-I vendor/stb` (the README command must add that include path for `ImageDecode.cpp`).
* `game/br_maps.cfg` read with the Battle Royale rules' own parser (`Shared/Game/Rules.hpp`
  from patches 0182/0185): `[map:iron_valley]` and `[map:frost_harbor]` each give match 1800 s,
  drop 25 s, 60 participants, zone 640 m, final 35 m, 120 spawns, 5 POIs, 8 phases (1775 s
  after drop), loot 87 / 97; Foundry stays at the defaults. `[map:frost_harbor]` POIs parse at
  the expected engine-cm positions.
* `game/fork/Apply-Fork.py` applied all patches (275 + 5 death flow + 2 new = 282 files
  written) to a clean upstream 9c3c278 tree: zero failed.
* `g++ -std=c++23 -fsyntax-only` on the patched `Server/Source/Maps.cpp` and
  `Client/Source/Game/Screens/Pages.cpp`: no errors.
* Not tested here (needs Windows + Visual Studio): the MSVC build, running the client, seeing the
  maps on screen, the 150 fps baseline, first-person near-plane clipping on the big maps, the BR
  lobby / Quick Play rotation in a real match, bot navigation on the new collision and ramps,
  prop/player collision on the real player controller. The preview PNGs show the layouts but are
  drawn by `map_preview.py`, not by the game renderer.
