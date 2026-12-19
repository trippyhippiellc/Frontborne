# Gun model sample: ZENITH AR-9

An original modern carbine built from scratch by a Python generator, written in the game's own
`.lma` format, as a sample the owner can judge before any default weapon is replaced.

- Generator: `gen_zenith.py` (geometry + old-gun stand-in + export), `gunlib.py` (mesh builder,
  normals, atlas texture, LMA/OBJ/GLB writers), `render.py` (software preview renderer),
  `pack_weapon.py` (puts the gun into the dev layer as a full weapon folder).
- Sample output folder: `game/devconsole/samples/gun_zenith/` (see its `README.md`).
- Python 3 standard library only. It reuses the Dev Console's LMA writer and OBJ/glTF exporters
  (`game/devconsole/sfcore.py`, `sfgeo.py`), so the bytes are the same the Dev Console writes.

## 1. How a weapon model is stored and loaded (source of truth)

Checked in OpenSF commit `9c3c278`: `Shared/SF/Lma.hpp`, `Shared/SF/Model.cpp`
(`discover_weapons`, `load_weapon`, `derive_view_scale`), `Shared/Game/Rules.cpp`,
`Client/Source/Game/World/GameWorld.cpp`, `Shared/Game/PackMount.cpp`.

**LMA file** (`magic "LMA "`, chunks `u32 id, u32 size, u32 version`):

| Chunk | What it holds |
| --- | --- |
| `0 NODE` v1 (184 B) | name[40], parent[40], position[3], rotation[4] (x,y,z,w), scale[3] |
| `3 MESH` v3 | node index, counts, submeshes; submesh tag low byte = material index, high byte = UV set count; vertex = org u32, pos[3], normal[3], uv[2]x UV sets (36 B with one UV set); u32 indices |
| `4 SKIN` v1 | optional, one entry per original vertex (characters). Weapons are rigid and need no skin |
| `6 MATERIAL` v3 | material name (the guns use `EMFX Default`) |
| `7 MATERIAL LAYER` v2 | texture stem of the material just before it, no extension |

**Weapon folder** in the `weapon` pack (for the shipped guns `bhw/sf_a_<id>/`):

| File | Role |
| --- | --- |
| `sf_a_g_<id>.lma` | the gun mesh (`sf_a_a_*` or `sf_a_<id>` also accepted) |
| `sf_a_b_<id>.lma` | the rig nodes (`sf_b_*` accepted) |
| `sf_a_hand_<id>.lma` | first-person hands (or shared `sf_a_hand.lma`) |
| `sf_a_m_<action>.lma` | clips, by action name (`idle`, `fire`, ...) |
| `sf_a_<id>.sfc` | first-person config: bytes 267+14 hold three floats = where the weapon stands from the camera; `Model::read_view_place` turns that into `view_eye` |
| `sf_a_<id>.sfm` | manifest (clip speeds) |
| `<texture stem>.(png\|tga\|jpg\|dds\|bmp)` | textures, resolved as `folder/<layer>`, then `bhw/sf_a_texture/<layer>`, then `<layer>` in the weapon pack |

`load_weapon` collects the node names of rig + hands + gun into one rig, scales by
`derive_view_scale` = **0.233 cm per native unit** (the AK-74 is 94.3 cm long), then adds the
geometry of each piece. A mesh with no skin binds its whole submesh to the bone of its mesh node.
Node names `collision*` and `*_point` are not drawn. Sockets: **`flame`** = muzzle,
**`cartridge`** = ejection port, `Camera01` = view; the root node of the gun is also the `grip`
attachment. The gun in `samples/gun_zenith` uses the same three nodes as the shipped guns:
`SF_B_root` (root), `flame`, `cartridge`; its mesh node index is 0 (`SF_B_root`).

**How the game picks the held gun:** `Rules.cpp` `kRows[]` maps weapon code + id to a model name
(`{10, "A006", "m4a1", ...}`). `GameWorld.cpp` calls `discover_weapons` (`set.id` = folder name
without `sf_a_`), finds the set, and calls `load_weapon`. A list of ids on the wire is turned
back in to `model` → `bhw/sf_a_<model>`. Admin skins only swap the material of meshes named
`gun:*`. The Dev layer (`DevContent` / `PackMount`) discovers server guns the same way, under
`x/<pack>/bhw/...`, so a dev weapon folder `x/dev/bhw/sf_a_<name>` loads with no loader change.

