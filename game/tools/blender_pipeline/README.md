# Blender asset pipeline (PHASE 2)

Tools to author, import, validate, export, render, rig, animate and pack Frontborne weapon assets
with Blender. The format knowledge comes from the real engine source (upstream OpenSF commit
`9c3c278`) and the Frontborne patches, not from guesses. Everything here is self-contained: one
Blender add-on is **not** needed, and the plain-Python tools use only the standard library.

Tested with **Blender 4.5.9 LTS** (Linux, headless, Cycles CPU) and the game's own `Lma.cpp`
loader compiled as `lma_check` (`game/devconsole/tests/lma_check.cpp`).

---

## 1. What the game engine supports

Source of truth: `Shared/SF/Lma.cpp`, `Shared/SF/Model.cpp`, `Shared/SF/Model.hpp`,
`Client/Source/Shaders/world.hlsl`, `Client/Source/Game/Render/ModelStage.cpp`,
`Client/Source/Game/Render/WorldRenderer.cpp` (upstream OpenSF `9c3c278`), plus Frontborne
patches in `game/fork/patches/`.

### Vertex format

| | |
|---|---|
| File (LMA MESH) | `u32 original` + `f32 pos[3]` + `f32 normal[3]` + `f32 uv[2]` per UV set = 36 bytes with one UV set |
| Engine (`sf::ModelVertex`) | 40 bytes: `f32 pos[3]`, `f32 normal[3]`, `f32 uv[2]`, `u8 bones[4]`, `u8 weights[4]` |
| Shader inputs | `POSITION`, `NORMAL`, `TEXCOORD0`, `BLENDINDICES` (uint4), `BLENDWEIGHT` (float4) |
| Not supported | vertex colour, tangents, binormals, second UV channel (the loader skips UV sets > 0) |
| Normals | vertex normals only, normalised at load (zero becomes `(0,1,0)`); no normal maps |
| Skinning | 1..8 file influences accepted; the game keeps the **4 heaviest**, byte weights sum to 255 |
| Rig limits | loader rejects more than 255 nodes; shader constant array holds 128 bone matrices |

### Materials and shading

* LMA stores a material **name** and a list of texture **layers**. The loader reads the name,
  keeps a fixed texture-layer list, and the game uses **layer 0 only**. An empty layer means no
  texture. Material names are cosmetic; the texture is resolved from the layer stem.
* Shading is a classic single diffuse map: `diffuse texture x (half-Lambert wrap sun + ambient)`
  plus first-person rim and muzzle flash terms. Fidelity's extra light (glint) uses fixed
  per-part constants (shine 0.14, roughness 0.55 for models), **not** maps.
* Alpha comes from the texture, not from material flags: texels with alpha < 0.5 are clipped
  for cut-out textures and in the shadow pass; textures with many partial-alpha texels are drawn
  blended.
* **No PBR**: no normal, metalness, roughness, AO, emissive or specular maps. Do not paint PBR
  maps and expect them in game.
* Frontborne's cosmetic weapon camo/operator look is computed in `world.hlsl` from game state
  (`Style`/`StyleA`/`StyleB`), not stored in the LMA. A custom skin is still the atlas texture.

### Textures

* Format is detected **from the bytes**, not the extension: DDS BC1/BC2/BC3 (kept compressed
  with their own mip chain), uncompressed DDS (BGRA/BGRX/BGR), TGA, JPEG, PNG, BMP. Decoded
  formats get a CPU box-filter mip chain.
* No engine resolution cap. Shipped weapon atlases are 512-1024 px; character art 256-512 px.
* Lookup order for layer stem `S` in folder `F`:
  1. `F/S.dds`, `.tga`, `.jpg`, `.png`, `.bmp` (first hit wins),
  2. for weapons only: `bhw/sf_a_texture/S.<ext>`,
  3. `S.<ext>`.
* UVs: `u` right, `v` down (Direct3D, `v = 0` is the top row). Blender `v = 1 - file v`.

### Frame, scale and pivots (weapons)

