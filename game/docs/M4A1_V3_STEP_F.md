# M4A1 V3 step F: weapon load/draw finding, data, kit save and kit message

Date: 2026-12-23. Branch: `main`. Six evidence PNGs are committed at `docs/evidence/m4a1_v3/`
(see the follow-up section at the end); the full-size 960x540 renders stay in the workspace
only. Nothing else from the workspace was sent anywhere.

## A. Where the client loads and draws the weapon

The code that runs the real Frontborne client is **not in this repository**. It is the
upstream OpenSF C++ source, fetched by `game/Get-Source.ps1` and patched by
`game/fork/patches`. What this repository does have:

| Path | What it is | Weapon model code |
| --- | --- | --- |
| `CMakeLists.txt`, `src/client/{main.cpp,renderer.cpp,renderer.hpp}`, `src/server/`, `src/common/` | old SDL3 + OpenGL prototype; `ue/README.md` says "reference only. Do not work on it" | none. `src/client/renderer.hpp`: "No textures, no model loaders". `src/client/main.cpp` draws a box view model and the text `VK-7 CARBINE`; `src/common/game.hpp` has scalar weapon constants only (`kFireInterval`, `kMagazine = 30`, ...). |
| `ue/README.md`, `ue/Source/Frontborne/` (FrontborneWeapon.h, FrontborneCharacter/.cpp, FrontborneGameMode, FrontborneHUD) | Unreal 5.4 skeleton | none. No art import, no model loading, not built. |
| `game/fork/` | patch set + fork content for the upstream tree | `game/fork/devcontent/Attachments.hpp` (14-slot kit, stats), `GunsmithParts.hpp` (generated tables), `V3Kits.hpp` (new this round) |

Exact file and function in the real client (upstream `TsyVM/OpenSF-Client` @
`9c3c278dea08123c8a09a86f727b7e836c855f57` plus the fork patches):

**Load**
- `Shared/SF/Model.cpp` - `sf::load_weapon(...)` loads one weapon model set (LMA) from the
  SFF archive. Fork patch 2281 adds the `sight` socket next to `flame` and `cartridge`.
- `Client/Source/Game/World/GameWorld.cpp` - the loading step's lambda `load_sf` calls
  `sf::load_weapon(app_.data(), s, 0, &e)` for every weapon set in the match;
  `Animated* GameWorld::view_model_for(u16 wid)` returns the first-person view model;
  `renderer_.upload_model(*model, sf::Pack::Weapon)` uploads it to the GPU.
- `Client/Source/Game/Render/ModelStage.cpp` - `ModelStage::load_thread()` loads preview
  models with `sf::load_weapon`; `ModelStage::draw(...)` draws them on the menu/shop stage
  (`ModelStage::weapon_live`). Patch 0065.

**Draw**
- `Client/Source/Game/World/GameWorld.cpp` - `void GameWorld::render()` draws the
  first-person weapon: `renderer_.begin_view_model(camera_, vm_fov_deg_);` then
  `renderer_.draw_model(*vm->gpu, vm_world_, &vm->skin, {1, 1, 1, 1}, 0.12f, 0, vm_style);`
  (patches 0063, 0501, 1073). ADS uses `m.socket("sight")` with fallback `"flame"`
  (patch 2280).
- `GameWorld::draw_player(...)` (same file) draws other players' weapons:
  `renderer_.draw_model(*c->gpu, gun, nullptr, tint, 0, 0, gun_style);` (patch 1073).
- `Client/Source/Game/Render/WorldRenderer.cpp` - `WorldRenderer::draw_model(...)` is the
  draw call above; `WorldRenderer::upload_model(...)` is the upload.
- `const WeaponDef* GameWorld::my_weapon(int slot) const` applies the kit through
  `attach_weapon` (patch 0081).

The kit/logic side is already in this repository as fork content:
`game/fork/devcontent/Attachments.hpp` (slot enum, `attach_weapon`, `compute_gun_stats`,
`sanitize_kit`, `kit_from_wire`/`kit_to_wire`, `kAttachWire = kLoadoutSlots * kAttachSlots`
= 3 x 14).

## B. Modular load wiring

