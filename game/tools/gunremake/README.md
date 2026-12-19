# Weapon remakes: high-detail models for the six most-used original guns

Procedural high-detail remakes of the six original Frontborne / Soldier Front weapons, written
in the game's own LMA format with 1024 x 1024 PNG atlases.  They drop into the existing rigs,
clips, configs, hit rules and shop unchanged: the installer writes one extra archive,
`<data>/weapon/weapon_901.sff`, that overrides the shipped gun mesh and adds its own texture.

| Gun | Code | Id | Folder | Length | Tris | Verts | Parts (LMA meshes) |
| --- | --- | ---: | --- | ---: | ---: | ---: | --- |
| AK-74 | A013 | 0 | `bhw/sf_a_ak74` | 94.4 cm | 10,714 | 19,730 | 10 |
| M4A1 | A006 | 10 | `bhw/sf_a_m4a1` | 84.1 cm | 11,370 | 21,324 | 10 |
| MP5 | A004 | 20 | `bhw/sf_a_mp5` | 68.1 cm | 8,804 | 15,690 | 10 |
| AWP | B301 | 28 | `bhw/sf_a_awp` | 117.0 cm | 8,632 | 15,651 | 10 |
| Remington M870 | A022 | 47 | `bhw/sf_a_m870` | 97.9 cm | 8,806 | 15,519 | 9 |
| Glock 23 | A002 | 41 | `bhw/sf_a_glock23` | 18.6 cm | 8,282 | 16,705 | 8 |

Why these six: they are the class staples of the original roster (`Shared/Game/Rules.cpp`
`kRows[]`) and include the free starter kit (M4A1 A006, Glock 23 A002); AK-74, M4A1, MP5, AWP
and M870 are the first gun of their class in the roster and the ones players see most.

## Files

| File | What it does |
| --- | --- |
| `remake_lib.py` | mesh builder (named parts, beveled boxes/cylinders/lofts, crease normals, atlas UVs), 1024 atlas generator (polymer grain, brushed steel wear, wood, accent, markings), LMA writer |
| `remake_parts.py` | shared detail helpers: curved magazine, sling loop, side pins |
| `gun_ak74.py`, `gun_m4a1.py`, `gun_mp5.py`, `gun_awp.py`, `gun_m870.py`, `gun_glock23.py` | the six builders, one module per gun (geometry, colours, markings) |
| `remake_guns.py` | registry: metadata (length, sight height, colours, expected parts), triangle budget, `build_gun(id)` |
| `gen_remakes.py` | builds `<out>/<id>/sf_a_g_<id>.lma`, `sf_a_g_<id>_hi.png` and `manifest.json` (checks tri range 8,000-20,000, muzzle node, length) |
| `render_remakes.py` | renders side, three-quarter and first-person views with `game/devconsole/sfrender.py` into `game/docs/previews/remakes/` (800 x 600 indexed PNGs + `all_six_sheet.png`) |
| `install_remakes.py` | writes `<data>/weapon/weapon_901.sff`; `--check`; `--uninstall` |
| `check_remakes.py` | self-test on a synthetic data folder (see below) |

Python 3 standard library only.  The LMA, archive and PNG bytes are written through
`game/devconsole/sfcore.py`, the same code the Dev Console uses.  `out/` is a build folder and
is not committed: the installer generates any missing gun files itself.

## Commands

