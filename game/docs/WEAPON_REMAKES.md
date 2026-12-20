# Weapon remakes: six rebuilt guns with rounded geometry and baked material atlases

This round **replaces** the six rejected remakes from patches 2400-2459. The old box-stack
models are gone from the builders and from the installer output. The six guns are rebuilt from
rounded lofts, extruded side profiles, swept grips and magazines, tapered tubes and real rail
geometry, with new 1024 x 1024 atlases and studio renders. They still install as **one archive**,
`<data>/weapon/weapon_901.sff`, overriding only the shipped gun mesh. The existing rigs, hands,
clips, `.sfc` view files, hit rules, stats, shop rows and audio are not copied or changed.

Patch range **2460-2499** is owned by this work. No C++ file, no protocol, no renderer mode, no
pack gun (`weapon_900.sff`) and no shipped data file is touched.

## The six guns

| Gun | Code | Row id | Model folder | Length | Triangles | Vertices | Part meshes | Atlas |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| AK-74 | A013 | 0 | `bhw/sf_a_ak74` | 94.3 cm | 12,374 | 16,680 | 10 | 1024 PNG, 540 KiB |
| M4A1 | A006 | 10 | `bhw/sf_a_m4a1` | 84.3 cm | 18,100 | 28,178 | 10 | 1024 PNG, 442 KiB |
| MP5 | A004 | 20 | `bhw/sf_a_mp5` | 68.0 cm | 13,166 | 18,340 | 10 | 1024 PNG, 432 KiB |
| AWP | B301 | 28 | `bhw/sf_a_awp` | 117.1 cm | 16,584 | 20,610 | 10 | 1024 PNG, 461 KiB |
| Remington M870 | A022 | 47 | `bhw/sf_a_m870` | 97.9 cm | 10,724 | 13,267 | 10 | 1024 PNG, 513 KiB |
| Glock 23 | A002 | 41 | `bhw/sf_a_glock23` | 18.7 cm | 8,356 | 12,774 | 8 | 1024 PNG, 425 KiB |

Every gun is inside the 8,000-20,000 triangle budget. Total archive: **7,796,161 bytes (7.43 MB)**,
12 files (six LMAs + six PNG atlases). The old rejected files are not kept anywhere in the tree.

Scale stays at **2.33 mm per native unit** (0.233 cm per unit, the same as `gunlib.py` and the
shipped weapons). The declared lengths are kept within 1.5 mm (see table). Axes are **+X forward
(muzzle forward), +Y up, +Z right of the shooter**, bore axis at y = 0, z = 0. The Glock 23 points
forward with its muzzle at +X like every other gun.

### What changed after the rejection

The rejected models were stacked beveled boxes with flat colour fills. This round changes the
method, not just the colours:

1. **Rounded geometry instead of boxes.** `remake_lib.py` now has `add_loft_x()` (rounded
   rectangle cross-sections lofted along X), `add_tube_x()` (tapered elliptical tubes),
   `add_sweep_xy()` (rounded cross-section on a curved path), `add_extrude()` (drawn side profile
   extruded across Z with an inset bevel), `add_loft_z()`, `add_ellipsoid()` and `add_torus()`.
   The main shapes are no longer boxes:
   * **AK-74:** domed dust cover loft, drop walnut stock loft with toe swell, walnut handguards
     with palm swell, raked swept grip, curved plum magazine, gas tube, angled gas block and the
     75 mm AK-74 muzzle brake with ports and crown.
   * **M4A1:** rounded upper/lower receivers, quad-rail handguard with vent cuts, A-frame front
     sight, aperture rear sight, birdcage flash hider, curved STANAG magazine, telescoping stock
     on a buffer tube with castle nut and rubber butt pad.
   * **MP5:** slim rounded receiver, cocking tube with left-side handle, wide polymer fore-end
     with finger grooves, gently curved 9 mm magazine, twin-strut retractable stock, rotary drum
     rear sight and hooded front ring.
   * **AWP:** olive thumbhole chassis with open gap, cheek rest and butt spacers, heavy barrel
     with muzzle brake and fluting, bolt handle and round knob on the right, 5-round box
     magazine, top rail, scope on rings at y = 62 with dark **GLASS** objective and ocular lenses,
     plus backup iron sights.
   * **Remington M870:** rounded receiver, long barrel with ventilated rib, tubular magazine with
     cap and clamp, ribbed corncob walnut pump fore-end, walnut stock with comb and wrist, rubber
     recoil pad, ghost ring and brass bead.
   * **Glock 23:** points forward (+X), rounded slide loft with nose taper and angled serrations,
     polymer frame and dust cover, raked swept grip with finger grooves and stipple, squared
     trigger guard, curved trigger with blade safety, accessory rail, 3-dot sights, visible
     barrel hood/crown and ejection port on the right.
