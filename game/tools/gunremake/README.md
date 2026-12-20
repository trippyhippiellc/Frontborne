# Weapon remakes: six rebuilt guns with rounded geometry and baked atlases

Six rebuilt models of the original Frontborne / Soldier Front guns, in the game's LMA format with
1024 x 1024 PNG atlases. They install as one extra archive, `<data>/weapon/weapon_901.sff`, which
overrides only the shipped gun mesh. Rigs, hands, clips, `.sfc` config, hit rules and shop rows are
unchanged. This replaces the rejected box-stack remakes from patches 2400-2459.

| Gun | Code | Id | Folder | Length | Tris | Verts | Parts |
| --- | --- | ---: | --- | ---: | ---: | ---: | --- |
| AK-74 | A013 | 0 | `bhw/sf_a_ak74` | 94.3 cm | 12,374 | 16,680 | 10 |
| M4A1 | A006 | 10 | `bhw/sf_a_m4a1` | 84.3 cm | 18,100 | 28,178 | 10 |
| MP5 | A004 | 20 | `bhw/sf_a_mp5` | 68.0 cm | 13,166 | 18,340 | 10 |
| AWP | B301 | 28 | `bhw/sf_a_awp` | 117.1 cm | 16,584 | 20,610 | 10 |
| Remington M870 | A022 | 47 | `bhw/sf_a_m870` | 97.9 cm | 10,724 | 13,267 | 10 |
| Glock 23 | A002 | 41 | `bhw/sf_a_glock23` | 18.7 cm | 8,356 | 12,774 | 8 |

Axes: **+X forward (muzzle forward), +Y up, +Z right**. Scale: 2.33 mm per native unit
(0.233 cm per unit). Triangle budget: 8,000-20,000 per gun. No old box-stack files remain.

## Files

| File | What it does |
| --- | --- |
| `remake_lib.py` | rounded geometry primitives (`add_loft_x`, `add_extrude`, `add_sweep_xy`, `add_tube_x`, `add_cyl`, `add_ellipsoid`, `add_torus`, `add_rail`), crease-angle smoothing, atlas UVs, 1024 atlas generator (polymer, gunmetal, dark, walnut, rubber, glass, accent, markings), LMA writer |
| `remake_parts.py` | curved magazine, sling loop/ring, side pin and lever helpers built on the new primitives |
| `gun_ak74.py`, `gun_m4a1.py`, `gun_mp5.py`, `gun_awp.py`, `gun_m870.py`, `gun_glock23.py` | one builder per gun: shape, colours, decals |
| `remake_guns.py` | registry: length, sight height, receiver close-up centre, first-person eye position, atlas config, expected parts, triangle budget, `build_gun(id)` |
| `gen_remakes.py` | builds `out/<id>/sf_a_g_<id>.lma`, `sf_a_g_<id>_hi.png`, `manifest.json`; asserts triangle range, length, facing, muzzle and sight height |
| `remake_render.py` | studio software renderer: three lights, per-pixel specular, smooth normals, 2x supersampling, old low-poly proxy for the comparison sheets |
| `render_remakes.py` | writes `<id>_{side,three_quarter,rear_three_quarter,first_person,receiver,compare}.png` and the two all-six sheets into `game/docs/previews/remakes/` |
| `install_remakes.py` | writes/checks/uninstalls `<data>/weapon/weapon_901.sff` |
| `check_remakes.py` | end-to-end self-test on a synthetic data folder, plus preview and `lma_check` checks |

Python 3 standard library only. `out/` is a build folder and is not committed; the installer
builds missing guns itself.

## Commands

From the repo root (or `game\` on Windows with `py -3`):

```powershell
py -3 game\tools\gunremake\gen_remakes.py
py -3 game\tools\gunremake\render_remakes.py
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\data
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\data --check
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\data --uninstall
py -3 game\tools\gunremake\check_remakes.py --lma-check C:\path\to\lma_check.exe
```

`--data` accepts the data folder, `bin`, the game root or `play-soldier-front`. Uninstall deletes
that one file. No shipped archive or `weapon_900.sff` is edited.

## How the override works

Same mechanism as before, checked in pinned upstream `9c3c278`: `Shared/SF/Data.cpp` indexes a
pack's `.sff` archives highest patch number first, so `weapon_901.sff` wins for
`bhw/sf_a_<id>/sf_a_g_<id>.lma`. The atlas uses the new stem `sf_a_g_<id>_hi`, resolved by
`Materials::index_for()` as `folder/<layer>.png`. Everything else (rig, hands, clips, `.sfc`,
`.sfm`) still comes from the shipped archive. Nodes are `SF_B_root`, `flame` and `cartridge`;
material `EMFX Default`; one mesh per named part on node 0; rigid, no skin.

## Checks and renders

`check_remakes.py` builds synthetic shipped folders, installs twice, checks idempotence, no
shipped file changes, DataIndex/weapon_sets resolution, nodes/material/layer/part meshes,
triangle range, normals, UVs, length, muzzle, ejection side, facing/orientation, grip/stock
placement, rear/front sight crossing and front-ahead-of-rear, manifest sight height, atlas
colour variation, uninstall/reinstall, committed previews and (with `--lma-check`) the game's own
`Lma.cpp` loader. Results are in `game/docs/WEAPON_REMAKES.md`.

Previews are committed in `game/docs/previews/remakes/` (38 PNGs, about 1.5 MB). There is no
shipped data pack in this workspace; the left panel of each `<id>_compare.png` is a labelled
shipped-style low-poly box stand-in, not the real shipped art.

## Not checked

* No Windows build and no game run; no shipped data pack here. Real shipped folders, `.sfc` view
  placement, hand alignment, ADS centring, reload/fire clips and live performance are unverified.
* The models are rigid on `SF_B_root`; if a shipped gun animates a separate magazine/bolt bone,
  those parts will not follow it.
* Old/new comparison uses a stand-in, not the real shipped gun art.