**Not done, and it cannot be done in this repository**: the code that loads a weapon
model and draws it is upstream, not here (section A). The modular load needs edits in the
upstream `GameWorld.cpp` (`my_weapon`, `view_model_for`, the loading step) and
`ModelStage.cpp`; nothing was patched or compiled for the real client here. The building
blocks are ready on the fork side: the generated `GunsmithParts.hpp` tables and
`V3Kits.hpp` (`placement_for_part` gives the module LMA/DDS, socket and socket position
for a part id; `attachments` gives the validated 14-slot kit).

## C. What is needed from upstream (repo, branch, files, curl URLs)

- Repo: `TsyVM/OpenSF-Client`, default branch `main`, pinned commit
  `9c3c278dea08123c8a09a86f727b7e836c855f57` (the same one `game/Get-Source.ps1` uses).
- Archive: `https://github.com/TsyVM/OpenSF-Client/archive/9c3c278dea08123c8a09a86f727b7e836c855f57.zip`
- Server core: `TsyVM/OpenSF-Server`, commit `c25e19dfff2d4d9532c697bff66e7f1c137628d3`
  (`Shared/` and `Server/Source/` are identical in both repositories, see
  `game/fork/UPSTREAM.txt`).
- Single files at the pinned commit (all returned HTTP 200 to `curl` on 2026-12-23):

```
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Shared/SF/Model.cpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Client/Source/Game/World/GameWorld.cpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Client/Source/Game/World/GameWorld.hpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Client/Source/Game/Render/ModelStage.cpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Client/Source/Game/Render/WorldRenderer.cpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Client/Source/Game/Net/Session.hpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Shared/Game/Protocol.hpp
https://raw.githubusercontent.com/TsyVM/OpenSF-Client/9c3c278dea08123c8a09a86f727b7e836c855f57/Server/Source/Match.cpp
```

Kit wire already in protocol 40 (patches 0622, 1061, 2271, 2275/2276):
`MatchPlayer.attach` and `Spawn.attach` are `std::array<u16, kAttachWire>` (3 x 14, cell
x 14 + slot); `Rearm.attach` is `std::array<u16, kAttachSlots>` (14); the client saves with
`save_account_attachments(weapon_code, std::array<std::string, 14>)` in `Session.hpp/.cpp`.

## Data and server work done in this repository (C)

Decisions applied (Austin, this round):

1. **reticle_CROSS**: real part entry **GS174** (id 7174, "Cross Reticle", asset
   `gs_reticle_m4_cross`, slot `reticle`, platform `m4a1`, cosmetic, no stat changes).
   Price 80, unlock 0, colour `#8FE36A`, starter false, zoom 1.0 are copied from GS173
   Mil-Dot Reticle. All four reticles (GS171-GS174) are now selectable and mapped.
2. **Skin**: one finish. The baked DUNE camo + BLACK finish atlas maps to existing
   **GS182 Desert Tan Skin**. GS181 and GS183 are not baked.
3. **Budgets**: FP 20,000, TP 14,000, icon 3,000; TP stays decimated, no second TP mesh.
4. **Values**: each V3 module carries `part_values` copied from the part it maps to
   (`price`, `unlock_level`, `colour`, `starter`, `zoom`, `reticle`, `sound`, `changes`);
   `gen_gunsmith.py` fails if a copy differs from the part.

Files:

- `game/tools/m4a1_v3/m4v3_gunsmith.py` -> `game/data/gunsmith_parts_v3.json`: 17/17
  modules mapped, `parts: [GS174]`, `skin: GS182`, `decisions`, per-module `part_values`;
  `unmapped_modules` and `errors` are empty.
- `game/tools/gunsmith/gen_gunsmith.py` now reads `gunsmith_parts_v3.json`: the part
  list goes into `kParts` (now 50 parts, `kPartCount = 50`) and the V3 tables are
  generated into `game/fork/devcontent/GunsmithParts.hpp`:
  `kV3Sockets[14]` (name, x, y, z), `kV3Modules[17]` (module, slot, part id/code, asset,
  socket, LMA, DDS, texture stem, triangles, atlas size), `kV3WeaponCode = "A006"`,
  `kV3SkinPartCode = "GS182"`, `kV3SkinPartId = 7182`, budget constants. Validation checks
  every module's part/slot/asset/socket, the copied values, the skin part and the
  budgets.
