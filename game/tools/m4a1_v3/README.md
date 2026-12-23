# Frontborne M4A1 V3 export tool

Turns Austin's approved Blender 5.1.1 reference (`test1.blend`) into Frontborne
engine assets. It reads the reference **read only** and never writes to it: the tool
hashes the file before and after the run and stops with an error if the hash changed.

| Item | Value |
| --- | --- |
| Reference file | `test1.blend` (zstd Blender 5.1.1 file) |
| Size | 580,564 bytes |
| SHA-256 | `8150e62c30e8f9501cf10faafd741068ea389605084ccfc0b5a6635f67925cf0` |
| Workspace copy | `ref/test1.blend` (ignored by git, never committed) |
| Blender | 5.1.1 (`--factory-startup`, headless) |

Do not commit the `.blend` or its base64 text. Do not rebuild the weapon with
procedural generators. This tool only exports what is inside the reference.

## Files

- `m4v3_export.py` - Blender script: audit-safe read, module split, UV unwrap,
  Cycles colour bake, DXT1 atlas, LMA write, validation, evidence renders, manifest.
- `m4v3_gunsmith.py` - reads the manifest and writes `game/data/gunsmith_parts_v3.json`
  (module to 14 Gunsmith slots, real part ids/codes on `main`).
- `pack_v3_sff.py` - packs the 17 module LMA/DDS pairs into `<data>/weapon/weapon_903.sff`
  (folder `bhw/sf_a_m4a1_v3/`) for the client V3 loader (`sf::load_v3_weapon`,
  fork patches 2563-2568). Run with `--data <data folder>`; `--check` verifies the archive.
- `build_m4a1_v3.cmd` - Windows runner for Austin's workstation. Needs Blender 5.1.1.
  Runs the export, `m4v3_gunsmith.py`, `gen_gunsmith.py`, `v3_compose_check.py` (stops on a
  placement defect or two parts in one slot) and `m4v3_render_composed.py`.
- `v3_compose_check.py` - no Blender: places all 17 `kV3Modules` at their `kV3Sockets` socket,
  prints the placement table (delta in mm; 0.05 mm threshold), logs every mesh of the
  composed kit by source LMA and mesh name, fails on a placement defect, two parts in one
  slot, a module twice or a mesh drawn twice. `--kit slot=VARIANT,...` overrides the kit.
- `m4v3_render_composed.py` - Blender: renders the five committed evidence PNGs (1440x810,
  8-bit RGB) from the composed modules at their sockets, not from the raw scene objects.
  `ref/test1.blend` is opened read-only for lights and World.
- `setup_blender_linux.sh` - downloads Blender 5.1.1 on Linux and lists/install the
  system libraries it needs. Not needed on Windows.
- Output: `game/assets/m4a1_v3/out/` (gitignored) and `docs/evidence/m4a1_v3/`.

## Run

Windows (cmd, from this folder):

```
set BLENDER=C:\Program Files\Blender Foundation\Blender 5.1\blender.exe
build_m4a1_v3.cmd "C:\path\to\test1.blend"
```

Linux (the way this workspace ran it):

```
export LD_LIBRARY_PATH=<libs>/usr/lib/x86_64-linux-gnu
blender -b --factory-startup --python-exit-code 1 \
  -P game/tools/m4a1_v3/m4v3_export.py -- \
  --src ref/test1.blend --out game/assets/m4a1_v3/out \
  --evidence docs/evidence/m4a1_v3 --render
```

Options: `--only name[,name]` (rebuilds chosen modules and merges the manifest),
`--samples N`, `--atlas-base N`, `--atlas-variant N`, `--render`.

After the export, regenerate the Gunsmith data/header, run the composed-model check and
render the five evidence PNGs (from the repository root):

```
python3 game/tools/m4a1_v3/m4v3_gunsmith.py --manifest game/assets/m4a1_v3/out/m4a1_v3_manifest.json --data game/data --out game/data/gunsmith_parts_v3.json
python3 game/tools/gunsmith/gen_gunsmith.py
python3 game/tools/m4a1_v3/v3_compose_check.py --write-table /tmp/v3_placement.md
blender -b --factory-startup --python-exit-code 1 -P game/tools/m4a1_v3/m4v3_render_composed.py -- --src ref/test1.blend --manifest game/assets/m4a1_v3/out/m4a1_v3_manifest.json --out docs/evidence/m4a1_v3 --samples 24
```

## What the export does