## 2. What the generator builds

`ZENITH AR-9` — an original carbine design (not a copy of a real gun): upper and lower receiver,
magwell with flare, ejection port and dust cover, brass deflector, forward assist, charging
handle with T-bar, bolt catch, mag release, selector (accent lever), trigger and guard, full top
picatinny rail with teeth on receiver and handguard, octagonal handguard with top rail, side and
bottom slots and a short side rail, barrel, barrel nut, gas block, muzzle brake with ports,
12-station curved magazine with base plate and ribs, buffer tube, castle nut, stock with cheek
riser, rubber butt pad, adjust lever, QD socket and sling loop, raked pistol grip with rubber
insert and base plate, rear aperture sight and hooded front post sight (sight line y = 66 mm),
front sling loop and two decal plates (`ZENITH AR-9 / FRONTBORNE ARMS 5.56x45 / SER ZB-004217`,
`5.56` on the magwell). No real firearm's shape, logo or markings are copied; the names and
serial are made up.

- **Size:** 868 x 373 x 76.5 mm → 86.8 cm long in game at 0.233 cm/unit (fits the AK-74 slot).
- **Triangles:** 4,522 (old stand-in: 160; range asked for: 3,000-8,000). 8,097 vertices.
- **Shape:** beveled boxes (6 faces + 12 chamfers + 8 corners), beveled cylinders, 8-sided
  chamfered loft for the curved magazine.
- **Normals:** area-weighted normals per part, shared across faces whose angle is under the
  part's crease angle (35-40°), so bevels read sharp and cylinders/magazine shade smoothly.
- **UVs:** planar, millimetre-scaled projection into tileable texture bands (polymer, steel,
  dark, rubber, accent) at one texel density; decals address exact pixel boxes. No stretched
  faces and no overlap between bands.
- **Texture:** generated 512x512 atlas, written as an opaque PNG (`sf_a_g_zenith.png`; add
  `--tga` for an uncompressed TGA too). Polymer grain, brushed steel with wear patches, dark
  recesses, stippled rubber, an orange accent band, and bitmap-font markings.
- **Exports:** `sf_a_g_zenith.lma` (game), `sf_a_g_zenith.obj` + `.mtl` (metres, Y-up as in the
  Dev Console export), `sf_a_g_zenith.glb` (glTF 2.0 binary), `manifest.json` (counts, bounds,
  file sizes), `preview_side.png` (660x190, 16 colours), `preview_firstperson.png` (460x150,
  8 colours). The previews use a flat background and a small indexed palette so they stay about
  3.6 KB each in git. The PNG texture `sf_a_g_zenith.png` shows the atlas.

## 3. Run it

```powershell
# from the repo game\ folder on Windows (py -3), or python3 here
py -3 tools\gunmodel\gen_zenith.py
py -3 tools\gunmodel\gen_zenith.py --old-lma C:\path\sf_a_g_ak74.lma   # compare with a real old gun
py -3 tools\gunmodel\gen_zenith.py --tga --out D:\gun_zenith
```

`--old-lma` renders a real gun `.lma` (extract one with the Dev Console or from
`play-soldier-front\data\weapon`) beside the new gun instead of the built-in low-poly stand-in.
Without it the previews show a flat-shaded 160-tri stand-in built by the same file. It is honest
about being a stand-in; it is not the shipped AK-74 art.

## 4. Put it in the game (no C++ change needed)

```powershell
# from game\ on the owner's PC, with the real data folder
py -3 tools\gunmodel\pack_weapon.py --data ..\play-soldier-front\data --template m4a1 --replace A006
bin\Frontborne.exe --dev
```

- `pack_weapon.py` copies the template weapon's rig, hands, clips, `.sfc` and `.sfm` into
  `bin\devdata\weapon\x001.sff` under `x/dev/bhw/sf_a_zenith/`, adds the gun LMA and its PNG,
  and adds `x:dev:zenith` to `bin\dev_registry.json` (same shape as the Dev Console's weapon
  import). `--replace A006` takes over the M4A1 slot model; without `--replace` it is a new slot
  that borrows the template's handling.
