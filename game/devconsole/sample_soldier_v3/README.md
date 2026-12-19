# Frontborne sample soldier v3 and operator looks

A modern-looking soldier in the Soldier Front character format (`.lma`), built from code, on
the same 51-bone 3ds Max biped skeleton as the shipped Delta soldier. It comes in four looks
that share one body and rig and swap gear and textures only:

| look | model | triangles | vertices | gear |
|---|---|---|---|---|
| standard infantry | `frontborne_soldier_v3.lma` | **21,032** | 13,758 | high-cut helmet with rails, NVG shroud, band and chin strap; plate carrier with MOLLE rows, mag/admin/radio/side pouches and back plate; belt with holster and pouches; cargo trousers; knee pads; laced combat boots |
| light recon | `frontborne_recon_v3.lma` | **18,888** | 12,346 | boonie hat, light chest rig (4 webbing rows, 3 mag pouches, admin pouch, radio, side pouches), assault pack with compression straps, long sleeves, belt with holster |
| heavy assault | `frontborne_heavy_v3.lma` | **24,108** | 15,665 | helmet with ballistic face shield (steel mask with vision slit), bulk plate carrier (4 mag pouches, back plate), layered pauldrons, armoured collar, groin plate, drop-leg thigh rig with holster and pouch, long sleeves |
| urban SWAT | `frontborne_urban_v3.lma` | **21,976** | 14,374 | dark navy/black camo, helmet with glossy goggles and strap, plate carrier with `POLICE` chest patch and `SWAT` back patch, short rolled sleeves with bare forearms, belt with holster |

**These are samples only.** Nothing here is wired into the game; `game/` does not reference
this folder and no default model is replaced.

## What changed from sample v2

Sample v2 (`../sample_soldier/`) is still there and still works; this folder is new.

* **Textures:** 1024 x 1024 for camo fabric, dirty camo, vest, helmet and face, pads and
  boots (skin 512). Sharp multi-tone camo with ripstop weave, wrinkles, relief shading,
  dust and mud; a vest atlas with 10 MOLLE webbing rows, bartack stitches, flaps, buckles,
  zipper, velcro patches, radio face and pack panel; a readable face with eyes (sclera,
  iris, pupil, highlight, lash line), brows, nose, lips, stubble, hair and two-tone camo
  paint; glove/knuckle-pad/hard-pad/webbing/plastic/goggle-lens atlas; a boot atlas with
  leather, criss-cross laces and eyelets, scuffed toe caps, sole side wall and lug tread.
* **Geometry:** longer neck, tapered waist and fuller chest, trapezius and deltoid shapes,
  fuller thighs and calves with cloth folds, shaped hands with knuckle plates and slimmer
  fingers, cloth cargo pockets with flaps, knee pads with two straps and side buckles,
  laced combat boots with heel blocks and lug soles, a belt with buckle/keepers/holster and
  pouches, and a vest with real raised MOLLE strips and pouches over the texture.
* **Previews:** 480 x 700, camera-relative neutral studio key light, full colour, flat
  mid-grey backdrop, 2x supersampling, palette-quantized to about 45-54 KB per PNG.

## Files

The generated binaries (`.lma`, `*.png` textures, the preview PNGs in `preview/`, `export/`,
`shared_tex/`, `standard/`) are **not stored in git**. One command set recreates them with the Python standard library
only, exactly as listed in `manifest.json`:

```powershell
cd game\devconsole\sample_soldier_v3
py -3 build_v3.py               # all four looks: .lma, textures, json, export\  (about 4 min)
py -3 render_previews_v3.py     # preview\<look>_front.png, _three_quarter.png (+ standard_head.png)
```

Build one look only with `--look standard|recon|heavy|urban`; `--tex-size 512` makes quick
previews; `--no-tex` / `--no-export` skip steps; `--force-tex` rebuilds textures.
`render_previews_v3.py` renders each preview from the built `.lma` and the generated textures
(about 45-54 KB per PNG); the image files are left out of git so the repository stays small.

