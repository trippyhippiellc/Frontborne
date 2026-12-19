# Operator look: urban SWAT

`frontborne_urban_v3.lma` — **21,976 triangles**, 14,374 vertices, 52 nodes (51 Delta biped
bones + mesh node), 9 materials / 8 submeshes, 943,298 bytes. Sample only, not wired into
the game.

Built from the same body and rig as the standard soldier v3 (`../../v3_body.py`, look
`urban`); only the gear and textures change:

* **Camo and vest:** dark navy / black / slate multi-tone camo (`fb_urb_camo`,
  `fb_urb_camo_dirty`) and a black-navy vest atlas (`fb_urb_vest`) with a light `POLICE`
  patch on the admin pouch and `SWAT` across the back patch, plus the same MOLLE rows, mag
  pouches, radio and side pouches as the standard plate carrier.
* **Head:** high-cut helmet with glossy goggles worn over the eyes (dark glass lenses with
  bright diagonal reflections from the goggle-lens region of the shared pads atlas) and a
  strap around the helmet.
* **Arms:** short rolled sleeves: the camo sleeve ends in a rolled cuff just past the
  elbow, the forearms are bare skin, gloves stay on.
* **Rest of body:** belt with holster and pouches, cargo trousers, knee pads and laced
  boots as on the standard look.
* **Textures:** 1024 x 1024 camo, dirty camo, vest and helmet cover; shared `fb_v3_*` face,
  skin, pads and boots (skin 512 x 512).

## Files

| file | committed | what it is |
|---|---|---|
| `README.md`, `manifest.json` | yes | this file, stats and file list |
| `../../preview/urban_front.png`, `../../preview/urban_three_quarter.png` | yes | 480 x 700 studio previews (mid-grey backdrop), saved in `preview/` under the look name |
| `frontborne_urban_v3.lma` | no | generated model |
| `frontborne_urban_v3.json` | no | generated stats dump |
| `fb_urb_*.png` | no | generated textures (camouflage, dirty camo, vest, helmet) |
| `export/` | no | generated OBJ / MTL / glTF / GLB + textures for Blender and the Dev Console |

The textures all looks share (`fb_v3_face`, `fb_v3_skin`, `fb_v3_pads`, `fb_v3_boots`) live
in `../../shared_tex/`; a preview render needs both folders.

## Build and view (owner's PC)

```powershell
cd game\devconsole\sample_soldier_v3
py -3 build_v3.py --look urban          # writes this folder's .lma, textures, export\
py -3 render_previews_v3.py --look urban
py -3 ..\lma_tool.py summary operators\urban\frontborne_urban_v3.lma --brief
```

Dev Console path: **Import** tab, kind **Character**, template `delta`, piece `upperbody`,
mesh `devconsole\sample_soldier_v3\operators\urban\export\frontborne_urban_v3.obj`,
texture empty; start with `--dev`.

## Validation done here

* Game loader check (`tests/lma_check` built from `Shared/SF/Lma.cpp`, upstream commit
  `9c3c278`): `OK nodes=52 meshes=1 materials=9 verts=14374 tris=21976`.
* `lma_tool.py roundtrip`: `OK` (identical after JSON round trip).
* Skin weights: 1 to 3 influences per original vertex, every row sums to 1.0.
* Previews rendered from the built `.lma` and generated textures with `sfrender.py`.

**Not verified:** loaded in `Frontborne.exe`; posed with real clips (owner's motion data
was not available in the generator workspace); Blender import.
