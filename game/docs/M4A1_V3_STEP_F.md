# M4A1 V3 step F: weapon load/draw finding, data, kit save and kit message

Date: 2026-12-23. Branch: `main`. The evidence PNGs stay in `docs/evidence/m4a1_v3/`
in the workspace only; nothing was sent anywhere.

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

- **B (modular load in the client)**: not wired; the client code is upstream. No Windows /
  D3D11 build, no live match, no in-engine render of the modules.
- **Upstream protocol/session/server patches for the V3 kit**: not added; the existing
  attach arrays already carry 14 slots, and `V3Kits.hpp` is fork content that builds in
  the selftest only. It was not compiled inside the prepared upstream tree here.
- **Full `consistency_check.py`**: needs the prepared upstream tree; only the Python syntax
  was checked here. The new checks follow the same pattern as the existing ones.
- **Skins**: one finish only (GS182). A new skin requires a new bake.
- The 60 FPS budget is computed, not measured on the target hardware.