1. Opens `test1.blend`, un-hides objects **in memory only** (hidden variants keep
   stale matrices in the depsgraph), then reads evaluated meshes with modifiers
   applied. Nothing is saved to the reference.
2. Splits geometry into modules:
   - `base`: all visible non-variant meshes (receiver, barrel, handguard, rails,
     controls, sights, gas block).
   - one module per interchangeable part, from the `frontborne_workshop_4` +
     `variant` properties and the `fb_v3_optics` property (optics and reticles).
3. Moves each module to its own origin (socket pivot). The manifest stores the
   engine-frame socket positions.
4. One mesh node per module, one submesh per source material (same material names),
   smooth normals from the source, one UV set from Smart UV Project.
5. Bakes the procedural materials (Cycles, diffuse colour) to one atlas per module,
   saved as PNG preview plus BC1/DXT1 DDS with full mip chain
   (`game/tools/texgen_lib/dds.py::make_dds`). All materials of a module point to
   that one texture stem.
6. Validates every LMA with `game/tools/blender_pipeline/fb_lma.py`
   (`validate_model`, profile `asset`, `max_tris=300000`; the FP asset also fits
   the default 20,000 limit).
7. Builds the default kit (`preview` properties of `M4A1_ROOT`: CAN, LONG, FIELD,
   ANGLE, TAPE, AT101, DOT, BLACK finish, DUNE camo) as `default`, then decimated
   `fp`, `tp`, `icon` copies: decimate, unwrap again, bake again.
8. Renders evidence with the reference 5.1.1 Cycles setup and scene cameras.

## Frame and units

- Scene world units are metres (`M4A1_ROOT` scale 0.001, child coordinates in mm).
- Engine frame: +X muzzle, +Y up, +Z shooter's left. Conversion
  `(x, z, y) * (1000 / 2.33)` = 429.1845 file units per metre (2.33 mm per unit).
- The mirror flips winding, so every triangle index order is reversed.
- Node names: `SF_B_root`, mesh node `M4V3_<module>`. The `base` module also has
  `flame` (Socket_Muzzle), `cartridge` (Socket_Ejection), `sight` (Socket_Optic) and
  every `Socket_*` empty as child nodes for reference.
- Reticle modules use `Socket_Reticle` as pivot; in the source they are parented to
  `Socket_Optic`.

## Triangle budgets (60 FPS at 1080p, Ryzen 5 1500, GTX 1650 Super 4 GB)

The full default kit is 144,152 triangles. That is small for the target GPU, but the
first-person view draws the weapon 60 times a second, so the shipped FP asset is
cut to 20,000 triangles, the third-person asset to 14,000, and the HUD icon to
3,000. Worst case per frame for one held weapon: FP 20,000 + TP 14,000 + icon 3,000
= 37,000 triangles (26% of the unoptimised model), 3 textures (2.8 MB + 0.7 MB +
0.04 MB DDS), 16 submeshes per asset.

## Gunsmith mapping

See `game/docs/M4A1_V3.md`, `M4A1_V3_STEP_F.md` and `game/data/gunsmith_parts_v3.json`.
All 17 part modules are mapped: 16 to existing parts and `reticle_CROSS` to the new
part GS174 (id 7174, Cross Reticle, cosmetic, values copied from GS173). The baked
DUNE camo / BLACK finish maps to GS182 Desert Tan Skin (one finish for now); a new
skin needs a new bake. Barrel, ammo, laser, charm have no V3 geometry.

`game/tools/gunsmith/gen_gunsmith.py` reads `game/data/gunsmith_parts_v3.json` and generates the V3 module/socket table into
`game/fork/devcontent/GunsmithParts.hpp`. The kit save format and the kit message
are in `game/fork/devcontent/V3Kits.hpp`; its g++ selftest is
`game/fork/v3kit_selftest.cpp`.

## Not done here

Client rendering of the modules, animation and in-engine persistence/multiplayer sync
are wired as fork patches 2563-2568 (load/draw) and 2569-2573 (Session/Match kit save,
load and `KitMsg` in Spawn/MatchPlayer/Rearm) after the fork patches: patches 2565, 2566
and 2568-2573 do not apply to a bare upstream `9c3c278` tree. Apply `Get-Source.ps1` (or
`Apply-Fork.py`) first, then 2563-2573 in number order. Pack the modules with
`pack_v3_sff.py` into `<data>/weapon/weapon_903.sff`. No animation clips or hands are
exported; the composed model is rigid. Windows/D3D11 build and live match are not tested.
See `game/docs/M4A1_V3_STEP_F.md`.
