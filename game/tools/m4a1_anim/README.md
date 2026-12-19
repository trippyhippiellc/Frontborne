# M4A1 first-person animation set

This folder owns the M4A1 first-person clips, the first-person presentation notes and the
override installer. It contains no engine C++ changes, no gun geometry and no textures.

## Engine facts (main, `Shared/SF/Model.cpp`, `Game/World/GameWorld.cpp`, `Game/WeaponMotion.hpp`)

- A first-person weapon is assembled from `bhw/sf_a_m4a1/`: rig `sf_a_b_m4a1`, hands
  `sf_a_hand_m4a1`, gun `sf_a_g_m4a1`, clips `sf_a_m_m4a1_<action>`, `.sfc` view eye and `.sfm`
  clip speeds. Nodes are collected by name, first file wins; clip tracks for unknown names are
  added as extra bones.
- `pose_view_model()` plays only: `idle` (loop), `move_start` -> `move` (loop) when running
  fast on the ground, `move_end` -> `idle` on stop, `draw` (one shot), `shoot` (one shot,
  restarted on fire), `reload` (one shot). `reload_01` and `wdraw` are discovered but never
  played. The engine has no sprint, ADS or unequip action clip.
- Procedural handling motion (`WeaponMotion.hpp`) adds breathing, bob, draw raise, recoil
  kick and the reload hold. The reload hold is pitch -20, yaw +13, roll +10, offset
  (-2.4, -5.4, -2.0) cm about pivot (0, -6, 38) cm.
- View eye comes from the `.sfc` place (`eye = -place` in raw units). View-model FOV is 56
  degrees at hip, blending to the world lens on ADS. ADS shifts the view model in camera axes
  so the `flame` (muzzle) socket lands at screen centre, +8 cm forward.
- Muzzle flash and cases use the `flame` and `cartridge` sockets after ADS / WeaponMotion.

## Authored clips (`out/clips/`)

All clips are 60 motion parts: the 52 shipped rig parts needed for the hands and gun body, plus
new-model compatibility tracks (below). 30 keys/s, units = raw model units (1 = 0.233 cm).

| clip | time | notes |
| --- | --- | --- |
| idle | 3.0 s loop | weight settle, small gun/hand life that does not double WeaponMotion |
| move | 0.6 s loop | run/sprint carry: two steps, gun/arm spring |
| move_start / move_end | 0.14 / 0.24 s | blend base <-> move phase 0, settle on return |
| draw | 0.55 s | support hand comes up to the handguard, low-gun settle; new model cycles charging handle/bolt |
| shoot | 0.32 s | trigger pull, bolt cycle, recoil answer in hands (WeaponMotion adds the kick) |
| reload | 2.4 s | stale mag out, fresh mag in, seating bump, charging handle pull, hand returns |

Reload: the support-hand wrist is solved onto the magazine / charging handle with a minimal-arc
arm aim (`ARM_ROOT_PALM`), fingers wrap the magazine front-left. The clip compensates at the
model root (`reload_root_compensation`, exact `Lt * Lw^-1` converted to raw root pose) so the
final camera-space pose is the designed hold (`RELOAD_TARGET_HOLD`, offset (0, 9, 0.5) cm,
pitch +10, yaw -6, roll +8), plus an action beat that pushes the gun 14 cm forward, lowers the
rear and pulls the muzzle up 18 degrees so the charging-handle reach stays readable.

## New Blender M4A1 compatibility (`game/tools/m4a1`, `weapon_902.sff`)

The rebuilt gun replaces only `sf_a_g_m4a1.lma`. Its nodes are `SF_B_root`, `flame`,
`cartridge` and seven component bones (`FB_M4_bolt`, `FB_M4_charge`, `FB_M4_mag`,
`FB_M4_trigger`, `FB_M4_cover`, `FB_M4_selector`, `FB_M4_stock`). It has no geometry on the
shipped `sf_a_g_m4a1_body` node that the rig/clips move, so on its own it sits at raw origin
(behind the view eye) and its sockets are detached.

