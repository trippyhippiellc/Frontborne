# Sample weapon: VIPER V9 (original, new)

Class: SMG — Compact suppressed SMG, side-folding stock. Built by `game/tools/gunmodel/gen_pack.py` on top of
`gunlib.py` and `render.py`. **Sample only**: no default weapon is replaced, and the game loads
nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, 1320x380 RGBA PNG, 2x supersampled (rgba7bit (reduced to stay small)) |
| `preview_firstperson.png` | first-person-like view, 1320x360 RGBA PNG, 2x supersampled (rgba6bit (reduced to stay small)) |
| `../gun_pack_sheet.png` | contact sheet: all 7 guns with names and tri counts |
| `manifest.json` | tri/vertex counts, size, nodes, template pairing, atlas style, file sizes |

**Triangles: 4,076** (pack range 2,500-7,000), **7,186 vertices**,
604.0 x 296.6 x 74.4 mm = 60.4 cm long in game.
Nodes: `SF_B_root`, `flame` (muzzle) at [336.0, 0.0, 0.0] mm, `cartridge` at [28.0, 14.0, 24.0] mm;
material `EMFX Default`, layer `sf_a_g_viper`.
Atlas: 512x512 generated, polymer (graphite blue) + steel wear + rubber grip + teal accent; markings "VIPER V9 / FRONTBORNE ARMS 9X19 / CAL 9X19".
Parts: upper and lower receiver, magwell and flare, ejection port and dust cover, charging handle, bolt catch, pins, mag release, accent selector, trigger and guard, full receiver rail and handguard rail, octagonal handguard with vents and a short side rail, barrel, thread collar, stubby suppressor with baffle rings and end cap, straight 9 mm stick magazine with base plate and ribs, raked grip, skeleton side-folding stock on a hinge knuckle with rubber butt pad and cheek pad, ring rear sight and hooded front post sight.

## Regenerate the model files

The `.lma`, `.obj/.mtl/.gltf/.glb` and the atlas PNG are not stored in git. The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_pack.py --only viper
```

(no `--only` builds all six guns, their previews and `gun_pack_sheet.png` in one run).

Outputs in this folder after running: `sf_a_g_viper.lma` (game model, 4,076 tris),
`sf_a_g_viper.png` (atlas and game texture), `sf_a_g_viper.obj`, `.mtl`, `.gltf`, `.glb`,
`manifest.json` and the two previews.

## Try it in the game (no C++ change, no default replaced)

```powershell
# from the repo root, with the real data folder
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun viper
game\bin\Frontborne.exe --dev

# optional: take over the mp5 slot model (code A004) instead of a new slot
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun viper --replace A004
```

Without `--replace` the gun is a new dev slot `x:dev:viper` that borrows the `mp5` rig,
hands, clips, `.sfc` and `.sfm` (handling stays the template's). `--replace A004` puts
this gun on the mp5 slot model. The weapon folder `x/dev/bhw/sf_a_viper` goes into
`game\bin\devdata\weapon\x001.sff` and `x:dev:viper` is added to `game\bin\dev_registry.json`.
Without `--dev` the game ignores all of it.

Not verified on Windows here: the in-game look, first-person pose and ADS with the template `.sfc`,
hands and reload clips. See `game/tools/gunmodel/README.md` for the pack overview.
