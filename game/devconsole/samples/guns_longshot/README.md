# Sample weapon: LONGSHOT X7 (original, new)

Class: Sniper — Bolt-action sniper rifle, scope, muzzle brake. Built by `game/tools/gunmodel/gen_pack.py` on top of
`gunlib.py` and `render.py`. **Sample only**: no default weapon is replaced, and the game loads
nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, 1320x380 RGBA PNG, 2x supersampled (rgba6bit (reduced to stay small)) |
| `preview_firstperson.png` | first-person-like view, 1320x360 RGBA PNG, 2x supersampled (rgba8) |
| `../gun_pack_sheet.png` | contact sheet: all 7 guns with names and tri counts |
| `manifest.json` | tri/vertex counts, size, nodes, template pairing, atlas style, file sizes |

**Triangles: 4,580** (pack range 2,500-7,000), **7,496 vertices**,
1239.2 x 275.1 x 87.1 mm = 123.9 cm long in game.
Nodes: `SF_B_root`, `flame` (muzzle) at [802.0, 0.0, 0.0] mm, `cartridge` at [40.0, 0.0, 20.0] mm;
material `EMFX Default`, layer `sf_a_g_longshot`.
Atlas: 512x512 generated, olive polymer chassis + steel wear + rubber cheek/butt pad + red accent (bolt knob, indicator); markings "LONGSHOT X7 / FRONTBORNE ARMS .338 LM / .338 LM".
Parts: chassis bedding block, round receiver tube with bolt shroud and accent cocking indicator, bolt handle and accent knob, long heavy tapered free-floating barrel, ported muzzle brake with crown, long polymer handguard with vents and top rail plus a short bottom rail (no bipod), detachable box magazine with floor plate and release paddle, trigger and guard, polymer butt stock with cheek riser, rubber cheek pad and butt pad, raked grip, big scope on a base and two rings (tube, ocular and objective bells, steel lens rings, three turrets).

## Regenerate the model files

The `.lma`, `.obj/.mtl/.gltf/.glb` and the atlas PNG are not stored in git. The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_pack.py --only longshot
```

(no `--only` builds all six guns, their previews and `gun_pack_sheet.png` in one run).

Outputs in this folder after running: `sf_a_g_longshot.lma` (game model, 4,580 tris),
`sf_a_g_longshot.png` (atlas and game texture), `sf_a_g_longshot.obj`, `.mtl`, `.gltf`, `.glb`,
`manifest.json` and the two previews.

## Try it in the game (no C++ change, no default replaced)

```powershell
# from the repo root, with the real data folder
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun longshot
game\bin\Frontborne.exe --dev

# optional: take over the awp slot model (code B301) instead of a new slot
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun longshot --replace B301
```

Without `--replace` the gun is a new dev slot `x:dev:longshot` that borrows the `awp` rig,
hands, clips, `.sfc` and `.sfm` (handling stays the template's). `--replace B301` puts
this gun on the awp slot model. The weapon folder `x/dev/bhw/sf_a_longshot` goes into
`game\bin\devdata\weapon\x001.sff` and `x:dev:longshot` is added to `game\bin\dev_registry.json`.
Without `--dev` the game ignores all of it.

Not verified on Windows here: the in-game look, first-person pose and ADS with the template `.sfc`,
hands and reload clips. See `game/tools/gunmodel/README.md` for the pack overview.
