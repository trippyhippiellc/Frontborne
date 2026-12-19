# Sample weapon: POCKET-9 (original, new)

Class: Pistol — Compact semi-auto pistol, slide, 3-dot sights. Built by `game/tools/gunmodel/gen_pack.py` on top of
`gunlib.py` and `render.py`. **Sample only**: no default weapon is replaced, and the game loads
nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, 1320x380 RGBA PNG, 2x supersampled (rgba8) |
| `preview_firstperson.png` | first-person-like view, 1320x360 RGBA PNG, 2x supersampled (rgba7bit (reduced to stay small)) |
| `../gun_pack_sheet.png` | contact sheet: all 7 guns with names and tri counts |
| `manifest.json` | tri/vertex counts, size, nodes, template pairing, atlas style, file sizes |

**Triangles: 2,752** (pack range 2,500-7,000), **5,370 vertices**,
196.5 x 179.0 x 36.4 mm = 19.6 cm long in game.
Nodes: `SF_B_root`, `flame` (muzzle) at [102.0, 0.0, 0.0] mm, `cartridge` at [34.0, 12.0, 14.5] mm;
material `EMFX Default`, layer `sf_a_g_pocket`.
Atlas: 512x512 generated, black polymer frame + bright steel slide with wear + rubber stipple panels + red-orange accent (trigger blade, 3 sight dots); markings "POCKET-9 / FRONTBORNE ARMS 9X19 / 9X19".
Parts: bevelled slide with rear and front cocking serrations, top rib, striker housing, ejection port and extractor, barrel with dark crown and slide nose bushing, front and rear sights with three accent dots, polymer frame and dust cover with accessory rail teeth, slide stop, takedown pin, trigger pin, magazine release, trigger guard and accent trigger blade, raked polymer grip with rubber stipple panels and ribs, backstrap pad, beavertail, extended magazine floor plate and base pad, magwell flare, grip screws and lanyard loop.

## Regenerate the model files

The `.lma`, `.obj/.mtl/.gltf/.glb` and the atlas PNG are not stored in git. The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_pack.py --only pocket
```

(no `--only` builds all six guns, their previews and `gun_pack_sheet.png` in one run).

Outputs in this folder after running: `sf_a_g_pocket.lma` (game model, 2,752 tris),
`sf_a_g_pocket.png` (atlas and game texture), `sf_a_g_pocket.obj`, `.mtl`, `.gltf`, `.glb`,
`manifest.json` and the two previews.

## Try it in the game (no C++ change, no default replaced)

```powershell
# from the repo root, with the real data folder
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun pocket
game\bin\Frontborne.exe --dev

# optional: take over the glock23 slot model (code A002) instead of a new slot
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun pocket --replace A002
```

Without `--replace` the gun is a new dev slot `x:dev:pocket` that borrows the `glock23` rig,
hands, clips, `.sfc` and `.sfm` (handling stays the template's). `--replace A002` puts
this gun on the glock23 slot model. The weapon folder `x/dev/bhw/sf_a_pocket` goes into
`game\bin\devdata\weapon\x001.sff` and `x:dev:pocket` is added to `game\bin\dev_registry.json`.
Without `--dev` the game ignores all of it.

Not verified on Windows here: the in-game look, first-person pose and ADS with the template `.sfc`,
hands and reload clips. See `game/tools/gunmodel/README.md` for the pack overview.
