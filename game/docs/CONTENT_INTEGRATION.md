# Content Integration Contract (Agent 5)

This file states the exact technical requirements for future content. Agent 5 creates no
creative assets. If an asset is missing, its requirement is written here and nowhere invented.

## 1. Where content lives

| Content | Pack archive | Layer key (folder/key rule in game) |
|---|---|---|
| Weapon model | `weapon/x001.sff` in the dev layer | `x/dev/bhw/sf_a_<name>/` | 
| Character piece | `force/x001.sff` | `x/dev/sf_c_<name>/` |
| Prop model | `force/x001.sff` | `x/dev/props/<name>.lma` |
| Texture | any pack (`weapon` default) | key given on import (e.g. `x/dev/bhw/sf_a_texture`) |
| Sound | `sound/x001.sff` | `x/dev/sound/<name>.<ext>` |

Dev layer root: `game/bin/devdata/<pack>/x001.sff`. Registry: `game/bin/dev_registry.json`.
The game reads both only with `--dev`, `--dev-console` or `FRONTBORNE_DEV=1`.

## 2. Registry schema (version 1)

Top-level JSON object. All section values are lists of objects.

```json
{
  "version": 1,
  "console": "10.1",
  "generated_at": "YYYY-MM-DDTHH:MM:SS",
  "weapons": [], "characters": [], "props": [], "items": [],
  "textures": [], "sounds": [], "assets": []
}
```

- `version`: integer 1. A higher number is reported as a warning and unknown fields are kept.
- Any section that is not a list is an error and blocks the rest of validation.

### weapons[]
Required: `name` (unique, lowercase `[a-z0-9_-]`), `code` (`x:dev:<name>` for new slots, or a
base code only with `replace`), `model` (dev folder, no extension), `template` (base weapon id
the rig/clips/config come from) or `replace` (base weapon code the entry overrides).
Optional: `display`, `slot` (Primary/Secondary/Melee/Throw), `klass`, `stats` (damage,
head_multiplier, range, falloff_start, falloff_min, rpm, automatic, magazine, reserve,
reload_time, draw_time, spread_stand, spread_crouch, spread_move, spread_per_shot, spread_max,
spread_recover, melee_range, move_speed), `sounds`.
Model folder must contain `sf_a_g_<name>.lma` and the borrowed rig/hands/clips/config files.

### characters[]
Required: `name` (unique), `model` (dev folder `x/dev/sf_c_<name>`), `piece` (replaced piece,
e.g. `body`), `template` (base force id such as `delta`). `replace` names a base force to
override; naming an unknown force is a load warning.

### props[]
Required: `id` (unique), `model` (key **without** extension, e.g. `x/dev/props/crate`; the game
appends `.lma`), `behaviour` in `static`, `pickup`, `weapon_spawn`, `loot_spawn`, `door`,
`cover`. Numbers: `x`, `y`, `z` (cm), `yaw` (degrees), `scale`.
`map` selects the map; an unplaced prop (`map` empty) is saved but never drawn. `weapon` is
required in practice for `weapon_spawn`/`pickup` and must be a known weapon code.

### textures[]
Required: `name` (unique), `file` (layer key), `pack`. File formats accepted on import:
PNG, JPG, TGA, BMP, DDS (DXT1/DXT3/DXT5, uncompressed RGB/RGBA); converted to PNG or kept JPEG.

### sounds[]
Required: `name` (unique), `output.file` (layer key `x/dev/sound/<name>.<ext>`). Registered and
stored; the game's sound tables do not consume dev sounds yet (contract only).

### items[] and assets[]
`items[]`: labelling only (`name`, `display`, `slot`, `stats`, `sounds`).
`assets[]`: manifest row per imported asset (`name`, `type` in weapon/character/prop/item/
texture/sound, `slot`, `stats`, `sounds`, `source`, `imported_at`). Its `name` must match the
section entry for the same type.

## 3. Formats and scale