Every authored clip therefore also writes `SF_B_root` and the seven component bones from the
same frame pose (`author.py: finish_new_gun`). `SF_B_root` rides the shipped gun body world
transform with its trigger bone placed on the shipped trigger node (`NEW_GUN_ALIGN`), and the
component bones mirror magazine drop, charging-handle pull, trigger, bolt and dust cover.
With only the shipped gun installed these tracks are unused bones; with `weapon_902.sff`
installed they place and drive the new gun. Bind positions match
`game/assets/m4a1/m4a1_manifest.json`.

Not verified against the real new mesh: the exported `sf_a_g_m4a1.lma` is not committed (the
Blender pipeline rebuilds it locally), so the visual fit of the hands on the new handguard,
the trigger alignment and the new sight line were not rendered. The new model's LMA is also
Z-mirrored relative to the shipped one (`to_file` maps Blender left `+Y` to LMA `-Z`; the
shipped model has `+Z` left, e.g. its cartridge socket is at negative Z). A clip cannot mirror
geometry: the new gun will show its ejection port, selector and charging handle on the wrong
side until `m4_finish.py` flips Z and winding accordingly.

## Defects reported, not fixed here (outside this folder)

1. **ADS centres the bore, not the sights.** `pose_view_model()` uses `flame` for the ADS
   shift. On the shipped M4A1 the sight-line socket `sf_a_o_m4a1_dot` lands 6.76 cm above
   screen centre after the shift, and the carry-handle rear disc blocks the picture
   (`out/previews/06_ads_engine_flame.png`). Centring the sight socket instead gives
   `out/previews/07_ads_proposed_sightline.png`. Proposed C++ change: use a sight socket
   (`sight` if present, else `sf_a_o_m4a1_dot`, else `flame`) and a `sight_line` offset for
   the new model (its iron-sight line is 66 mm above the bore per `render_m4a1_engine.py`).
2. **WeaponMotion reload hold points the wrong way.** Pitch -20 lifts the muzzle and drops the
   mag well out of frame. Our clips compensate at the root; the engine fix is to make the
   reload hold pitch +10 / yaw -6 / roll +8, offset (0, 9, 0.5) cm, or to leave the hold to
   the clip.
3. **New M4A1 Z mirror** (see above) and no sight-line socket in the new gun export.
4. The shipped hand mesh has rigid, open fingers; the charging-handle grip still reads as an
   open palm at close range. New hand geometry from the character/weapon work would fix it.

## Files and commands

Generated outputs (`out/clips/*.LMA`, `out/sf_a_m4a1.sfm`, `out/weapon_903.sff`, `out/previews/*.png`)
are not committed; run the scripts below to rebuild them (pure Python 3, no Blender needed).

```
python3 game/tools/m4a1_anim/author.py                  # write out/clips/*.LMA, .sfm, report
python3 game/tools/m4a1_anim/validate.py \
    --sff <data>/weapon/weapon_001.sff --lma-check <lma_check> \
    --archive game/tools/m4a1_anim/out/weapon_903.sff   # 61 checks
python3 game/tools/m4a1_anim/install.py --export-only   # write out/weapon_903.sff
python3 game/tools/m4a1_anim/install.py --data <data>   # install weapon/weapon_903.sff
python3 game/tools/m4a1_anim/install.py --data <data> --check | --uninstall
python3 game/tools/m4a1_anim/render_previews.py --sff <data>/weapon/weapon_001.sff
```

`weapon_903.sff` holds only the seven clips and the `.sfm`, so it wins clip keys by archive
number (903 > 902 > shipped) and does not touch `weapon_902.sff`, the gun mesh, texture or
`.sfc`. `render_previews.py` writes software-rasteriser evidence from the real LMA clips and
shipped data into `out/previews/` (not in-engine screenshots). Engine execution on Windows was
not available here.
