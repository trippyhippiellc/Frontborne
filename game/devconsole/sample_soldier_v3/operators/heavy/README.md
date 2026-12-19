# Operator look: heavy assault

`frontborne_heavy_v3.lma` — **24,108 triangles**, 15,665 vertices, 52 nodes (51 Delta biped
bones + mesh node), 10 materials / 9 submeshes, 1,031,233 bytes. Sample only, not wired into
the game.

Built from the same body and rig as the standard soldier v3 (`../../v3_body.py`, look
`heavy`); only the gear and textures change:

* **Head:** high-cut helmet as on the standard look plus a curved ballistic face shield from
  the helmet rim to the chin: painted steel with a dark vision slit and glint, vertical
  ribs, bolts, edge wear and hinges. The shield has its own material (`fb_hvy_visor`).
* **Torso:** bulk plate carrier (about 5 units thicker all round than the standard one),
  four magazine pouches with flaps and mag tops, admin pouch, radio with antenna, larger
  side pouches, back plate, shoulder straps, armoured collar ring and a hanging groin plate.
* **Shoulders:** layered hard pauldrons over both deltoids.
* **Right leg:** drop-leg thigh rig: two webbing bands round the thigh, holster platform
  with pistol grip and a magazine pouch. No belt holster on this look.
* **Rest of body:** sleeves, gloves, belt with pouches, cargo trousers, knee pads and laced
  boots as on the standard look.
* **Textures:** dark ranger green / charcoal camo (`fb_hvy_camo`, `fb_hvy_camo_dirty`),
  dark vest atlas (`fb_hvy_vest`), dark helmet cover (`fb_hvy_helmet`), 512 x 512 visor
  (`fb_hvy_visor`), shared `fb_v3_*` face, skin, pads and boots.

## Files

| file | committed | what it is |
|---|---|---|
| `README.md`, `manifest.json` | yes | this file, stats and file list |
| `../../preview/heavy_front.png`, `../../preview/heavy_three_quarter.png` | yes | 480 x 700 studio previews (mid-grey backdrop), saved in `preview/` under the look name |
| `frontborne_heavy_v3.lma` | no | generated model |
| `frontborne_heavy_v3.json` | no | generated stats dump |
| `fb_hvy_*.png` | no | generated textures (camo, dirty camo, vest, helmet, visor) |
| `export/` | no | generated OBJ / MTL / glTF / GLB + textures for Blender and the Dev Console |

The textures all looks share (`fb_v3_face`, `fb_v3_skin`, `fb_v3_pads`, `fb_v3_boots`) live
in `../../shared_tex/`; a preview render needs both folders.

## Build and view (owner's PC)

```powershell
cd game\devconsole\sample_soldier_v3
py -3 build_v3.py --look heavy          # writes this folder's .lma, textures, export\
py -3 render_previews_v3.py --look heavy
py -3 ..\lma_tool.py summary operators\heavy\frontborne_heavy_v3.lma --brief
```

Dev Console path: **Import** tab, kind **Character**, template `delta`, piece `upperbody`,
mesh `devconsole\sample_soldier_v3\operators\heavy\export\frontborne_heavy_v3.obj`,
texture empty; start with `--dev`.

## Validation done here

* Game loader check (`tests/lma_check` built from `Shared/SF/Lma.cpp`, upstream commit
  `9c3c278`): `OK nodes=52 meshes=1 materials=10 verts=15665 tris=24108`.
* `lma_tool.py roundtrip`: `OK` (identical after JSON round trip).
* Skin weights: 1 to 3 influences per original vertex, every row sums to 1.0.
* Previews rendered from the built `.lma` and generated textures with `sfrender.py`.

**Not verified:** loaded in `Frontborne.exe`; posed with real clips (owner's motion data
was not available in the generator workspace); Blender import.