- Old models are untouched: without `--dev` the game ignores the dev layer and loads exactly
  what it loaded before. Default weapon models in the game are **not** replaced by this sample.
- The same gun also works through the Dev Console **Import > Weapon** tab: use the generated
  OBJ/GLB, the PNG, template `m4a1` and replace code `A006` (stats stay the template's), or
  import the sample's `sf_a_g_zenith.lma` with `pack_weapon.py` as above.
- **No C++ loader patch is added** (patch range 1140-1179 is untouched): the LMA has the same
  node names, one UV set, one material layer and one mesh node as the shipped guns, and the dev
  layer path is already read by `discover_weapons`.

## 5. Checks done here (Linux, Python 3.12, g++)

- `gen_zenith.py`: runs in ~15 s; LMA written and read back with the Dev Console reader; tri and
  vertex counts match; previews rendered.
- Game loader check: `game/devconsole/tests/lma_check.cpp` compiled with the real
  `Shared/SF/Lma.cpp` from upstream `9c3c278` (`g++ -std=c++23 ...`):
  `sf_a_g_zenith.lma: OK nodes=3 meshes=1 materials=1 verts=8097 tris=4522 motion=0`,
  `material EMFX Default layer sf_a_g_zenith`; also OK on the LMA extracted from the packed dev
  layer.
- `pack_weapon.py`: ran against a synthetic data folder made by `game/devconsole/tests/
  sample_data.py` (template `ak74`, replace `A013`) → 7 files in `x001.sff`, registry entry
  `x:dev:zenith`, gun LMA read by the loader above.
- OBJ/MTL/GLB written (devconsole exporters); not opened in Blender here.
- **Not checked:** not built or run on Windows, not viewed in the D3D11 renderer, not tried with
  the real game data pack (no shipped data here), not opened in Blender. The template `.sfc` eye
  placement and the template hands are reused, so the first-person pose/ADS alignment in the
  real game is unverified — check it on the owner's PC and adjust the `.sfc` or `view_eye` effect
  there if the sight sits off-centre.

## 6. Files that are not committed

The LMA (346 KB), OBJ (873 KB) and GLB (288 KB) are larger than the upload limit used here, so
they are generated by `gen_zenith.py` and not stored in git. The committed sample folder holds
only the previews, `manifest.json`, `README.md` and `.gitignore`; the generator also writes the
texture PNG `sf_a_g_zenith.png` beside them. Run the generator once to get the model files.

## 7. Starter gun pack: modern guns, one per class (patch range 1380-1419)

Six more original guns built by script on the same `gunlib.py` / `render.py` base, next to the
ZENITH sample. All designs, names and markings are made up; no real firearm is copied. Each gun
has 2,500-7,000 tris, beveled parts, clean crease normals, its own generated 512x512 atlas
(polymer, steel wear, wood, camo, rubber, accent) and a `flame` muzzle node on the real muzzle.

| Gun | Class | Tris | Verts | Length | Atlas look | Sample folder | Paired template (replace code) |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| ZENITH AR-9 (existing) | Carbine | 4,522 | 8,097 | 86.8 cm | graphite polymer | `samples/gun_zenith/` | m4a1 (A006) |
| VIPER V9 | SMG | 4,076 | 7,186 | 60.4 cm | graphite-blue polymer, teal accent, suppressed, side-folding stock | `samples/guns_viper/` | mp5 (A004) |
| BREACHER 12 | Pump shotgun | 3,620 | 5,847 | 100.2 cm | wood furniture, gunmetal, brass shells | `samples/guns_breacher/` | m870 (A022) |
| LONGSHOT X7 | Bolt-action sniper | 4,580 | 7,496 | 123.9 cm | olive polymer, steel wear, red accent | `samples/guns_longshot/` | awp (B301) |
| BULWARK MG | LMG | 5,132 | 8,978 | 101.3 cm | desert-tan polymer, steel, brass belt | `samples/guns_bulwark/` | m249 (A031) |
| POCKET-9 | Semi-auto pistol | 2,752 | 5,370 | 19.6 cm | black polymer frame, bright steel slide, red-orange accent | `samples/guns_pocket/` | glock23 (A002) |
| KESTREL BP-5 | Bullpup rifle | 3,122 | 5,967 | 72.8 cm | woodland camo polymer, orange accent | `samples/guns_kestrel/` | aug (A008) |

Files (all new, the ZENITH files and `pack_weapon.py` are unchanged):

- `gen_pack.py` — pack metadata, manifest/preview/sheet writer and the one-command entry point.
- `pack_viper.py`, `pack_breacher.py`, `pack_longshot.py`, `pack_bulwark.py`, `pack_pocket.py`,
  `pack_kestrel.py` — one builder per gun (geometry returning a MeshBuilder, muzzle and eject
  point); `pack_markings.py` holds the shared marking-plate helper.
- `gunpack_lib.py` — class atlases, top-rail helper, preview cameras, captions and size-limited
  RGBA preview PNGs.
- `pack_pack.py` — packs one pack gun into the dev layer (`x/dev/bhw/sf_a_<id>/`) on a template's
  rig/hands/clips/config, same idea as `pack_weapon.py`; no default is replaced without `--replace`.
- `check_pack.py` — validates the pack on a synthetic data folder: `pack_weapon.py` accepts each
  paired template, `pack_pack.py` packs every gun, the LMA is read back from the dev layer, and
  (with `--lma-check`) the game's own `Lma.cpp` loader reads every gun LMA.

### Regenerate all previews and the contact sheet in one command

```powershell
py -3 game\tools\gunmodel\gen_pack.py
```

That writes, for each of the six samples folders `game\devconsole\samples\guns_<id>\`:
`sf_a_g_<id>.lma/.png/.obj/.mtl/.gltf/.glb`, `manifest.json`, `preview_side.png` (1320x380) and
`preview_firstperson.png` (1320x360), plus `game\devconsole\samples\gun_pack_sheet.png` (all 7
guns with names and tri counts, 1320x1026). Previews are rendered in full colour with 2x
supersampling through `gunlib.save_png`; if a PNG is over 88 KB it is re-saved with rounded
channels (`save_png_q`, 7 to 4 bits) or an indexed palette so each preview stays small in git
and under 100 KB (the sheet uses a 256-colour palette, about 66 KB). Use `--only viper` for one
gun, `--no-images` for model files only, `--sheet-only` for just the sheet.

### Put a pack gun in the game

```powershell
# from the repo root, real data folder; no --replace = new dev slot x:dev:<id>, no default touched
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun viper
game\bin\Frontborne.exe --dev

# optional: also test it on its paired slot model (adds the replace code to the dev registry)
py -3 game\tools\gunmodel\pack_pack.py --data C:\path\to\play-soldier-front\data --gun viper --replace A004
```

Template ids are the weapon folder names from `game/service/catalog.py` (`mp5`, `m870`, `awp`,
`m249`, `glock23`, `aug`). Packing works on the real data only on the owner's PC; without
`--dev` the game ignores the dev layer.

### Checks done here (Linux, Python 3.12, g++)

- `py -3 game/tools/gunmodel/gen_pack.py`: builds all six guns, previews and the sheet; every
  tri count is asserted inside 2,500-7,000 and every muzzle node is asserted at the front-most
  point of its mesh.
- `check_pack.py --lma-check <lma_check>` (loader built from OpenSF `9c3c278` `Shared/SF/Lma.cpp`
  as in section 5): `pack_weapon.py` accepted all six templates; `pack_pack.py` packed all six
  guns; the LMAs read back from the dev layer all printed
  `OK nodes=3 meshes=1 materials=1 ... tris=<count> motion=0` with the right material layer.
- **Not checked:** not built or run on Windows, not viewed in the D3D11 renderer, not tried with
  the real data pack (synthetic data only), not opened in Blender. First-person pose, ADS
  alignment and reload clips use the template's `.sfc`/hands and are unverified.

## 8. Put all six pack guns in the real game (patches 2020-2059)

`install_guns.py` writes the six guns as permanent weapon folders into one new archive,
`<data>/weapon/weapon_900.sff`, on the paired templates' rig, hands, clips and config. Patch 2020
adds their rows and stats to `Shared/Game/Rules.cpp`; patches 2021-2023 add their shot cues and
the `MatchAudio` mapping; `game/service/catalog.py` has the six shop entries. See
`game/docs/WEAPONS.md` for the stats table, prices and the install/check commands, and run
`check_guns.py` (installer, archive, Rules patch, catalog, audio) plus `gunpack_selftest.cpp`
(C++ rows and stats).
