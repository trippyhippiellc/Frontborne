# Sample weapon: ZENITH AR-9 (original, new)

A modern-looking sample carbine in the game's own `.lma` weapon format, built by
`game/tools/gunmodel/gen_zenith.py`. It is a **sample only**: no default weapon is replaced, and
the game loads nothing new unless you pack it into the dev layer and start with `--dev`.

## Look at it first

| File | What it shows |
| --- | --- |
| `preview_side.png` | side view, old low-poly gun on top vs new gun below (860 px wide, indexed PNG) |
| `preview_firstperson.png` | first-person-like angle, old vs new (720 px wide, indexed PNG) |
| `manifest.json` | tri/vertex counts, size, nodes, bounds, file sizes |
| `sf_a_g_zenith.png` | the generated 512x512 atlas and game texture (polymer, steel wear, dark, rubber, accent, markings). Written by the script, not stored in git |

**Triangles: 4,522 new vs 160 old stand-in** (target was 3,000-8,000). New gun: 8,097 vertices,
868 x 373 x 76.5 mm = 86.8 cm long in game. Old gun in the previews is a flat-shaded stand-in
made by the same script, not the shipped AK-74 art; run
`py -3 game\tools\gunmodel\gen_zenith.py --old-lma <real old gun.lma>` to compare with a real
extracted model.

The previews are small indexed PNGs (24 colours, 6,936 and 9,467 bytes) so they fit the upload
limit used to commit them. The software renderer is in `game/tools/gunmodel/render.py`.

## Regenerate the model files

The `.lma`, `.obj/.mtl`, `.glb` and the texture PNG `sf_a_g_zenith.png` are not stored in git (the
model files are 0.3-0.9 MB each). The generator writes them here:

```powershell
py -3 game\tools\gunmodel\gen_zenith.py            # adds sf_a_g_zenith.lma/.png/.obj/.mtl/.glb here
py -3 game\tools\gunmodel\gen_zenith.py --tga      # also sf_a_g_zenith.tga (uncompressed)
```

Outputs in this folder after running: `sf_a_g_zenith.lma` (game model, 4,522 tris, nodes
`SF_B_root`, `flame`, `cartridge`; material `EMFX Default`, layer `sf_a_g_zenith`),
`sf_a_g_zenith.png`, `sf_a_g_zenith.obj`, `sf_a_g_zenith.mtl`, `sf_a_g_zenith.glb`,
`manifest.json` and the two previews. `manifest.json` lists the sizes the script writes.

## Try it in the game (no C++ change, no default replaced)

```powershell
py -3 game\tools\gunmodel\pack_weapon.py --data C:\path\to\play-soldier-front\data --template m4a1 --replace A006
game\bin\Frontborne.exe --dev
```

`--replace A006` makes the ZENITH show on the M4A1 slot model; omit it for a new slot
`x:dev:zenith` that borrows the M4A1 handling. The weapon folder `x/dev/bhw/sf_a_zenith` in
`game\bin\devdata\weapon\x001.sff` takes the M4A1's rig, hands, clips, `.sfc` and `.sfm`, plus
this gun's LMA and PNG. Without `--dev` the game ignores all of it.

Not yet verified on Windows: the in-game look, first-person pose/ADS with the template `.sfc`
eye, hands and reload clips. See `game/tools/gunmodel/README.md` for the format notes.
