# Weapon remakes: high-detail models for the six most-used original guns

Six original weapons rebuilt as high-detail procedural models in the game's own LMA format,
with their own 1024 x 1024 PNG atlases, installed by one script into one extra archive that
overrides the shipped gun mesh.  The existing rigs, first-person hands, clips, `.sfc` view
config, hit rules, stats, prices, shop entries and audio are unchanged.  No C++ file, no
protocol, no renderer mode and no pack gun (2020-2023, `weapon_900.sff`) was touched: there are
no new patches in the 2300-2339 range because the loader already supports this override.

## The six guns

Picked from `Shared/Game/Rules.cpp` `kRows[]` (upstream base `9c3c278`, the same rows as
`game/service/catalog.py`): the class staples of the original roster, including the free
starter kit (M4A1 A006, Glock 23 A002).

| Gun | Code | Row id | Model folder | In-game length | Triangles | Vertices | Part meshes | Atlas |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| AK-74 | A013 | 0 | `bhw/sf_a_ak74` | 94.4 cm | 10,714 | 19,730 | 10 | 1024 PNG, 511 KiB |
| M4A1 | A006 | 10 | `bhw/sf_a_m4a1` | 84.1 cm | 11,370 | 21,324 | 10 | 1024 PNG, 404 KiB |
| MP5 | A004 | 20 | `bhw/sf_a_mp5` | 68.1 cm | 8,804 | 15,690 | 10 | 1024 PNG, 398 KiB |
| AWP | B301 | 28 | `bhw/sf_a_awp` | 117.0 cm | 8,632 | 15,651 | 10 | 1024 PNG, 439 KiB |
| Remington M870 | A022 | 47 | `bhw/sf_a_m870` | 97.9 cm | 8,806 | 15,519 | 9 | 1024 PNG, 485 KiB |
| Glock 23 | A002 | 41 | `bhw/sf_a_glock23` | 18.6 cm | 8,282 | 16,705 | 8 | 1024 PNG, 404 KiB |

Total added data: 6.83 MB in the archive (12 files: six LMAs + six PNGs).  The shipped
originals are very low poly (the ZENITH sample compares against a 160-triangle old stand-in);
every remake is inside the asked 8,000-20,000 triangles.

### What each remake has

* Real proportions and length (2.33 mm per native unit, the same scale `gunlib.py` uses), e.g.
  AK-74 943.9 mm, M4A1 841.5 mm, MP5 681.1 mm, AWP 1170.5 mm, M870 979.1 mm, Glock 23 186.2 mm.
* One LMA mesh per named part, all bound to `SF_B_root`:
  - every gun: `body`, `barrel`, `bolt` (bolt carrier / slide / breech bolt and its handle),
    `trigger`, `magazine`, `sights`, `rail`;
  - long guns: `stock`, `grip` (AK, M4, MP5, AWP), `handguard` (AK, M4, MP5, AWP, M870);
  - Glock 23: `grip` (no stock or handguard).  The M870 magazine part is the tubular magazine;
    its wood pump fore-end is `handguard`.
* An optic-ready top picatinny rail below the iron-sight line (AK: dust cover rail; M4: flat-top
  and quad rail; MP5: receiver top, fore-end bottom and side rails; AWP: action rail; M870:
  receiver rail; Glock 23: compact slide-top rail) and extra accessory rails where they fit.
* A working iron-sight line at one height per gun, with front and rear geometry on the bore
  axis crossing it: AK-74 64 mm, M4A1 68 mm, MP5 54 mm (hooded front ring, rotary rear drum),
  AWP 62 mm (back-up aperture and hooded post; the 12x scope is the game's overlay, not model
  geometry), M870 48 mm (ghost ring and brass bead), Glock 23 24 mm (3-dot).
* Texture: a 1024 x 1024 opaque PNG per gun: dark gunmetal with brushed streaks, machined
  bands, scratches and bright edge wear; polymer with grain, mould texture and wear patches;
  walnut wood grain for the AK-74 and M870 furniture; an accent band; and marking plates
  (name, calibre, "FRONTBORNE REMAKE", serial) placed as decal quads on flat faces.
* Same attachment points as the shipped guns / existing samples: nodes `SF_B_root` (root; the
  engine's `grip` socket), `flame` (at the muzzle on the bore axis, the front-most point of the
  mesh) and `cartridge` (ejection port, right side).  Material `EMFX Default`, texture layer
  `sf_a_g_<id>_hi`, one mesh node, no skin (rigid gun).
* No shipped clip, rig, hand, `.sfc` or `.sfm` is copied or changed: the new archive has only
  the gun mesh and its atlas, so those files still load from the shipped folders.

## Install, check, uninstall

```powershell
# from the repo root; --data also takes bin, the game root or play-soldier-front
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\play-soldier-front\data
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\play-soldier-front\data --check
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\play-soldier-front\data --uninstall
```

The installer builds missing models first (`gen_remakes.py`, about 35 s), then writes
`<data>\weapon\weapon_901.sff`.  It is idempotent (same bytes, write skipped), `--check` proves
the override through `DataIndex`/`weapon_sets`, and uninstall is deleting that one file.