* **Weapon scale is 0.233 cm per unit** (2.33 mm/unit), from `derive_view_scale` in
  `Model.cpp`; a 405-unit AK-74 is about 94 cm. Characters and props use 0.5 cm per unit.
* **File frame (LMA, weapons)**: `+X` muzzle, `+Y` up, `+Z` **shooter's left** (`-Z` shooter's
  right). Ground truth: the shipped M4A1 in `weapon_001.sff` has its `cartridge` (ejection)
  socket at **-Z**, and the engine draws the shipped guns correctly.
* **Engine map**: `to_engine(x,y,z) = (-z, y, x) * cm_per_unit`. Engine space is `+X` right,
  `+Y` up, `+Z` forward (`Model.hpp`, `WorldRenderer.cpp`: sky face `right (+X)`), so file `+X`
  (muzzle) lands on engine `+Z` (forward) and file `-Z` lands on engine `+X` (right). The map
  is a proper rotation, so file winding equals engine winding.
* **Blender frame (this pipeline)**: metres, `+X` muzzle/forward, `+Z` up, `+Y` weapon **left**
  (`-Y` weapon right). Blender is right-handed and the file frame has the opposite
  handedness, so the conversion is a mirror: file = `(b.x/s, b.z/s, b.y/s)` and Blender =
  `(f.x*s, f.z*s, f.y*s)` with `s = cm_per_unit/100`. A mirror flips triangle winding, so
  `fb_export.py` reverses each triangle's index order and `fb_import.py` reverses it back.
  `check_pipeline.py` proves this with an asymmetric probe (step 7c-7g).
* Sockets are rig nodes named `flame` (muzzle), `cartridge` (ejection port), `Camera01`.
  `grip` is the **first root node** of the gun LMA (not named `*trail*`), so keep `SF_B_root`
  as the first root at the origin.
* Nodes whose name contains `collision` or ends in `_point` are not drawn.
* The first-person eye offset is in the weapon's `.sfc` config (byte 267, 14 floats, file
  units). The camera is placed from the `.sfc`, not from the mesh, so a replacement gun must
  keep the template's origin and orientation.
* LMA MESH records store **no mesh name**. The engine names each mesh after its node
  (`gun:<node>`). The exporter therefore makes one node per rigid mesh part under `SF_B_root`.

### Weapon archive layout

`<data>/weapon/weapon_NNN.sff`: folder `bhw/sf_a_<id>/` with gun leaf `sf_a_g_<id>.lma`
(also accepted: `sf_a_a_<id>.lma`, `sf_a_<id>.lma`), rig `sf_a_b_*`, hands `sf_a_hand*`,
clips `sf_a_m_<action>.lma`, config `sf_a_<id>.sfc`, manifest `sf_a_<id>.sfm`, textures.
The engine reads archives highest number first; `weapon_900.sff` holds pack guns,
`weapon_901.sff` holds remakes.

---

## 2. Files

| file | runs in | what it does |
|---|---|---|
| `fb_common.py` | both | constants, frame/scale maths, name/texture helpers, `ENGINE_FACTS`, PNG read/write, sheet composer |
| `fb_lma.py` | Python 3 | LMA reader/writer mirroring `Lma.cpp`, and `validate_model` (weapon/asset/clip profiles) |
| `fb_import.py` | Blender | LMA -> `.blend`: armature with one bone per node, mesh per part (named after its node), rigid or skinned vertex groups, Principled + image material, custom normals, UV flip |
| `fb_validate.py` | Blender **and** Python 3 | with a `.blend`: normals, winding, UVs, triangle budget, part names, pivots, texture refs; with `--lma`: the plain-Python LMA validator |
| `fb_export.py` | Blender | `.blend` -> LMA + packed texture + `manifest.json`, with validation and read-back check |
| `fb_render.py` | Blender | Cycles CPU renders: left/right orthographic, front/rear three-quarter, wireframe, clay, textured + `sheet.png` + `render_manifest.json` |
| `fb_export_clip.py` | Blender | armature action -> `sf_a_m_<action>.lma` motion clip (30 fps, rotation (+position) tracks) |
| `fb_pack.py` | Python 3 | pack export folder into a `.sff` archive, optionally borrowing rig/hands/clips/`.sfc`/`.sfm` from a template weapon |
| `fb_make_test_asset.py` | Blender | builds the labelled pipeline test asset |
| `check_pipeline.py` | Python 3 | runs the whole chain end to end and prints a pass/fail summary |
| `test_asset/` | — | small Blender-made **pipeline test** fixture reports, not game content (see its README) |

