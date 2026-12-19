# Sample weapon: KESTREL BP-5 (original, new)

Class: Bullpup rifle — Bullpup assault rifle, camo, reflex sight. Built by `game/tools/gunmodel/gen_pack.py` on top of
`gunlib.py` and `render.py`. **Sample only**: no default weapon is replaced, and the game loads
nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, 1320x380 RGBA PNG, 2x supersampled (rgba7bit (reduced to stay small)) |
| `preview_firstperson.png` | first-person-like view, 1320x360 RGBA PNG, 2x supersampled (rgba6bit (reduced to stay small)) |
| `../gun_pack_sheet.png` | contact sheet: all 7 guns with names and tri counts |
| `manifest.json` | tri/vertex counts, size, nodes, template pairing, atlas style, file sizes |

**Triangles: 3,122** (pack range 2,500-7,000), **5,967 vertices**,
728.0 x 339.6 x 72.9 mm = 72.8 cm long in game.
Nodes: `SF_B_root`, `flame` (muzzle) at [438.0, 0.0, 0.0] mm, `cartridge` at [-112.0, 12.0, 29.0] mm;
material `EMFX Default`, layer `sf_a_g_kestrel`.
Atlas: 512x512 generated, woodland camo polymer (green, dark, tan blotches) + steel wear + rubber + orange accent (selector, reticle); markings "KESTREL BP-5 / FRONTBORNE ARMS 5.56X45 / 5.56".
Parts: one-piece bullpup body with rubber butt pad, cheek rest and pad, lower rear block, full top rail, rear ejection port with bolt and deflector, left charging handle and bolt release, magazine well behind the grip, curved 9-station loft magazine with steel base plate and ribs, raked grip, large trigger guard loop enclosing the hand, trigger, accent selector, camo handguard with vents, short left side rail, barrel, gas collar, slotted flash hider with crown, compact reflex sight with accent reticle on the rail, folded back-up sights and a sling loop.

## Regenerate the model files

The `.lma`, `.obj/.mtl/.gltf/.glb` and the atlas PNG are not stored in git. The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_pack.py --only kestrel
```

(no `--only` builds all six guns, their previews and `gun_pack_sheet.png` in one run).

Outputs in this folder after running: `sf_a_g_kestrel.lma` (game model, 3,122 tris),
`sf_a_g_kestrel.png` (atlas and game texture), `sf_a_g_kestrel.obj`, `.mtl`, `.gltf`, `.glb`,
`manifest.json` and the two previews.

## Try it in the game (no C++ change, no default replaced)

```powershell
# from the repo root, with the real data folder
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun kestrel
game\bin\Frontborne.exe --dev

# optional: take over the aug slot model (code A008) instead of a new slot
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun kestrel --replace A008
```

Without `--replace` the gun is a new dev slot `x:dev:kestrel` that borrows the `aug` rig,
hands, clips, `.sfc` and `.sfm` (handling stays the template's). `--replace A008` puts
this gun on the aug slot model. The weapon folder `x/dev/bhw/sf_a_kestrel` goes into
`game\bin\devdata\weapon\x001.sff` and `x:dev:kestrel` is added to `game\bin\dev_registry.json`.
Without `--dev` the game ignores all of it.

Not verified on Windows here: the in-game look, first-person pose and ADS with the template `.sfc`,
hands and reload clips. See `game/tools/gunmodel/README.md` for the pack overview.