Why it overrides without editing shipped files: `Shared/SF/Data.cpp` opens a pack's `.sff`
archives highest patch number first, and `AssetLibrary::index_all()` keeps the first archive
for each key.  `weapon_901.sff` carries the same folder and gun-file names as the shipped guns
(`bhw/sf_a_<id>/sf_a_g_<id>.lma`), so that key resolves to the remake.  Its texture layer
`sf_a_g_<id>_hi` is a new stem found by `folder/<layer>.png` in `Materials::index_for()`.

Regenerate models / previews:

```powershell
py -3 game\tools\gunremake\gen_remakes.py
py -3 game\tools\gunremake\render_remakes.py
```

## Renders

`render_remakes.py` writes them to `game/docs/previews/remakes/` (800 x 600, small indexed
PNGs, 444 KiB for all 19 files):

* `<id>_side.png` - right side profile (ejection port side, muzzle right, decals readable);
* `<id>_three_quarter.png` - front-right three-quarter view;
* `<id>_first_person.png` - first-person aim view: the camera sits on the sight line
  (y = `sight_y`, z = 0) behind the gun and looks forward along it, so the sight line is at the
  screen centre (orange crosshair marks the centre);
* `all_six_sheet.png` - 3 x 2 contact sheet of the six side views.

They come from `game/devconsole/sfrender.py` reading the real LMA bytes and the atlas PNG
through `TextureSet`.  `sfrender`'s camera basis is left-handed, so the frames are mirrored
left-right after rasterising; the caption is drawn afterwards.

## Checks done here (Linux, Python 3.12, g++ 13.3)

* `python3 game/tools/gunremake/check_remakes.py --lma-check /tmp/lma_check`: **255 checks,
  0 failures**.  Covers: synthetic shipped folders for the six ids; install twice byte-identical
  and write skipped; only `weapon/weapon_901.sff` added and no shipped file changed; all six
  folders found by `DataIndex`/`weapon_sets` with the gun mesh resolving to `weapon_901.sff`
  while rig, hands, config, manifest and clips still resolve to the shipped `weapon_001.sff`;
  LMA parses with nodes `SF_B_root`/`flame`/`cartridge`, material `EMFX Default`, layer
  `sf_a_g_<id>_hi`, one part mesh per part on node 0; 8,000-20,000 triangles; unit normals; UVs
  in range; `flame` at the front-most point on the bore axis; `cartridge` inside the right
  side; front and rear sight geometry crossing `sight_y`; 1024 x 1024 PNG; total payload under
  40 MB; uninstall removes the archive, leaves shipped data byte-identical and makes `--check`
  fail; reinstall gives the same bytes; the previews in `game/docs/previews/remakes/` exist and
  decode (this check is skipped when the folder is not present); and
  `lma_check` (the game's own `Shared/SF/Lma.cpp` from upstream `9c3c278`) prints
  `OK nodes=3 meshes=10 materials=1 ... motion=0` with the right layer for all six LMAs.
* `lma_check` was built from the pinned upstream source with
  `g++ -std=c++23 -I Shared -I Shared/Engine -I vendor -I vendor/SFSDK/include
  game/devconsole/tests/lma_check.cpp Shared/SF/Lma.cpp Shared/Engine/Core/Strings.cpp`.
* Fresh apply: a fresh `git clone --depth 1` of `main` was set up the way `Get-Source.ps1` does
  (upstream `9c3c278` files copied in, `fork/home`, `fork/online` and `fork/devcontent`
  assembled the same way) and `python3 fork/Apply-Fork.py <game>` exited 0 with
  "Fork applied (452 files written)".  In that fresh tree `gen_remakes.py` rebuilt all six guns
  with the same numbers as the table above, and `check_remakes.py --lma-check /tmp/lma_check`
  passed **200 checks, 0 failures**.  Those 55 fewer checks are the preview checks, which skip
  because the 19 preview PNGs are not in the git tree (they are 444 KiB of binary files kept
  in the build workspace); run `render_remakes.py` in the fresh tree to create them, then the
  full check gives 255 checks.

## Not verified / risks

* No Windows build and no run in the game here; no shipped data pack is present in this
  workspace.  The synthetic test proves the file layout, the override order and the checks, not
  the real shipped folders or the real `.sfc`.
* The real shipped gun LMAs, their exact node names and socket coordinates, and the bone lists
  of the shipped rigs/clips were not read.  The remakes use the documented names (`SF_B_root`,
  `flame`, `cartridge`; `grip` is derived from the root node by `load_weapon`).  `flame` is at
  each remake's muzzle and `cartridge` at its ejection port, so shell casings and muzzle flash
  start from the new geometry.  If a shipped gun carried extra gun bones (for example a moving
  magazine or bolt bone), the remake's parts are rigid on `SF_B_root` and would not follow
  them.
* In-game sight alignment, first-person pose, hand placement, ADS centring and reload/fire
  clips are not verified: the view placement still comes from the shipped `.sfc` and the shipped
  hands.  The first-person previews only show the model with the camera on the sight line.
* Perf in a live match was not measured.  Budget per gun: 8.3k-11.4k triangles, one 1024 atlas,
  about 1.1-1.4 MB of video-independent data; nothing else in the scene changes.