- `game/fork/devcontent/V3Kits.hpp` (copied to `Shared/Game/V3Kits.hpp` by
  `Get-Source.ps1`): module/socket lookups and `placement_for_part(part_id)`, kit
  `sanitize`, **kit save format**, **kit message**.
- `game/fork/v3kit_selftest.cpp`: standalone g++ test for the above.
- `game/fork/consistency_check.py`: new checks for the V3 module/socket table, skin,
  budgets, GS174 and the `V3Kits.hpp` copy.
- `game/service/test_gunsmith_v3.py`: service-side tests (catalog 50 parts, GS174,
  kit normalization keeps cosmetic GS174, module table, skin, budgets).

**Kit save format** (`v3kit::save_text` / `load_text`, one line per player and weapon):

```
m4v3|A006|receiver=GS101|barrel=|muzzle=AT204|handguard=|underbarrel=|rear_grip=|stock=GS141|magazine=AT404|ammo=|optic=AT101|reticle=GS174|laser=|skin=|charm=
```

14 slots in fixed Gunsmith order, `slot=CODE` or `slot=` for empty. `load_text` is strict
(wrong header, wrong weapon, unknown slot, malformed field, or a code that is not an M4A1
part for that slot -> `false`). `save_text` sanitizes. The service keeps the same kit as
JSON `attachments[weapon_code][slot] = "CODE"`; GS174 flows through `catalog_attachments.py`
automatically.

**Kit message for multiplayer** (`v3kit::KitMsg`, 35 bytes, little-endian):

| Bytes | Field |
| --- | --- |
| 0..3 | player id (u32) |
| 4 | cell 0..2 (primary, sidearm, melee) |
| 5..6 | weapon id (u16) |
| 7..34 | 14 x u16 part ids in slot order |

It is the record for the attach fields already in protocol 40: `Spawn.attach` /
`MatchPlayer.attach` (3 x 14, `cell * 14 + slot`) and `Rearm.attach` (14).
`encode_kit_msg` / `decode_kit_msg` and `put_kit_in_spawn` / `kit_from_spawn` test that
layout. No protocol bump is needed for GS174: it is one more part id in the same array.

## Compiled and tested here (Linux, g++ 13.3.0, Python 3.12.3)

| Check | Command | Result |
| --- | --- | --- |
| V3 kit header selftest | `g++ -std=c++20 -O2 -Wall -Wextra -Werror -I game/fork/devcontent game/fork/v3kit_selftest.cpp -o v3kit_selftest && ./v3kit_selftest` | builds, `v3kit_selftest: 3017 checks, 0 failed` |
| Data mapping | `python3 game/tools/m4a1_v3/m4v3_gunsmith.py` | 17 modules, mapped 17, new parts 1, errors 0 |
| Generator check | `python3 game/tools/gunsmith/gen_gunsmith.py --check` | header matches data (14 slots, 72 platforms, 50 parts, 17 v3 modules, 14 v3 sockets) |
| Service tests | `cd game/service && python3 -m unittest test_gunsmith_v3 test_attachments` | Ran 13 tests, OK |

## Not done / unverified

- **B (modular load in the client)**: wired by fork patches 2563-2568 (see the follow-up
  section below); the Windows / D3D11 build, the live match and the in-engine render of the
  modules are still open.
- **Upstream protocol/session/server patches for the V3 kit**: added as patches 2569-2573
  (`Session`, `SessionTvas`, `Match`, `Modes`) on the protocol 40 attach arrays, no protocol
  bump; syntax-only g++ check only, no Windows build or live match.
- **Full `consistency_check.py`**: needs the prepared upstream tree; only the Python syntax
  was checked here. The new checks follow the same pattern as the existing ones.
- **Skins**: one finish only (GS182). A new skin requires a new bake.
- The 60 FPS budget is computed, not measured on the target hardware.

## Step F follow-up (2026-12-23): patches 2563-2573 on main