- Model formats: `.lma`, `.fxa`, `.fxm` (documented in `MODEL_FORMAT.md`, `MODEL_ANIMATIONS.md`).
- Export: OBJ + MTL + texture + `.gltf` + `.glb` + sidecar `.json` per model. Export scale =
  native units x cm-per-unit (weapon 0.233, characters/props 0.5) / 100 (metres). Import divides
  by `scale.export_scale` from the sidecar; sides without a sidecar use the type default.
- Character imports use the sidecar `skin` weights and `rig` bone heads to restore the skeleton.
  Material tables stay index for index (index 0 stays `EMFX Default`).
- Blender preset in sidecar: METRIC, unit scale 1.0, Y up, -Z forward, triangulated.
- `props[].model` must not include `.lma`; `weapons[].model` is a folder; `textures[].file` is a
  full layer key.

## 4. Import/export contracts

- Export job: one file per key, `.obj/.mtl/texture/.gltf/.glb/.json` in the output folder; one
  bad archive entry fails only that item.
- Import kinds: `weapon`, `character`, `prop`, `texture`, `sound`, `item`.
  - weapon needs name, template, mesh; character needs name, template, piece, mesh; prop needs
    name, mesh (optional map/position); texture/sound need a file path.
  - Batch import: `POST /api/import_batch` one asset per `.obj/.gltf/.glb` under a folder.
  - Upload inbox: `PUT /api/upload?name=...` and zip drops are sanitised (no absolute path, no
    `..`), 64 MB max per body.
- Imports write the dev layer and the registry atomically (registry saved through a temp file
  and rename).

## 5. Diagnostics and safe reload

- `GET /api/validate` returns `{ok, errors[], warnings[], counts, registry_path, layer_dir}`.
  `POST /api/registry` saves and returns the same validation under `validation`.
- Errors (registry broken): not an object; section not a list; missing required name/id/code;
  missing model/folder; model file absent from the dev layer; unknown behaviour; non-numeric
  coordinates; missing texture/sound layer key; asset row pointing at a missing entry.
- Warnings (loads, but risky): duplicate name/id (later entry wins); newer registry version;
  prop model with extension; spawn prop without weapon; prop without map; weapon without template
  or replace; character without piece; unknown asset type.
- In-game loader `DevContent.cpp` logs `LOG_WARN` for the same problems it can see (unknown
  behaviour -> clamped to `static`, missing/unknown spawn weapon, duplicate dev weapon code,
  unknown base force). `save_prop` keeps the existing registry `name`.
- Safe reload: a corrupt registry JSON is rejected with `FormatError` and never overwritten;
  the game keeps the previous loaded state when `load_near` fails; the dev layer is remounted
  only on a successful load.

## 6. Version compatibility and dependencies

- Console version currently 10.1 (`sfcore.VERSION`). Export sidecars carry
  `"format": "frontborne-asset/1"`.
- Registry `version` is 1. New fields must be optional and ignored by older readers.
- Game protocol is 40; dev content does not change the wire protocol. Dev weapons/characters
  use reserved id bases (`DEV_WEAPON_ID_BASE = 0xD000`, `DEV_FORCE_ID_BASE = 200`).
- Dependencies: Python 3.12 standard library only; no network; the game dev flag; base templates
  from the player's own data folder for weapon/character import.

## 7. Missing creative assets (interface only; not created)

| Asset | Needed for | Requirement |
|---|---|---|
| `assets/m4a1/export/sf_a_g_m4a1.lma` (+ sidecars/textures) | `tools/m4a1/install_m4a1.py` -> `weapon/weapon_902.sff` | LMA exported from the approved M4A1 pipeline, gun scale 0.233 cm/unit, folder `bhw/sf_a_m4a1` |
| `tools/m4a1_anim/out/clips/sf_a_m_m4a1_draw.LMA` (+ other clips) | `tools/m4a1_anim/install.py` -> `weapon/weapon_903.sff` | FXA/LMA clips on the M4A1 rig, 30 fps, authored by the anim tool |
| Shipped `m4a1` weapon folder in the data pack | `tools/gunremake/install_remakes.py` | Base game data from `play-soldier-front/data` |
| `devconsole/sample_soldier/frontborne_soldier_v2.lma` (+ textures/export) | sample soldier tests | Generated by `sample_soldier/build_soldier.py`; not committed |