2. **Parts that join.** Receiver, trunnion, barrel nut, handguard, stock, grip, magazine, bolt,
   trigger group, sights and rail overlap or butt into their neighbours. The AK now has a
   barrel-nut collar and upper handguard retainer closing the receiver/handguard joint.
3. **Material atlases, not flat fills.** The 1024 x 1024 atlas has separate bands for polymer
   (grain, mould texture, stipple option, wear, grime), gunmetal (coarse tone drift, brushed
   streaks, machined lines, sparse scratches, bright wear, dark recess dirt), dark steel, walnut
   (multi-frequency grain, pores, oiled patches), rubber (stipple), glass (dark blue reflection
   streaks), accent (painted metal with wear) and an engraved marking band. Markings are larger
   and include model name, calibre, serial, warning line, fire-mode selector plate and proof
   mark. Decal quads are placed on the receiver, magazine and stock as readable plates.
4. **Studio renderer.** `remake_render.py` replaces the old preview path. It has a right-handed
   camera, warm key + cool fill + rim light, per-pixel Blinn-Phong specular highlights (strong on
   steel/glass, weak on polymer/wood/rubber), smooth normal interpolation, 2x supersampling and
   a vignette. `render_remakes.py` now produces six images per gun and two contact sheets.
5. **Checks strengthened.** `check_remakes.py` now checks facing/orientation, sight height, the
   part-placement direction, atlas colour variation and the new preview set, in addition to the
   old install/override, triangle, muzzle, length, UV, normal and loader checks.

### Parts and sockets

Each named part is a separate LMA mesh bound to node 0 (`SF_B_root`):

* long guns: `body`, `rail`, `barrel`, `handguard`, `stock`, `grip`, `trigger`, `magazine`,
  `bolt`, `sights`;
* Glock 23: `body`, `rail`, `barrel`, `grip`, `trigger`, `magazine`, `bolt`, `sights`;
* AWP: scope tube, rings, turrets and both GLASS lenses are in the `sights` part together with
  the backup irons, so the part list stays the same.

Nodes are still `SF_B_root` (root; engine `grip` socket), `flame` (muzzle on the bore axis at the
front-most point) and `cartridge` (ejection port on the +Z right side). Material is
`EMFX Default`; texture layer is `sf_a_g_<id>_hi`; one mesh node; no skin.

Sight line heights above the bore (unchanged from the shipped scale):

| Gun | Sight height | Rear -> front sight |
| --- | ---: | --- |
| AK-74 | 64 mm | notch leaf x ~81 -> hooded post x ~462 |
| M4A1 | 68 mm | aperture x ~-92 -> A-frame post x ~373 |
| MP5 | 54 mm | rotary drum x ~-88 -> hooded ring/post x ~311 |
| AWP | 62 mm | scope ocular/rear backup -> objective/front post on y = 62 |
| Remington M870 | 48 mm | ghost ring x ~-122 -> brass bead x ~488 |
| Glock 23 | 24 mm | 3-dot rear x ~-76 -> front post x ~84 |

## Renders in the repo

All PNGs are committed under **`game/docs/previews/remakes/`** (38 files, about 1.5 MB). For each
gun `<id>` in `ak74`, `m4a1`, `mp5`, `awp`, `m870`, `glock23`:

* `<id>_side.png` - clean right-side profile, muzzle right (960 x 640)
* `<id>_three_quarter.png` - front-right three-quarter (960 x 640)
* `<id>_rear_three_quarter.png` - rear-right three-quarter (960 x 640)
* `<id>_first_person.png` - camera on the iron-sight line behind the gun; crosshair on the sight
  line at screen centre (960 x 640)
* `<id>_receiver.png` - receiver / action close-up (960 x 640)
* `<id>_compare.png` - same-scale side-by-side: old low-poly stand-in on the left, new remake on
  the right (1528 x 620)

Plus `all_six_sheet.png` (3 x 2 side contact sheet, 1426 x 648) and
`all_six_compare_sheet.png` (3 x 2 comparison sheet, 2848 x 648).

There is no shipped game data pack in this workspace. The left panel is a clearly labelled
**shipped-style low-poly box stand-in** built by `remake_render.old_proxy()` (the closest old
model render in the repo is the ZENITH sample stand-in). It is not a capture of the real shipped
models. Both panels in each comparison use the same camera and scale.