From the repo root (or `game\` on Windows with `py -3`):

```powershell
py -3 game\tools\gunremake\gen_remakes.py                         # build all six (about 35 s)
py -3 game\tools\gunremake\render_remakes.py                      # refresh the previews (about 15 s)
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\data
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\data --check
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\data --uninstall
py -3 game\tools\gunremake\check_remakes.py [--lma-check /path/to/lma_check]
```

`--data` accepts the data folder, `bin`, the game root or `play-soldier-front`.  Uninstall is
just deleting `<data>\weapon\weapon_901.sff` (`--uninstall` does that).  No shipped file and no
other archive (including the pack guns' `weapon_900.sff`) is edited.

## How the override works (no loader or protocol change)

Checked in upstream OpenSF `9c3c278`:

* `Shared/SF/Data.cpp` `archives_in()` sorts a pack folder's `.sff` files by patch number,
  highest first, and `AssetLibrary::open()` indexes archives in that order; `index_all()` keeps
  the first archive that holds a key.  `weapon_901.sff` is higher than every shipped weapon
  archive, so its `bhw/sf_a_<id>/sf_a_g_<id>.lma` wins over the shipped gun mesh.
* The material layer is a new stem, `sf_a_g_<id>_hi`.  `Materials::index_for()` in
  `Shared/SF/Model.cpp` looks for `folder/<layer>` + `.dds/.tga/.jpg/.png/.bmp`, so it finds
  `bhw/sf_a_<id>/sf_a_g_<id>_hi.png` in the same folder.  The shipped texture is not replaced
  or removed.
* The archive holds only the gun mesh and its atlas.  The rig, first-person hands, clips,
  `.sfc` view config and `.sfm` manifest are not in it, so `discover_weapons()` still picks them
  up from the shipped folders in the lower archives: same bones, clips and held position.
* Nodes and sockets are the same as the shipped guns and the existing samples: `SF_B_root` (the
  root, also the engine's `grip` socket), `flame` (muzzle) and `cartridge` (ejection port);
  `Model.cpp` `load_weapon()` collects those socket names.  Each named part (body, barrel,
  stock, grip, handguard, magazine, bolt, trigger, sights, rail) is a separate LMA mesh bound
  to `SF_B_root`; no skin weights are used (the gun is rigid, like the shipped models and the
  ZENITH sample).
* Scale: 2.33 mm per native unit, like `gunlib.py` (0.233 cm per unit), so the gun length in
  the game equals its real length (AK-74 94.4 cm, M4A1 84.1 cm, MP5 68.1 cm, AWP 117.0 cm,
  M870 97.9 cm, Glock 23 18.6 cm).
* Every gun has an optic-ready top picatinny rail below the iron-sight line and iron sights
  built on one height (`sight_y`: 64 / 68 / 54 / 62 / 48 / 24 mm above the bore).  The front
  post or bead and the rear notch, aperture or ghost ring both cross that line.

## Checks

`check_remakes.py` builds a synthetic data folder (`devconsole/tests/sample_data.py`) with old
"shipped" folders for the six ids in `weapon_001.sff`, installs twice, and verifies: idempotent
archive, no shipped file changed, `install_remakes.check`, `DataIndex`/`weapon_sets` sees the
six folders with the gun mesh resolving to `weapon_901.sff` and rig/hands/clips/config/manifest
still resolving to `weapon_001.sff`, LMA validity, node/socket names and positions, part mesh
count, triangle range, normals, UVs, sight-line crossing, 1024 PNG, uninstall/reinstall, the
previews in game/docs/previews/remakes/ (when that folder is present), and (with `--lma-check`)
the game's own `Shared/SF/Lma.cpp` loader.

Results on Linux (Python 3.12, g++ 13.3) are in `game/docs/WEAPON_REMAKES.md`.

## Not checked

* No Windows build and no run in the game; no shipped data pack in this workspace.  The real
  shipped folders, their `.sfc` view config, the exact bone lists in the shipped rigs and the
  clips were not read here.  The socket names come from the loader and the existing docs; the
  `flame` and `cartridge` positions are computed from each remake's own geometry.  Magazine,
  bolt and charging handle are separate meshes on `SF_B_root`, not animated bones: if a shipped
  gun had extra part bones driven by reload/fire clips, those parts will not follow them.
* First-person pose, hand placement, ADS/sight alignment in the live camera and clipping against
  the hands are unverified.  The previews are software renders (`sfrender.py`) of the model and
  atlas only; they show shape and texture, not the gun in a match.  The first-person preview
  puts the camera on the sight line (y = `sight_y`, z = 0) so the line is at screen centre; the
  game's own view placement still comes from the shipped `.sfc`.
* Perf was not measured in game.  Budgets are modest (8.3k-11.4k tris, one 1024 atlas per gun,
  about 6.8 MB total), and a gun is drawn once in 1P or once per visible player in 3P.
