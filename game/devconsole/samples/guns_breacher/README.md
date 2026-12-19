# Sample weapon: BREACHER 12 (original, new)

Class: Shotgun — Pump shotgun, wood furniture, 12-gauge. Built by `game/tools/gunmodel/gen_pack.py` on top of
`gunlib.py` and `render.py`. **Sample only**: no default weapon is replaced, and the game loads
nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, 1320x380 RGBA PNG, 2x supersampled (rgba6bit (reduced to stay small)) |
| `preview_firstperson.png` | first-person-like view, 1320x360 RGBA PNG, 2x supersampled (rgba8) |
| `../gun_pack_sheet.png` | contact sheet: all 7 guns with names and tri counts |
| `manifest.json` | tri/vertex counts, size, nodes, template pairing, atlas style, file sizes |

**Triangles: 3,620** (pack range 2,500-7,000), **5,847 vertices**,
1001.8 x 168.1 x 65.5 mm = 100.2 cm long in game.
Nodes: `SF_B_root`, `flame` (muzzle) at [608.0, 0.0, 0.0] mm, `cartridge` at [30.0, 12.0, 24.5] mm;
material `EMFX Default`, layer `sf_a_g_breacher`.
Atlas: 512x512 generated, wood furniture (POLY band) + gunmetal steel wear + rubber butt pad + brass accent (shell bases, bead); markings "BREACHER 12 / FRONTBORNE ARMS 12GA / 12GA 2.75".
Parts: receiver with top rib, ejection port and bolt, cross-bolt accent safety, trigger and guard, barrel with muzzle crown, vent rib, magazine tube with cap and barrel clamp, wood pump forend with seven grip ribs, action bars, wood wrist stock, butt, comb and rubber butt pad, grip cap, four spare shells with brass bases in a side saddle on the left, ghost-ring rear sight and brass bead front sight.

## Regenerate the model files

The `.lma`, `.obj/.mtl/.gltf/.glb` and the atlas PNG are not stored in git. The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_pack.py --only breacher
```

(no `--only` builds all six guns, their previews and `gun_pack_sheet.png` in one run).

Outputs in this folder after running: `sf_a_g_breacher.lma` (game model, 3,620 tris),
`sf_a_g_breacher.png` (atlas and game texture), `sf_a_g_breacher.obj`, `.mtl`, `.gltf`, `.glb`,
`manifest.json` and the two previews.

## Try it in the game (no C++ change, no default replaced)

```powershell
# from the repo root, with the real data folder
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun breacher
game\bin\Frontborne.exe --dev

# optional: take over the m870 slot model (code A022) instead of a new slot
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun breacher --replace A022
```

Without `--replace` the gun is a new dev slot `x:dev:breacher` that borrows the `m870` rig,
hands, clips, `.sfc` and `.sfm` (handling stays the template's). `--replace A022` puts
this gun on the m870 slot model. The weapon folder `x/dev/bhw/sf_a_breacher` goes into
`game\bin\devdata\weapon\x001.sff` and `x:dev:breacher` is added to `game\bin\dev_registry.json`.
Without `--dev` the game ignores all of it.

Not verified on Windows here: the in-game look, first-person pose and ADS with the template `.sfc`,
hands and reload clips. See `game/tools/gunmodel/README.md` for the pack overview.