All scripts are command-line only, meant to run headless:
`blender -b --python-exit-code 1 <file.blend> --python <script.py> -- <args>`.
**Always include `--python-exit-code 1`**: without it Blender returns 0 even when the script
raises.

---

## 3. Blender setup

* Tested with the official **Blender 4.5.9 LTS** Linux x64 build. No extra Python packages are
  needed (`numpy` ships with Blender).
* Headless Linux needs the usual X11/GL shared libraries (`libX11`, `libXi`, `libXxf86vm`,
  `libXfixes`, `libXrender`, `libGL`, `libSM`, `libICE`, `libxkbcommon`, `libxcb*`, `libGLVND`).
  In this workspace they were missing from the image, so Ubuntu `.deb` packages were unpacked
  into `/tmp/blibs` and a wrapper `/tmp/blender_run.sh` sets `LD_LIBRARY_PATH` and starts
  Blender. That wrapper is a workspace workaround, not part of the repo. On a normal desktop
  (or any machine with those libraries) use the Blender executable directly.
* Rendering uses Cycles on CPU, so no GPU is required. A 640x360, 24-sample view of the test
  asset takes about 4 s on 2 cores.

---

## 4. Commands

Run from the repo root. `BL` is your Blender executable (here `/tmp/blender_run.sh`).

```bash
# render views (all 7 + sheet) from any .blend
$BL -b --python-exit-code 1 asset.blend --python game/tools/blender_pipeline/fb_render.py -- \
    --out renders --res 960 540 --samples 24

# validate the Blender scene
$BL -b --python-exit-code 1 asset.blend --python game/tools/blender_pipeline/fb_validate.py -- \
    --profile weapon --max-tris 20000 --json scene_report.json

# export to the game format (LMA + texture + manifest, validated)
$BL -b --python-exit-code 1 asset.blend --python game/tools/blender_pipeline/fb_export.py -- \
    --out build --id mygun --texture-stem mygun_atlas --material-name "EMFX Default" --profile weapon

# validate an LMA without Blender (optionally check texture files in a folder)
python3 game/tools/blender_pipeline/fb_validate.py --lma build/mygun.lma \
    --texture-dir build --profile weapon --max-tris 20000 --json build/validate_lma.json

# import an LMA back into Blender (shipped gun, template or own export)
$BL -b --python-exit-code 1 --factory-startup --python game/tools/blender_pipeline/fb_import.py -- \
    --lma build/mygun.lma --out imported.blend --texture-dir build

# export an armature action as a weapon clip
$BL -b --python-exit-code 1 rigged.blend --python game/tools/blender_pipeline/fb_export_clip.py -- \
    --out clips/sf_a_m_idle.lma --action idle --fps 30

# pack a weapon into a .sff archive, borrowing rig/hands/clips/config from template ak74
python3 game/tools/blender_pipeline/fb_pack.py --build build --id mygun \
    --template ak74 --data <Frontborne data folder> --out <data>/weapon/weapon_910.sff

# full self-check (test asset -> validate -> export -> loader -> render -> round trip -> handedness probe -> clip -> pack)
python3 game/tools/blender_pipeline/check_pipeline.py --blender "$BL" \
    --lma-check /path/to/lma_check --out /tmp/fbpipeline_check
```

`fb_export.py` options: `--id`, `--name` (LMA stem, default `sf_a_g_<id>`), `--cm-per-unit`,
`--profile weapon|asset`, `--max-tris`, `--min-tris`, `--max-parts`, `--texture-stem`,
`--material-name`, `--pack-texture/--no-pack-texture`, `--include-hidden`, `--no-validate`,
`--manifest`. `fb_render.py` options: `--res W H`, `--samples`, `--views` (comma list),
`--no-sheet`, `--sheet-cols`, `--bg`.