| file | what it is |
|---|---|
| `build_v3.py` | committed: builds the looks, textures, manifests and OBJ/glTF exports |
| `v3_body.py` | committed: one body builder + the four gear sets (`LOOKS`) |
| `v3_textures.py` | committed: camo and vest painters, atlas layout, look palettes |
| `v3_face_textures.py` | committed: face and skin painters |
| `v3_gear_textures.py` | committed: shared gear painters (gloves, pads, lens, plastic, boots, face shield) |
| `v3_lib.py` | committed: mesh builder (`Body`: tubes, ellipsoids, bands, boxes, surfaces), noise fields, PNG quantizer |
| `render_previews_v3.py` | committed: studio preview renderer (uses `../sfrender.py`) |
| `delta_skeleton.json` | committed: the 51 bones copied from real `sf_c_deltaforce_bone.lma` (same file as v2's) |
| `manifest.json` | committed: summary of all four looks (stats, paths, previews) |
| `preview/` | generated only (left out of git): `standard_front.png`, `standard_three_quarter.png`, `standard_head.png`, `recon_front.png`, `recon_three_quarter.png`, `heavy_front.png`, `heavy_three_quarter.png`, `urban_front.png`, `urban_three_quarter.png` |
| `operators/<look>/` | committed: `README.md`, `manifest.json`; generated here: `frontborne_<look>_v3.lma/.json`, `fb_<look>_*.png`, `export/`; the look's front and three-quarter previews are written to `preview/` under the look name (`recon_*`, `heavy_*`, `urban_*`) |
| `standard/` | generated only: the base soldier's `.lma`, `.json`, textures, `export/` |
| `shared_tex/` | generated only: textures all looks share (`fb_v3_face`, `fb_v3_skin`, `fb_v3_pads`, `fb_v3_boots`) |

## Skeleton and animation compatibility

The model has the 51 nodes of the real Delta biped with identical names, parents and bind
transforms (`build_v3.py` reads them from `delta_skeleton.json`), plus its mesh node at
index 51. Skin weights are per original vertex, up to 3 influences (limit is 4 in the
game's `fill_skin`, 8 in the loader), and every row sums to 1.0 (`skin_check` in each
manifest: `weight_sum_errors: 0`). Because the skeleton is identical to the one every
existing clip drives, the v2 README's result applies: all clips' resolved bone names match
these bones the same way they match the old Delta soldier.

Posed previews with real clips were **not** rendered here: the motion clips live in the
owner's Soldier Front data (`play-soldier-front/data`, archive `force/`), which is not in
this repository and was not available in the generator workspace. Run the v2 renderer's
`--real-data` route on the owner's PC to pose this model with the real clips; the pose and
skinning code (`sfmodel.sample_pose`, `sfmodel.skin_positions`) is the same one used for v2.

## Validation done here

* `tests/lma_check` (the game's own `Shared/SF/Lma.cpp` from upstream OpenSF commit
  `9c3c278`, compiled with g++ 13 as `tests/lma_check.cpp`): all four `.lma` files `OK`,
  52 nodes, 1 mesh, the expected materials and triangle counts (see table).
* `lma_tool.py roundtrip`: all four `OK` (identical after JSON round trip, same byte size).
* `model_stats` / `core.read_model_bytes`: vertices, triangles, submeshes and materials as
  listed in each manifest.
* Previews rendered with the software renderer from the built `.lma` + generated textures.

**Not verified:** loaded in `Frontborne.exe` (no Windows/MSVC here), Blender import not run
here, posed with real clips (data not available here).

## Trying a look as a dev character (owner's PC)

Same route as v2: Dev Console (`game\Dev Console.cmd`), **Import** tab, kind **Character**,
template `delta`, piece `upperbody` (or any slot), mesh
`devconsole\sample_soldier_v3\standard\export\frontborne_soldier_v3.obj` (or
`devconsole\sample_soldier_v3\operators\<look>\export\frontborne_<look>_v3.obj`); leave the
texture empty so the OBJ's MTL names the textures beside it. Start with `--dev` and pick it
in the dev list. The OBJ is the whole soldier, so import it once for any slot.

## Rebuilding and checks

```powershell
cd game\devconsole\sample_soldier_v3
py -3 build_v3.py
py -3 render_previews_v3.py
py -3 ..\lma_tool.py summary standard\frontborne_soldier_v3.lma --brief
```

`build_v3.py` uses only the standard library (Python 3.12). The model frame is +Y up,
facing -Z, native units (0.5 cm each), same as the shipped files.
