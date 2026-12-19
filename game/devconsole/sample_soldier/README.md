# Frontborne sample soldier v2

A refined, higher-poly soldier in the Soldier Front character format (`.lma`), built by
`build_soldier.py` from code (`frontborne_soldier_v2.lma`, 567,228 bytes). **It is a sample
only.** Nothing here is wired into the game; `game/` does not reference this folder.

| | old Delta default soldier | new v2 sample |
|---|---|---|
| triangles | 2,292 (9 pieces) | **13,436** |
| vertices | 1,467 | 8,447 (skinned, 1 UV set) |
| nodes | 51 bones + mesh node | 51 bones + mesh node (same names, same parents, same bind pose) |
| materials / submeshes | 2 per piece | 8 materials, 7 submeshes |
| textures | 2002-style flat camo / face photos | 7 generated PNGs, 512x512 (camo, vest, helmet, face, skin, pads, boots) |

What it has that the old one does not: a proper helmet with a band and chin strap, a plate
carrier with pouches, shoulder straps, side panels and a collar, a belt, cargo pockets, knee
pads with straps, shaped combat boots with soles, and gloves with five separate fingers per
hand. The silhouette is a modern infantryman instead of a 2002 block figure.

## Files

The generated binaries (the `.lma`, the seven textures, `export/` and `preview/`) are **not
stored in git** (they are 0.05-1.3 MB each). One command recreates all of them here with the
stdlib only, exactly as listed in `manifest.json`:

```powershell
cd game\devconsole\sample_soldier
py -3 build_soldier.py        # -> frontborne_soldier_v2.lma, frontborne_soldier_v2.json, fb_v2_*.png, export\
py -3 render_previews.py      # -> preview\front, three_quarter, side, back (.png)
```

`python3 render_previews.py --real-data <play-soldier-front/data>` also renders the posed
previews (`preview/posed_*.png`, clips `u_04_wait` at 4.5 s and `u_04_reload00` at 0.6 s) and
the old-vs-new comparisons (`compare_*.png`; needs Pillow for the old JPEG textures, local
only; do not commit those).

| file | what it is |
|---|---|
| `build_soldier.py` | committed: procedural builder + texture painter + exporter (writes every generated file below) |
| `render_previews.py` | committed: preview renderer (pure-Python software renderer, `sfrender.py`) |
| `delta_skeleton.json` | committed: the 51 bones copied from real `sf_c_delta/sf_c_deltaforce_bone.lma` |
| `manifest.json` | committed: tri/vertex counts, materials, submeshes, texture and preview lists, generated file list |
| `frontborne_soldier_v2.lma` | generated: the model (LMA, same container as `sf_c_deltaforce_*.lma`, 567,228 bytes) |
| `frontborne_soldier_v2.json` | generated: human-readable dump (bones, materials, counts, submesh stats) |
| `fb_v2_*.png` | generated: the seven 512x512 textures (camo, vest, face, skin, helmet, pads, boots) |
| `export/` | generated: `frontborne_soldier_v2.obj/.mtl/.gltf/.glb` + textures for Blender |
| `preview/` | generated: `front`, `three_quarter`, `side`, `back`, `posed_*` (`u_04_wait`, 4.5 s), `posed_reload_*` (`u_04_reload00`, 0.6 s) |

## Skeleton and animation compatibility

The model has the 51 nodes of the real Delta biped, with identical names, parents and bind
transforms (`build_soldier.py` reads them from `delta_skeleton.json`), plus its mesh node at
index 51. Skin weights are per original vertex, up to 4 influences, each row sums to 1.0.

All 351 distinct part names in the real Delta motion clips resolve the same way as they do
on the old soldier: 52 exact node names and 4 loose aliases drive the biped; the other 295
(`Camera01`, `Bip01 L Forearm twist`, `Bip01 L chain01`, ...) are not in either skeleton and
the game's rig turns them into extra unskinned bones (`Rig::collect_missing_motion`).
`preview/posed_*.png` and the side-by-side `compare_posed` renders show the model deformed by
the real clips `u_04_wait` and `u_04_reload00` through the same pose code.

**Not verified:** the model has not been loaded by `Frontborne.exe` (no Windows/MSVC build
here). It was checked with the game's own format loader source (`tests/lma_check.cpp`
compiled from `Shared/SF/Lma.cpp`: accepted), with `lma_tool.py roundtrip` (identical after
JSON round trip) and with `tests/test_model_tool.py`.

## Previews

`python3 render_previews.py` renders this folder's `preview/` images from the model and
textures here (about 4 s). `--real-data <play-soldier-front/data>` also renders the old
Delta soldier from your own data folder beside the new one (`compare_front.png`,
`compare_three_quarter.png`, `compare_posed.png`) and a posed preview of both. The old
soldier's textures are JPG, so decoding them needs Pillow (optional, local only); without it
the old soldier renders flat grey. **Do not commit the comparison renders**: they show the
original game's soldier and textures. The `preview/` folder in this repository holds the new
model only.

The comparison (`--real-data`, done in the workspace with the real data) reported old Delta
default soldier = 9 pieces, 2,292 tris; new = 13,436 tris; both posed by `u_04_wait`,
`u_04_reload00` and `u_01_shoot00` without detached parts.

## Trying it as a dev character (owner's PC)

1. Open the Dev Console (`game\Dev Console.cmd`), **Import** tab, kind **Character**.
2. Template: `delta`; piece: `upperbody` (or `head`, `legs`, ... for the other pieces);
   mesh: `devconsole\sample_soldier\export\frontborne_soldier_v2.obj`; texture: leave empty
   (the OBJ's MTL names the textures beside it) or pick one.
3. Start the game with `--dev` and pick the new character in the dev list.

This replaces one piece per import; importing the same OBJ for each of the nine default
slots (`head`, `upperbody`, `legs`, `leftarm`, `rightarm`, `lefthand`, `righthand`,
`leftfoot`, `rightfoot`) gives the full soldier with the v2 mesh in every slot. (Each
imported piece carries the whole mesh, so the result is one full v2 soldier per slot; do not
mix it with old pieces in the same import set unless you mean to.) The OBJ is the whole
soldier, so the simple path is: import it once for any slot and look at it in-game.

## Rebuilding

```powershell
cd game\devconsole\sample_soldier
py -3 build_soldier.py            # rewrites the .lma, textures, json and export\
py -3 render_previews.py          # rewrites preview\
py -3 ..\lma_tool.py summary frontborne_soldier_v2.lma
```

`build_soldier.py` uses only the standard library (Python 3.12). The model frame is +Y up,
facing -Z, native units (0.5 cm each), same as the shipped files.