---

## 5. Workflow for a professionally authored asset

1. **Start in the engine frame.** Either model in Blender with `+X` muzzle, `+Z` up, `+Y`
   left (`-Y` right), in metres at true size (a 94 cm rifle is 0.94 m on X), or import the template gun
   with `fb_import.py` to inherit its origin, then rename/rebuild. Keeping the template origin
   matters because the `.sfc` camera and hand rig assume it.
2. **Parts.** One mesh object per rigid part, named clearly (`receiver`, `barrel`, `magazine`,
   ...). Do not join moving parts. Put all objects at world origin (object transform identity,
   origin at the weapon root). Keep the first root empty named `SF_B_root` at `(0,0,0)`.
   A single skinned mesh (armature modifier) also works; rigid parts are simpler for guns.
   Hidden objects are skipped unless `--include-hidden`.
3. **Sockets.** Add empties (or bones on the armature) named `flame`, `cartridge`, optionally
   `Camera01`; positions in Blender metres. `flame` must be at the front (max X); `cartridge`
   behind it and on the right (`-Y`). The importer also creates these nodes from an LMA.
4. **Materials and UVs.** Use one atlas material per asset (or let `--texture-stem` force one
   layer for all parts). Each material must have one image texture node with an image; the
   image's file name stem (or image name) becomes the layer stem. Pack the atlas as
   `<layer>.png` (or ship a `.dds`/`.tga`/`.jpg` named after the stem). A Principled BSDF with
   the image in Base Color is fine for preview; the exporter reads the image, not the shader
   graph. Work in sRGB colour; no normal/roughness maps are exported. UVs are standard Blender
   UVs; the exporter flips V to the Direct3D convention.
5. **Validate and render.** Run `fb_validate.py` and `fb_render.py`, look at the sheet: both
   orthographic sides, both three-quarter views, wireframe, clay and textured.
6. **Export.** `fb_export.py` writes `build/<name>.lma`, `build/<layer>.<ext>` (packed copy of
   each texture) and `build/manifest.json`. It refuses to write on validation errors (warnings
   are listed in the log and manifest). Packed/generated images are re-encoded to PNG; `.dds`
   sources are re-encoded to PNG too, so DDS compression is not preserved by the exporter.
7. **Check with the game's loader.** Build `lma_check` (see `game/devconsole/tests/lma_check.cpp`):
   `g++ -std=c++23 -I <engine>/Shared <engine>/Shared/SF/Lma.cpp <engine>/Shared/Engine/Core/Strings.cpp game/devconsole/tests/lma_check.cpp -o lma_check`
   then `./lma_check build/<name>.lma` must print `OK`.
8. **Rig and animate (weapon clips).** Weapon clips drive the **gun's own rig** (via the
   template rig `sf_a_b_*`), not a fresh biped. To author a moving part (slide, trigger,
   magazine): import the template rig or the exported LMA, keyframe pose bones on the armature
   (`FB_Rig_<name>` from the importer), then run `fb_export_clip.py --action <name>`. Frame
   rate is fixed to 30 fps (samples at `--fps`). A clip part's pose is its bind pose; only
   tracks that change from rest are written unless `--static-all`. Scale tracks are dropped by
   the loader, so animate rotation (and position) only. Clip file: `sf_a_m_<action>.lma`.
   Keep hands and the template rig as they are unless you have real hand animation data.
9. **Integrate.** Put `sf_a_g_<id>.lma` in `build/` as just described, then
   `fb_pack.py --build build --id <id> --out <data>/weapon/weapon_910.sff`. Without
   `--template` the archive contains your gun, your textures and any clips in `build/clips/`.
   With `--template ak74 --data <data>` it copies the rig, hands, existing clips, `.sfc` and
   `.sfm` from the template folder into `bhw/sf_a_<id>/` and keeps their template file names
   (for example `sf_a_ak74.sfc`); the engine resolves files by the archive folder, so they
   work for the new gun id. The archive is written complete; the engine picks the highest
   numbered archive first. Nothing in an existing archive is edited; remove the archive file
   to uninstall.