Upstream tree: `TsyVM/OpenSF-Client` at `9c3c278dea08123c8a09a86f727b7e836c855f57`,
prepared as `Get-Source.ps1` does and patched in order with `game/fork/patches`.

### Step B: V3 modular load and draw (patches 2563-2568)

| Patch | File | Change |
| --- | --- | --- |
| 2563 | `Shared/SF/Model.hpp` | declares `sf::load_v3_weapon(data, kit, config_key, error)` |
| 2564 | `Shared/SF/Model.cpp` | composes the V3 view model: the `base` row of `kV3Modules`, then each slot's part from `placement_for_part` (its `kV3Sockets` socket) placed there; textures resolve in `bhw/sf_a_m4a1_v3/`; sockets `flame`, `cartridge`, `sight` come from the base module; first-person eye from the shipped M4A1 `.sfc` |
| 2565 | `Client/Source/Game/World/GameWorld.hpp` | `v3_kit_for`, `v3_models_`, `v3_view_models_` |
| 2566 | `Client/Source/Game/World/GameWorld.cpp` | `my_weapon` uses the V3 sanitize for `m4a1`; the `load_sf` loading step preloads the composed V3 model for each M4A1 cell with an active V3 kit; `view_model_for` returns it, else the whole-gun view model; upload beside `view_models_` |
| 2567 | `Client/Source/Game/Render/ModelStage.hpp` | V3 kit per weapon preview key |
| 2568 | `Client/Source/Game/Render/ModelStage.cpp` | `weapon_live` passes the account's saved V3 kit (`attachments[A006]`); `load_thread` loads the composed V3 model; the existing `draw` draws it |

A cell has an active V3 kit when any sanitized part id maps to a module in `kV3Modules`
(e.g. GS101 base, AT204 muzzle, GS174 reticle). With no such part the old whole-gun path
is unchanged, so the `weapon_902.sff` M4A1 override still shows when a player has no V3 kit.

Runtime assets: `game/tools/m4a1_v3/pack_v3_sff.py --data <data>` writes
`<data>/weapon/weapon_903.sff` with folder `bhw/sf_a_m4a1_v3/`: the 17 LMA modules and
their 17 DDS atlases (34 files; 24.49 MB when built in this workspace). If the archive is
missing, `load_v3_weapon` logs the missing key and the whole-gun model is drawn.

### Session and Match: V3Kits.hpp on protocol 40 (patches 2569-2573)

| Patch | File | Change |
| --- | --- | --- |
| 2569 | `Client/Source/Game/Net/Session.hpp` | includes `Game/V3Kits.hpp`; `AccountProfile::v3_kit`, `v3_kit_line`; `save_account_v3_kit` |
| 2570 | `Client/Source/Game/Net/SessionTvas.cpp` | save builds the `m4v3|A006|slot=CODE|...` line from the 14 codes (`load_text`/`save_text`); load parses `attachments[A006]` with `load_text` and keeps the line; `save_account_v3_kit` converts a kit to codes |
| 2571 | `Server/Source/Match.hpp` | declarations of `v3_kit_msg`, `put_v3_kits`, `put_v3_rearm` |
| 2572 | `Server/Source/Match.cpp` | `v3kit::KitMsg` record in `take_account`, `Spawn.attach`, `MatchPlayer.attach` and `Rearm` (drop, pickup, training wall): encode, decode, `put_kit_in_spawn` / `kit_from_spawn`, M4A1 cells only |
| 2573 | `Server/Source/Modes.cpp` | Battle Royale crate `Rearm` uses `put_v3_rearm` |

Protocol stays 40; no field or wire size changes. `kAttachWire` is 84 (6 cells x 14);
`V3Kits.hpp` `SpawnWire` is 42 (3 cells: primary, sidearm, melee), so Match copies the
first 3 cells through a `SpawnWire` and leaves cells 3-5 untouched. Other guns' kits are
not filtered by the M4A1-only V3 sanitize.

### Checks run here (Linux, g++ 13.3.0, Python 3.12.3)