## Commands

```powershell
py -3 game\tools\gunremake\gen_remakes.py            # build LMA + atlas + manifest into out/
py -3 game\tools\gunremake\render_remakes.py         # refresh all previews and contact sheets
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\play-soldier-front\data
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\play-soldier-front\data --check
py -3 game\tools\gunremake\install_remakes.py --data C:\path\to\play-soldier-front\data --uninstall
py -3 game\tools\gunremake\check_remakes.py --lma-check C:\path\to\lma_check.exe
```

The installer builds missing models first, then writes/keeps one file, `weapon_901.sff`. It is
idempotent; `--check` validates the override. Uninstall is deleting that one archive. The loader
override mechanism is unchanged: `Data.cpp` opens the highest patch-number archive first, so
`weapon_901.sff` wins for `bhw/sf_a_<id>/sf_a_g_<id>.lma`, while rig, hands, clips, `.sfc` and
`.sfm` still resolve from the shipped archive. The atlas uses a new stem `sf_a_g_<id>_hi`, so it
never replaces a shipped texture.

## Checks done here (Linux, Python 3.12, g++ 13.3)

* `python3 game/tools/gunremake/check_remakes.py --lma-check /tmp/lma_check`: **369 checks, 0
  failures**. It covers the synthetic shipped folders, idempotent install, only
  `weapon/weapon_901.sff` added, DataIndex/weapon_sets override while rig/hands/clips/config stay
  on `weapon_001.sff`, node/socket/material/layer checks, part meshes, triangle range, normals,
  UVs, length, muzzle, ejection side, facing/orientation, grip/stock placement, rear/front sight
  crossing and front-ahead-of-rear, manifest sight height, atlas colour variation, uninstall and
  reinstall, the game's own `Shared/SF/Lma.cpp` loader (`lma_check`) for all six LMAs, and the
  preview/contact-sheet files.
* `lma_check` was built from pinned upstream `9c3c278` with the command in
  `game/devconsole/tests/lma_check.cpp` docs and printed `OK nodes=3 meshes=10` (8 for Glock),
  `materials=1`, the right layer for every gun.
* Fresh apply: see the result paragraph below.
* Renders were inspected during development: every gun was viewed from the side, front-right,
  rear-right, first-person and receiver close-up, and the old/new comparison sheets were checked
  at the same scale.

### Fresh apply

A fresh `git clone --depth 1` of `main` (commit `081a96f`) was prepared with the pinned OpenSF
upstream (`9c3c278dea08123c8a09a86f727b7e836c855f57`) and the same copies `Get-Source.ps1` makes
(252 upstream files copied; `vendor/` and `Client/Content/fidelity` moved; `fork/home/Home.cpp.*`
joined, `fork/devcontent/*` into `Shared/Game`, `fork/online/*` into shared/client paths,
`Servers.cpp` and `Transitions.cpp` written), then `python3 game/fork/Apply-Fork.py <repo>/game`
was run. **Result: exit 0, "Fork applied (492 files written)".** In that fresh tree
`gen_remakes.py` exited 0 with the same six models, and `check_remakes.py --lma-check /tmp/lma_check`
reported **369 checks, 0 failures** (archive 7,796,161 bytes, 12 files, sha256 48c358678f6c24d3).

## Still not verified / what to confirm on Windows

* **No Windows build and no run in the game in this environment.** No shipped data pack is here.
  The synthetic test proves file layout, override order, format validity and the checks; it does
  not prove how the real shipped folders or `.sfc` view files behave.
* **In-game first-person pose, hand placement, ADS alignment and reload/fire clips are not
  verified.** The renderer's first-person image puts the camera on the model's sight line, not on
  the game camera; the game still uses the shipped `.sfc` and hands. Check on Windows that the
  iron sights sit centred and at the right height, that the hands do not clip through the new
  shapes (especially the wider handguards, AWP thumbhole and Glock slide), and adjust the
  `.sfc`/view placement if needed.
* **Real shipped gun LMAs, rig bone lists and socket positions were not read** (no data pack
  here). The remake uses the documented node names and puts `flame` and `cartridge` at its own
  geometry. If a shipped gun animates a separate magazine or bolt bone, the parts are rigid on
  `SF_B_root` and will not follow it.
* **Old-model comparison is a stand-in**, not the real shipped art; compare the remake against
  the real guns on Windows.
* **Performance was not measured in a live match.** Budget per gun is 8.4k-18.1k triangles, one
  1024 atlas, no extra draw passes and no skinning; nothing else in the scene changed.