Reference code in `game/devconsole/blender/` and `game/devconsole/sf*.py` was read for format
behaviour only; it is not modified or required except `sfcore.py` used by `fb_pack.py` for
archive writing.

---

## 6. Validation checks

`fb_validate.py --lma` (and the check inside `fb_export.py`):

* LMA header, version bytes, chunk sizes, trailing garbage, node/parent rules (unique names,
  parent exists, node count limit), mesh node references.
* Normals: non-zero, unit length, finite; face winding against vertex normals (inverted
  faces); degenerate triangles.
* UVs: finite; warning when outside `[0,1]` (fine for tiling textures, not for atlases).
* Triangle budget (`--max-tris`, default 20000), minimum (`--min-tris`), submesh/part count
  (`--max-parts`, default 32), per-submesh material indices.
* Part names: printable, max 39 bytes, no `collision` or `_point` in drawn part names, unique.
* Pivots/sockets: `flame` at/near the front-most geometry on X (error if behind the muzzle),
  `cartridge` behind `flame` and on the right side (`-Z` file = `-Y` Blender; warning),
  `SF_B_root` at the origin and first root.
* Texture references: layer stem non-empty, file found by the engine's lookup order
  (`--texture-dir` simulates the asset folder), header check (PNG/JPEG/DDS/BMP/TGA magic,
  dimensions), warning for odd sizes.
* Skin: indices in range, weight sums, influence count 1..8, rigid parts valid.
* Clip profile: motion part names valid and unique, finite pose/track values, key times
  non-negative and sorted, unit quaternions, key count/duration summary.

Scene checks (Blender): same normal, winding (respects negative object scale), UV, part-name,
triangle budget, pivot and texture-reference checks on the `.blend`, before export. Export
rejects topology-changing modifiers on skinned meshes and skinned vertex indices outside the
base mesh (it evaluates modifiers on the depsgraph and checks the result).

---

## 7. Format notes where the repo documentation is incomplete

