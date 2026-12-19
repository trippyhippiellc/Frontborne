# Operator look: light recon

`frontborne_recon_v3.lma` — **18,888 triangles**, 12,346 vertices, 52 nodes (51 Delta biped
bones + mesh node), 9 materials / 8 submeshes, 816,890 bytes. Sample only, not wired into
the game.

Built from the same body and rig as the standard soldier v3 (`../../v3_body.py`, look
`recon`); only the gear and textures change:

* **Head:** boonie hat (soft crown + wide drooping brim + webbing band), no helmet. The
  face texture now paints hair on the sides and back of the head, which shows below the hat.
* **Chest:** light chest rig instead of a plate carrier: short tan body, four raised webbing
  rows, three magazine pouches with flaps and mag tops, admin pouch, radio with antenna,
  two side utility pouches, shoulder straps. No back plate.
* **Back:** small assault pack with lid, two compression straps and buckles.
* **Rest of body:** same sleeves, gloves, belt with holster and pouches, cargo trousers,
  knee pads and laced boots as the standard look.
* **Textures:** light tan / olive multi-tone camo (`fb_rec_camo`, `fb_rec_camo_dirty`), tan
  vest atlas (`fb_rec_vest`), camo hat cover (`fb_rec_helmet`), shared `fb_v3_*` face, skin,
  pads and boots. The camo and vest maps are 1024 x 1024; skin is 512 x 512.

## Files

| file | committed | what it is |
|---|---|---|
| `README.md`, `manifest.json` | yes | this file, stats and file list |
| `../../preview/recon_front.png`, `../../preview/recon_three_quarter.png` | yes | 480 x 700 studio previews (mid-grey backdrop), saved in `preview/` under the look name |
| `frontborne_recon_v3.lma` | no | generated model |
| `frontborne_recon_v3.json` | no | generated stats dump |
| `fb_rec_*.png` | no | generated textures (camo, dirty camo, vest, helmet/hat) |
| `export/` | no | generated OBJ / MTL / glTF / GLB + textures for Blender and the Dev Console |

The textures all looks share (`fb_v3_face`, `fb_v3_skin`, `fb_v3_pads`, `fb_v3_boots`) live
in `../../shared_tex/`; a preview render needs both folders.

## Build and view (owner's PC)

```powershell
cd game\devconsole\sample_soldier_v3
py -3 build_v3.py --look recon          # writes this folder's .lma, textures, export\
py -3 render_previews_v3.py --look recon
py -3 ..\lma_tool.py summary operators\recon\frontborne_recon_v3.lma --brief
```

To try it as a dev character: Dev Console, **Import** tab, kind **Character**, template
`delta`, piece `upperbody`, mesh
`devconsole\sample_soldier_v3\operators\recon\export\frontborne_recon_v3.obj`, texture
empty. Start the game with `--dev`.

## Validation done here

* Game loader check (`tests/lma_check` built from `Shared/SF/Lma.cpp`, upstream commit
  `9c3c278`): `OK nodes=52 meshes=1 materials=9 verts=12346 tris=18888`.
* `lma_tool.py roundtrip`: `OK` (identical after JSON round trip).
* Skin weights: 1 to 3 influences per original vertex, every row sums to 1.0.
* Previews rendered from the built `.lma` and generated textures with `sfrender.py`.

**Not verified:** loaded in `Frontborne.exe`; posed with real clips (owner's motion data
was not available in the generator workspace); Blender import.