| Check | Result |
| --- | --- |
| V3 kit selftest | `g++ -std=c++20 -O2 -Wall -Wextra -Werror -I game/fork/devcontent game/fork/v3kit_selftest.cpp` -> `3017 checks, 0 failed` |
| Generator check | `python3 game/tools/gunsmith/gen_gunsmith.py --check` -> OK (50 parts, 17 v3 modules, 14 v3 sockets) |
| Service tests | `cd game/service && python3 -m unittest test_gunsmith_v3 test_attachments` -> 13 tests, OK |
| Fork apply | `Apply-Fork.py` on a fresh prepared tree (upstream + repo `Shared`, launcher, fork, devcontent, Home/online/transitions): exit 0, `Fork applied (526 files written)`, all 11 patched files equal this tree |
| `git apply --check` in patch order | all 11 new patches (2563-2573) pass plain `git apply --check` and apply; 526 of 527 patch files pass sequentially (9 existing patches need `--unidiff-zero`; existing fork-source patch `2234-fork_transitions_Transitions.cpp.patch` fails git apply and is applied by Apply-Fork) |
| Syntax-only C++ | `g++ -std=c++23 -fsyntax-only` on Model.cpp, GameWorld.cpp, ModelStage.cpp, Session.cpp, SessionTvas.cpp, Match.cpp, Modes.cpp: exit 0 |
| V3 packer | `python3 game/tools/m4a1_v3/pack_v3_sff.py --out /tmp/weapon_903.sff` -> 34 files, 17 LMA + 17 DDS, 24.49 MB, read-back OK |

### Still open (not tested here)

- **Windows build and match test are still open**: no MSVC/D3D11 configure, build, link or
  run happened in this workspace, no live match, and no in-engine render of the V3 modules.
- The composed V3 model is rigid: no animation clips and no first-person hands (the V3
  export has gun modules only). Other players' third-person carried gun still uses the
  existing carried model.
- A kit changed mid-match to one that was not loaded at match start falls back to the
  whole-gun view model.
- Skins: modules always use the baked atlas (GS182 finish).
- Performance is not measured on the target hardware.

### Evidence PNGs in git

Six 480x270 PNGs (32-colour palette, 4-7 KB each) from the workspace renders:
`docs/evidence/m4a1_v3/m4a1_v3_base.png` (`m4v3_base_side.png`), `m4a1_v3_fp.png`
(`m4v3_fp_side.png`), `m4a1_v3_tp.png` (`m4v3_tp_side.png`), `m4a1_v3_icon.png`
(`m4v3_icon_side.png`), `m4a1_v3_detail_optic.png` (`m4v3_optic_AT101_closeup.png`),
`m4a1_v3_detail_reticle_cross.png` (`m4v3_reticle_CROSS_reticle.png`). The full-size
renders stay in the workspace only.

### Windows commands

From the repository root, in PowerShell:

```
cd game
powershell -ExecutionPolicy Bypass -File .\Build-Frontborne.ps1
```

`Build-Frontborne.ps1` runs `Get-Source.ps1` (fresh upstream + patches up to 2573) and builds
`bin\Frontborne.exe` and `bin\FrontborneServer.exe` (Release, MSVC C++23). Export the V3
assets if `game\assets\m4a1_v3\out` is empty, then pack them into the data folder:

```
game\tools\m4a1_v3\build_m4a1_v3.cmd "C:\path\to\test1.blend"
py -3 game\tools\m4a1_v3\pack_v3_sff.py --data bin\data
py -3 game\tools\m4a1_v3\pack_v3_sff.py --data bin\data --check
```

Run the game with `game\Play Frontborne.cmd` (or `bin\Frontborne.exe`). In Home pick the
M4A1 and choose V3 parts in the kit picker (for example AT204 muzzle, AT401 magazine,
GS141 stock, AT302 underbarrel, AT101 optic, GS174 reticle), save, then start a match on
This PC or a server: the first-person M4A1 is the composed V3 model. Clear the V3 parts
(zero V3 module parts in the kit) and check the old whole-gun M4A1 (`weapon_902.sff`)
still draws. Server and Python checks:

```
bin\FrontborneServer.exe --offline
py -3 game\tools\gunsmith\gen_gunsmith.py --check
cd game\service
py -3 -m unittest test_gunsmith_v3 test_attachments
```
