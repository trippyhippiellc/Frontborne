# Sample weapon: BULWARK MG (original, new)

Class: LMG — Light machine gun, box magazine, belt, bipod. Built by `game/tools/gunmodel/gen_pack.py` on top of
`gunlib.py` and `render.py`. **Sample only**: no default weapon is replaced, and the game loads
nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, 1320x380 RGBA PNG, 2x supersampled (rgba6bit (reduced to stay small)) |
| `preview_firstperson.png` | first-person-like view, 1320x360 RGBA PNG, 2x supersampled (rgba7bit (reduced to stay small)) |
| `../gun_pack_sheet.png` | contact sheet: all 7 guns with names and tri counts |
| `manifest.json` | tri/vertex counts, size, nodes, template pairing, atlas style, file sizes |

**Triangles: 5,132** (pack range 2,500-7,000), **8,978 vertices**,
1013.0 x 264.7 x 183.0 mm = 101.3 cm long in game.
Nodes: `SF_B_root`, `flame` (muzzle) at [656.0, 0.0, 0.0] mm, `cartridge` at [15.0, -14.0, 30.5] mm;
material `EMFX Default`, layer `sf_a_g_bulwark`.
Atlas: 512x512 generated, desert-tan polymer (handguard, box magazine, stock) + steel wear + rubber + brass accent (belt rounds); markings "BULWARK MG / FRONTBORNE ARMS 7.62 NATO / 7.62".
Parts: large receiver with feed cover, hinge, latch, ejection port and bolt carrier, rear rail and ring rear sight, receiver carry handle with rubber grip sleeve, barrel, slotted flash hider, gas tube, gas block and front sight, tan handguard with vents, folding bipod with yoke, pivot, two legs, brace rods, cross brace and rubber feet, big tan box magazine with adapter, base rim, ribs and latch, brass belt with steel links on the left, raked grip, trigger and guard, accent selector, fixed polymer stock with hinge block, cheek riser, rubber butt pad, QD socket and sling swivel.

## Regenerate the model files

The `.lma`, `.obj/.mtl/.gltf/.glb` and the atlas PNG are not stored in git. The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_pack.py --only bulwark
```

(no `--only` builds all six guns, their previews and `gun_pack_sheet.png` in one run).

Outputs in this folder after running: `sf_a_g_bulwark.lma` (game model, 5,132 tris),
`sf_a_g_bulwark.png` (atlas and game texture), `sf_a_g_bulwark.obj`, `.mtl`, `.gltf`, `.glb`,
`manifest.json` and the two previews.

## Try it in the game (no C++ change, no default replaced)

```powershell
# from the repo root, with the real data folder
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun bulwark
game\bin\Frontborne.exe --dev

# optional: take over the m249 slot model (code A031) instead of a new slot
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun bulwark --replace A031
```

Without `--replace` the gun is a new dev slot `x:dev:bulwark` that borrows the `m249` rig,
hands, clips, `.sfc` and `.sfm` (handling stays the template's). `--replace A031` puts
this gun on the m249 slot model. The weapon folder `x/dev/bhw/sf_a_bulwark` goes into
`game\bin\devdata\weapon\x001.sff` and `x:dev:bulwark` is added to `game\bin\dev_registry.json`.
Without `--dev` the game ignores all of it.

Not verified on Windows here: the in-game look, first-person pose and ADS with the template `.sfc`,
hands and reload clips. See `game/tools/gunmodel/README.md` for the pack overview.
