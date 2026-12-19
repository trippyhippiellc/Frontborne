# Modern map textures and skies (`texgen.py`)

Code-made, seamless 512x512 map textures and skies. Pure Python 3 (standard library only),
no downloads, no copyrighted art. The output is a separate archive, `area_901.sff`, installed
beside the maps' `area_900.sff`. No C++ patch was needed, so nothing changes in the renderer
and no patch number is used.

## 1. How the game loads map textures, skies and prop surfaces

Read from upstream `9c3c278`: `Shared/SF/Data.cpp`, `Shared/SF/Level.cpp`, `Shared/SF/Image.cpp`,
`Client/Source/Game/Render/WorldRenderer.cpp`, and the maps' writer `game/tools/mapgen_lib/`.

* **Archive (`.sff`).** `area\*.sff` in the data folder. Layout: `uint32 count`, then `count`
  136-byte records (128-byte cp949 name with NUL, `uint32 offset`, `uint32 size`), then the
  payload. Keys are the names lower-cased with `\` to `/`.
* **Which archive wins.** `Data::library` lists the folder's archives highest number first
  (`archives_in`, numeric: `area_047` before `area_001`) and the first archive holding a key
  wins. `area_900.sff` (the generated maps) is the highest today, so `area_901.sff` wins over it
  and over every shipped `area_001..047.sff`.
* **Map surfaces.** `sf_m_<id>.msf` lists one line per material: a shipped path such as
  `Texture\SF_M_Wall\brick01.jpg` plus the footstep sound id. `Level.cpp` resolves that exact
  key, then the same key with another extension. One rule to know: when the archive that wins
  a key is not an archive that holds the map's `.msf` (the "home" archive, here `area_900.sff`),
  the loader first looks for the same texture inside the home archive under another extension.
  `area_900.sff` holds only map files, so that look-up finds nothing and the `area_901.sff`
  entry stays the winner. A texture with the same key in `area_901.sff` therefore replaces the
  shipped one for every generated map.
* **Skies.** `world/sf_m_<id>.wld` names six faces as `<sky>\{right,left,top,bottom,back,front}.bmp`
  (the maps use `morning`, `morning2`, `afternoon`, `afternoon2`). The loader looks up
  `sky/<sky>/<face>.bmp` first. Six 512x512 textures per sky, drawn on a unit cube with clamped
  sampling; the four sides are turned half a turn by the renderer.
* **Decoding and formats** (`Shared/SF/Image.cpp`, `Game/Render/Upload.hpp`). The decoder picks
  the format from the bytes, never the extension: DDS (BC1/BC2/BC3 kept as blocks with the
  file's own mip chain and uploaded to the card untouched), uncompressed DDS, TGA, JPEG, PNG and
  BMP (decoded to RGBA8, mips built on the CPU by a box filter). Several shipped `.jpg` files
  are really PNGs.
* **Sizes the renderer handles.** There is no engine-side cap on area texture size; any D3D11
  size is accepted. Shipped area textures are 2D DXT1 with mips. 512x512 is a power of two, has
  a clean 10-level mip chain (512..1) and is what this pack uses for surfaces and sky faces.
  Each DXT1 512x512 texture with the full chain is 174,904 bytes (128-byte header + 174,776
  bytes of blocks), 4x smaller than RGBA8 with mips and with zero CPU decode / mip cost at load.
* **Prop surfaces.** Props are placed by `world/sf_m_<id>.wld` and come from the shipped
  `object/.../<name>.osf` + `.val` meshes, which name their own textures (e.g. the container
  prop `container_02`). Their keys are inside the shipped archives and were not available
  here, so prop surfaces are left to the shipped art. Overriding one later is one extra
  `(key, material)` line in `texgen.py`. `water.tga` (the liquid surface) is also left shipped.

## 2. What the pack contains

`texgen.py` builds the pack from code:

| Group | Archive keys | Materials |
|---|---|---|
| Ground (11) | `Texture\SF_M_Ground\*.jpg`, `Texture\SF_M_Road\asphalt01.jpg`, `road01.jpg` | grass, grass2, dirt, dirt2, sand, soil, floor_desert, concrete, concrete2, pavement (slab joints), road, road2 |
| Walls (10) | `Texture\SF_M_Wall\*.jpg` | wall_concrete, wall_concrete2, wall_brick, wall_brick2, wall_metal, wall_metal2, wall_wood, wall_tower, wall_tower2 (plaster), wall_harbor |
| Roofs, floors, covers (13) | `Texture\SF_M_Roof\*.jpg`, `SF_M_Floor\*.jpg`, `SF_M_Object\SF_O_Container\*.jpg`, `SF_M_ETC\wood04.jpg` | roof_flat, roof_flat2, roof_metal, roof_wood, roof_tower, floor_concrete, floor_wood, floor_metal (diamond tread), pier_wood, cover_container (green), cover_container2 (blue), cover_metal, cover_wood |
| Spare surfaces (4) | `Texture\Frontborne\<name>.dds` | snow, ice, sandbag, camo_fabric |
| Skies (24) | `sky\<name>\<face>.bmp` | morning, morning2, afternoon, afternoon2 x 6 faces |

`soil` and `floor_desert` name the same shipped file (`desertfloor01.jpg`), so that key is
written once. Total: 62 entries, 10,852,484 bytes.

How the surfaces are made (all from tileable gradient noise and wrapping pixel patterns, so
every tile repeats without a seam):

* **concrete**: mottled fbm, fine grain, warm/cool drift, damp stains, vertical streaks, air
  pores, thin branching cracks (zero-crossing noise lines); variants add slab joints, soot, more
  wear (pavement, floor_concrete, wall_tower, roof_flat).
* **red brick**: 16 courses x 8 bricks, running bond, per-brick tone (5 reds), mortar with
  shadow, chipped edges, soot and rain streaks. `wall_brick2` is darker and dirtier; `roof_tower`
  is darker with grey mortar.
* **plaster**: trowelled fbm, water stains, sparse flaked patches showing the underlayer with a
  lit rim, hairline cracks.
* **corrugated metal**: 32 px ribs with diffuse + specular shading, paint fading to grey, rust
  blooms in the valleys, rust drips, panel seam every 256 px with bolts; horizontal-rib and
  desert-tinted variants (roof_metal).
* **rusted steel**: 128 px plates with seams and rivets, surviving paint, blobby rust patches
  with colour ramp, rust weeping down from seams.
* **asphalt**: dark aggregate with per-pixel stones, repair patches with a tar edge, thin
  winding cracks, oil stains.
* **dirt / sand / soil**: clods, grain, damp patches, wrapped pebbles (one candidate per 32 px
  cell), wind ripples on sand.
* **grass**: layered patches, tufts, blade streaks, bright/dark blade flecks, dry patches;
  `grass2` is cooler and darker.
* **snow / ice**: snow drifts with blue shadows, wind ripples and sparkle; ice with depth
  gradient, fracture lines, frost and trapped bubbles.
* **wood planks**: 8 planks (6 for crates) with grain, dark growth lines, knots, gaps with lit
  lip, nails, damp stains; weathered grey variants for the pier and roofs, vertical boards for
  walls.
* **container paint**: deep corrugated sheet with trapezoid ridges, chalky fading, short
  horizontal scratches that expose primer, rust blooms and drips; green and blue paints.
* **sandbag / camo fabric**: stacked superellipse jute bags with shading, creases, stitch line
  and a 4-pixel burlap weave; four-colour woodland blotches (olive, dark green, tan, brown)
  with a cloth weave and fold shading.
* **skies**: an equirectangular dome per sky: vertical gradient (horizon to zenith), warm sun
  glow with a soft disc, and cumulus banks built from clusters of rounded puffs (shaded from the
  upper left, flat dark bases, frayed edges), cut by direction into the six cube faces. The
  four styles: `morning` (warm peach horizon, blue zenith), `morning2` (cold overcast),
  `afternoon` (deep blue, white cumulus), `afternoon2` (golden hour).

## 3. Packaging choice

**A separate archive, `area_901.sff`, written by `texgen.py` (not merged into `area_900.sff`).**

Why: the client already picks the highest-numbered archive first, so `area_901.sff` wins over
`area_900.sff` and every shipped archive with no C++ change, no patch number, no risk to the
150 fps baseline (the renderer does the same one texture bind per batch; the textures are DXT1
so they even skip the CPU decode/mip work the shipped PNGs need) and no change to the maps'
archive. The owner's shipped data is never written. Removing the pack is deleting one file.
`mapgen.py --all --install <data>` now runs `texgen.py` after installing the maps, so the new
look is the default result of the normal install; `--no-textures` skips it.

## 4. Previews

The generator writes four preview PNGs with `--preview DIR` (they are not stored in the
repository as binaries; one command makes them again, byte-identical because the generator is
deterministic):

* `texgen_contact_sheet.png` - all 39 surfaces and the four skies (one face each) side by side,
  labelled.
* `texgen_mockup_wall_corner.png` - brick wall, plaster wall, asphalt floor, container and
  sandbags, ray traced with the generated textures.
* `texgen_mockup_floor.png` - asphalt road, dirt shoulder, grass, brick wall, blue container,
  corrugated shed and sandbags under the `morning` sky.
* `texgen_mockup_sky.png` - 360-degree strip cut from the six generated `afternoon2` cube
  faces (shows the face seams and continuity).

The PNGs are quantised to 60-112 colours to stay small (about 250 KB for all four); the real
textures are full colour DXT1. Make them with:

```
py -3 tools\texgen.py --out build\tex --preview build\tex\preview
```

## 5. Checks run here (Linux, Python 3.12, g++ 13; no MSVC, no shipped data pack)

* Clean run `python3 texgen.py --out /tmp/txfinal --preview /tmp/txfinal/prev`: all 39 surfaces
  and 24 sky faces generated (about 130 s), 62 DXT1 files packed to `area_901.sff` (10,852,484
  bytes), previews written (contact sheet 67,348 B; wall corner 68,257 B; floor 73,783 B; sky
  26,895 B), exit 0. Whole run about 4.5 minutes on a 2-core machine.
* The generated archive was opened with the game's own upstream `sf1::data::AssetLibrary` and
  `sf1::data::dds::read_info` (`vendor/SFSDK`): 62 of 62 entries resolve to `area_901.sff`, all
  are BC1 512x512 with a complete 10-level mip chain (each level the right byte size), none uses
  BC1 transparent mode, none is flat or black. With a second, lower-priority archive holding
  the shipped keys (`texture/sf_m_wall/brick01.jpg`, `sky/morning/right.bmp`), `resolve()` still
  returns the `area_901.sff` entry.
* `python3 game/tools/mapgen.py --all --install /tmp/fakedata --no-textures`: all seven maps
  build and self-check, `area_900.sff` (15,557,940 bytes) is written, an existing fake
  `area_001.sff` is untouched.
* `python3 game/tools/mapgen.py --all --install /tmp/fakedata` (with the texture hook, no
  `--no-textures`): exit 0. Wrote `area_900.sff` (15,557,940 bytes) and then `texgen: wrote
  /tmp/fakedata/area/area_901.sff (10852484 bytes, 62 entries)`; the fake shipped
  `area_001.sff` stayed byte-identical.
* Not tested here: the MSVC build, a run of the game (textures seen on screen, brightness under
  the maps' sun/fog, sky face orientation in the engine's cube, first-person view), the 150 fps
  baseline on the GTX 1650 Super, and `mapgen.py --verify-data` against the real shipped pack
  (the pack is not on this machine).

## 6. Result on the owner's PC

```
py -3 tools\mapgen.py --all --install bin\data
```

(builds the maps, `area_900.sff`, and the texture pack `area_901.sff`; about 4.5 minutes more
for the textures). To skip the textures: add `--no-textures`. To remove the new look later:
delete `bin\data\area\area_901.sff` (one file, one step). Textures only:
`py -3 tools\texgen.py --install bin\data`.