`MODEL_FORMAT.md` is accurate for the shipped data it describes, but a few statements are
incomplete for weapons. This pipeline follows the loader/engine source; `MODEL_FORMAT.md` was
**not** edited (outside this folder's ownership). Report these to the owner:

| `MODEL_FORMAT.md` | Actual engine/loader | Handled here |
|---|---|---|
| §6: "file units: `kSfToCm = 0.5` cm per unit" (presented as universal) | Weapons use **0.233 cm/unit** (`derive_view_scale`); characters/props use 0.5 | `WEAPON_CM_PER_UNIT = 0.233` for weapon profile; `--cm-per-unit` overrides |
| §6: "model file frame: +Y up, character faces -Z, +X is character's left" | That is the character frame. Weapons use a different frame: **+X muzzle, +Y up, +Z shooter's left** (-Z right; engine `+X` right, `+Y` up, `+Z` forward and `to_engine(x,y,z) = (-z, y, x)` maps file -Z to engine right; shipped M4A1 `cartridge` at -Z) | Blender frame +X fwd, +Z up, +Y left (-Y right); mirror conversion `file = (b.x, b.z, b.y)/s`, winding reversed on export/import (`fb_common.py`) |
| §2.1 / §4: MESH `uv_sets`: "0, 1, 2 or 4" | Loader accepts **0..8** (`kMaxUvSets = 8`), rejects >8; the engine reads only set 0 | Writer emits 1 set; validator accepts 1 |
| §2.1: submesh tag "low byte material, high byte UV-set count" | Loader ignores the high byte (uses mesh-header `uv_sets` for stride); writer copies the count for compatibility | Writer writes high byte = uv_sets |
| §4: "LMA v3 material: 148-byte payload" / "layer 68 bytes" (as fixed sizes) | Loader reads a NUL-terminated string up to `chunk_size` and does not require 148/68; larger payloads are skipped correctly | Writer keeps 148/68 to match shipped files; reader accepts any size |
| §2.1: node "184-byte fixed payload" | Loader accepts any chunk >= 184 and reads only the first 120 bytes | Writer emits 184; reader accepts >= 184 |
| §5: textures "resolved in character's folder then shared folders (`sf_c_texture/`, ...)" and only mentions character formats | For weapons: folder -> `bhw/sf_a_texture/` -> bare stem, extensions `.dds,.tga,.jpg,.png,.bmp` in that order; BMP is decodable; DDS BC1/2/3 kept compressed | Texture check follows this order; exporter packs PNG named `<stem>.png` |
| Not stated: mesh names | LMA stores no mesh name; the engine names each mesh after its node (`gun:<node>`) | Exporter creates one part node per rigid mesh object under `SF_B_root` |
| Not stated: rig limits | Loader rejects >255 nodes; shader holds 128 bone matrices | Validator checks node/skin counts |
| Not stated: alpha behaviour | No material flags; alpha < 0.5 clipped for cut-out textures, partial alpha blended (decided from texture content) | Documented; validator does not require flags |
| §3/§7 tooling table | Does not list the Blender pipeline | Left to the owner to add a row if wanted |

Note on the old gun generator (`game/tools/gunremake/`): its 10 part meshes all hang off
`SF_B_root`, so every part is named `gun:SF_B_root` by the engine, and it assembles primitives
rather than modelling. That approach is not reused here.

---

## 8. Test asset and what was tested

`test_asset/` holds the small Blender-made fixture reports: `manifest.json`,
`validate_lma.json` and `scene_report.json` for the pipeline test asset (bevelled block +
bevelled collar, 2 parts, 232 triangles, 290 exported vertices, 5 nodes, 1 atlas material,
sockets `SF_B_root`, `flame`, `cartridge`; material `EMFX Default`, layer `pipeline_test_tex`).
It is clearly a pipeline test, not a game asset. The source `.blend` (with the hidden FONT label
"PIPELINE TEST ASSET - NOT A GAME ASSET"), the exported `pipeline_test.lma` (14,555 bytes,
sha256 in the manifest), the generated 256x256 `pipeline_test_tex.png`, the renders and
`sheet.png` are rebuilt by `check_pipeline.py` into its build folder and are not committed,
to keep the repo small.

`check_pipeline.py` was run end to end with Blender 4.5.9 and `lma_check`, every step reported
OK:

1. `fb_make_test_asset.py` built the `.blend` and atlas PNG (texture path stored relative).
2. `fb_validate.py` on the scene passed.
3. `fb_export.py` wrote `pipeline_test.lma` (14,555 bytes; 5 nodes, 2 parts, 1 material,
   232 tris, 290 verts, 0 errors, 0 warnings) + packed texture + manifest.
4. Plain-Python LMA validation passed.
5. `lma_check` (game `Lma.cpp`) printed `OK nodes=5 meshes=2 materials=1 verts=290 tris=232
   motion=0` and listed material `EMFX Default` layer `pipeline_test_tex`.
6. `fb_render.py` produced all 7 views + `sheet.png`; the sheet was opened and inspected: left
   ortho shows the muzzle/collar on the left, right ortho on the right, both three-quarter
   views, wireframe, clay and textured views are lit and framed correctly; the atlas is visible
   on the textured views.
7. Round trip: re-imported the LMA with `fb_import.py` (armature + vertex groups), re-exported
   with `fb_export.py`; 290 vertices both times; positions (0.05 unit), normals (dot 0.999) and
   UVs (0.003) matched, nodes/materials/parts identical; `lma_check` on the round-tripped
   skinned LMA printed OK.
   7c-7g. **Handedness probe** (fails if the sign is flipped back): an asymmetric tetrahedron
   with one corner 0.030 m out on the shooter's left (Blender `+Y`) was exported. The corner
   landed at file `z = +12.876` (0.030 m / 0.00233 m per unit; file `+Z` = shooter's left, `-Z`
   = right). The left face (corners B, C, D) has winding normal `(0.316, 0.789, 0.526)` and
   its vertex normals match it, so the face points to file `+Z` and is not inside-out; the LMA
   validator reported no winding error. Re-imported, the corner is back at Blender
   `(0.010, +0.030, 0.000)` and the scene validator found no inverted face. With the old sign
   restored (file `z = -b.y`), the same run fails at this step:
   `the shooter's-left corner (Blender +Y, 0.030 m) must land on file +Z = +12.876 units; max file z is -0.000`.
8. Clip: keyed one bone in the round-tripped rig, exported `sf_a_m_test_cycle.lma` (13 frames,
   0.4 s at 30 fps), `lma_check` printed `OK ... motion=1`.
9. Pack: generated the devconsole synthetic data folder (`sample_data.py`), packed a
   `weapon_910.sff` with `--template ak74` (7 entries: gun, texture, rig, hands, clip, sfc,
   sfm), verified archive keys, re-validated the gun read back from the archive, `lma_check` OK.
10. Negative validator checks (missing texture, triangle budget, inverted triangle, `flame`
    behind the muzzle, `collision`-named visible part, zero normal) each produced the expected
    error.
11. Import of a foreign LMA (the synthetic `sf_a_g_ak74.lma` from `sample_data.py`, 12 tris/3
    nodes) succeeded; scene validation then flagged only the stub's own placeholder defects
    (missing texture file, stub normals/pivot), which is expected for that stub data.

---

## 9. Limits and unverified items

* The asset was **not loaded in the Windows game client** and not rendered by the D3D11
  renderer. It was verified with the compiled game `Lma.cpp` loader (`lma_check`) and the
  Python validator only.
* Handedness ground truth: engine source (`Model.hpp`, `Model.cpp`, `WorldRenderer.cpp`) and
  the shipped M4A1 `cartridge` socket at `-Z` in `weapon_001.sff` (read by the animation work,
  not re-read from the archive here; no shipped data is in this repo). The exporter now writes
  the same handedness as the shipped guns. The pipeline was not yet run against a real
  shipped gun from the archive (import, re-export, compare), and the D3D11 front-face/cull
  behaviour was not exercised; the winding check assumes faces wind counter-clockwise around
  their vertex normals, the convention the export/import and round trip keep.
* Full `Model.cpp` loading (`load_weapon`) was not exercised against real archives: the repo
  has no real shipped weapon data and the test data is synthetic stubs. `fb_pack.py`'s template
  borrowing was tested against those synthetic stubs only.
* Renders use Cycles (CPU) with neutral studio lights. They are for inspection, not a
  prediction of the engine look (half-Lambert wrap, rim, fixed glint, in-game camo shader).
* The test asset is a simple bevelled shape; it does not prove that a full authored weapon
  looks right in game. The exporter was exercised for rigid parts and for skinned parts via
  the round trip, not for a full multi-part weapon. The handedness probe proves the axis
  mapping, face rewinding and round trip on a tetrahedron, not on a full gun model.
* Character/biped animation, `.fxm`/`.fxa` clips and character skinning are out of scope; the
  clip exporter targets weapon rigs. Only one action per clip is exported.
* `fb_import.py --with-empty-nodes` is provided for pipelines that want empties for every node
  instead of armature bones; it is not exercised by the self-check.
* Rendering needs X11/GL libraries on a headless machine; the workspace workaround (`/tmp/blibs`,
  `/tmp/blender_run.sh`) is not part of the repo.
* No real shipped textures were tested for resolution/format beyond the header facts; the DDS
  compressed path is engine-side and not touched by the pipeline.

## 10. What is needed from the owner

1. Run the exported test archive on the Windows client (drop `weapon_910.sff` into the weapon
   pack and check the gun loads and fires) to confirm end-to-end.
2. Provide access to the real Frontborne data archive (or a template weapon folder with real
   `sf_a_ak74`/rig/hands/`.sfc`) so `--template` integration and `load_weapon` can be tested
   against real data.
3. Confirm the desired weapon material/atlas convention for production (single 512-1024 px
   atlas, layer stem naming, material name `EMFX Default`) and whether custom skins should rely
   on the in-shader camo params or on painted atlases.
4. Decide whether `MODEL_FORMAT.md` should be updated by its owner with the weapon scale/frame,
   UV-set limit, texture lookup order and mesh-naming notes listed in section 7.
