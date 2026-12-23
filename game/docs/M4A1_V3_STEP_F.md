# M4A1 V3 step F: weapon load/draw finding, data, kit save and kit message

Date: 2026-12-23. Branch: `main`. Five evidence PNGs (1440x810, 8-bit RGB, full colour) are
committed at `docs/evidence/m4a1_v3/` (see the composed-model fix section at the end); the
workspace-only module renders stay in the workspace only. Nothing else from the workspace was
sent anywhere.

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
| Fork apply | `Apply-Fork.py` on the fork-prepared tree (upstream + repo `Shared`, launcher, fork, devcontent, Home/online/transitions): exit 0, `Fork applied (526 files written)`, all 11 patched files equal this tree |
| `git apply --check`: bare upstream vs fork-prepared tree | **On a bare upstream `9c3c278` tree (no fork patches) only patches 2563, 2564 and 2567 apply** (`git apply --check`, exit 0). **Patches 2565, 2566, 2568, 2569, 2570, 2571, 2572 and 2573 do NOT apply to a bare upstream tree**: `git apply --check` fails with `patch does not apply` - they need the fork patches first. **Exact order: `Get-Source.ps1` (or `Apply-Fork.py`) first, then patches 2563-2573 in number order.** On the fork-prepared tree all 11 apply; 526 of 527 fork patch files pass plain `git apply` sequentially (9 existing patches need `--unidiff-zero`; existing `2234-fork_transitions_Transitions.cpp.patch` is applied by Apply-Fork) |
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

## Step F follow-up 2 (2026-12-23): composed-model defects fixed

The 480x270 palette PNGs at `923a1de` were rejected because the composed model read
wrong and the images were too small to judge. What was wrong, what changed, and the
checks that now gate the build and the renders:

### 1. Defects found and fixes

1. **Grip tape read as a second magazine / detached grip.** `rear_grip_TAPE` (GS131) is 9
   separate bands that were wider and longer than the pistol grip they wrap, so they
   showed behind and below the grip as a ribbed second body. Fix in `m4v3_export.py`
   (`compute_fit_maps`, `build_object(fit=...)`): each band is re-fitted to the grip body
   (`Ergonomic_Pistol_Grip`): its X range becomes the grip body X range in the band's Z
   slice +/- 2.0 mm, and its Y half-extent is scaled to cover all grip vertices in that
   slice + 1.2 mm. The 9 bands now hug the grip, for example `FB TAPE Wrap` wrap
   X[-132.0, -94.0] mm on grip X[-130.0, -96.0] mm; all 9 bands are recorded in the
   manifest `assembly_checks.tape_fit_mm`. The source mesh in `ref/test1.blend` is not
   edited (SHA-256 unchanged, see the checks table).
2. **Underbarrel bracket floating below the handguard.** The handguard lower rail bottom
   is at Y = -27.1 mm (teeth to -31.3 mm); the rail foot of `underbarrel_ANGLE` /
   `underbarrel_VERT` topped out at -28.5 mm, about 1 mm of hidden overlap. Fix: move
   `Socket_Underbarrel` up 5.0 mm: (75.1073, -13.3047, 0.0) -> (75.1073, -11.1588, 0.0)
   in `m4v3_export.py` (`SOCKET_OVERRIDE`), `m4a1_v3_manifest.json`,
   `game/data/gunsmith_parts_v3.json` and `GunsmithParts.hpp` `kV3Sockets`. The modules
   keep their local geometry; the rail foot top is now at Y = -23.5 mm, 3.6 mm inside
   the rail. Both underbarrel variants move with the socket.
3. **"Thin rod" / "883 mm" / drawn twice.** The mesh log in section 4 shows no mesh
   870-900 mm long, no mesh longer than 800 mm, and no mesh added twice. The longest
   single mesh is the base `FB Finish M4_Dark_Steel` submesh `gun:M4V3_base`:
   X[-322.0, +405.0] mm = 727.0 mm; it holds the buffer tube and the barrel chain as one
   submesh, each source object once. The full kit is 919.5 mm long (X[-406.2, +513.3] mm).
   The assembled dev assets `m4v3_fp.lma` / `m4v3_tp.lma` are one 919.6 mm mesh each; they
   are not packed into `weapon_903.sff` and `load_v3_weapon` does not load them (only the
   17 `kV3Modules` rows are packed and placed). The old `m4a1_v3_fp.png` / `m4a1_v3_tp.png`
   were 480x270 side-on thumbnails of those assembled dev assets, not the socket
   composition; together with the tape and underbarrel defects they read as one long
   rod with loose parts. The new renders are built from the exported module LMAs placed
   at `kV3Sockets` (same rule as `sf::load_v3_weapon`), not from the raw blend objects.

### 2. Placement check (code, no rendering)

`game/tools/m4a1_v3/v3_compose_check.py` (new) reads `GunsmithParts.hpp` (`kV3Sockets`,
`kV3Modules`) and `gunsmith_parts_v3.json`, places all 17 module LMAs at their socket
(socket + local vertices), and compares the placed bounding-box centre with the exported
reference `world_bounds_file` (the source module vertices in the composed world after the
fixes). Mesh pivot offset = local LMA bbox centre relative to its socket. Pass threshold
0.05 mm; the largest delta here is 0.01 mm. Exit code 1 on a defect. `build_m4a1_v3.cmd`
runs it and stops the build on failure.

| Module | Slot | Socket | Socket position (file units) | Mesh pivot offset (mm) | Placed bbox centre (file units) | Placed bbox centre (mm) | Reference centre (mm) | Delta (mm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `base` | receiver | `M4A1_ROOT` | (0.00, 0.00, 0.00) | (41.50, -53.35, 4.40) | (17.81, -22.90, 1.89) | (41.50, -53.35, 4.40) | (41.50, -53.36, 4.40) | (0.00, 0.01, -0.01) |
| `magazine_LONG` | magazine | `Socket_Magazine` | (2.15, -22.75, 0.00) | (24.70, -83.50, 0.00) | (12.75, -58.58, 0.00) | (29.70, -136.50, 0.00) | (29.70, -136.50, 0.00) | (0.00, 0.00, 0.00) |
| `magazine_SHORT` | magazine | `Socket_Magazine` | (2.15, -22.75, 0.00) | (7.20, -46.50, 0.00) | (5.23, -42.70, 0.00) | (12.20, -99.50, 0.00) | (12.20, -99.50, 0.00) | (-0.00, 0.00, 0.00) |
| `muzzle_CAN` | muzzle | `Socket_Muzzle` | (191.42, 0.00, 0.00) | (10.65, 0.00, 0.00) | (195.99, 0.00, 0.00) | (456.65, 0.00, 0.00) | (456.65, 0.00, 0.00) | (0.00, 0.00, 0.00) |
| `muzzle_VENT` | muzzle | `Socket_Muzzle` | (191.42, 0.00, 0.00) | (-16.35, 0.00, 0.00) | (184.40, 0.00, 0.00) | (429.65, 0.00, 0.00) | (429.64, 0.00, 0.00) | (0.01, 0.00, 0.00) |
| `optic_AT101` | optic | `Socket_Optic` | (-18.03, 15.02, 0.00) | (0.00, 18.75, 1.25) | (-18.03, 23.07, 0.54) | (-42.00, 53.75, 1.25) | (-42.00, 53.75, 1.25) | (-0.00, -0.00, 0.00) |
| `optic_AT102` | optic | `Socket_Optic` | (-18.03, 15.02, 0.00) | (0.00, 18.25, 0.00) | (-18.03, 22.85, 0.00) | (-42.00, 53.25, 0.00) | (-42.00, 53.25, 0.00) | (-0.00, -0.00, 0.00) |
| `optic_AT103` | optic | `Socket_Optic` | (-18.03, 15.02, 0.00) | (-0.00, 15.75, 0.00) | (-18.03, 21.78, 0.00) | (-42.00, 50.75, 0.00) | (-42.00, 50.75, 0.00) | (-0.00, 0.00, 0.00) |
| `rear_grip_TAPE` | rear_grip | `Socket_RearGrip` | (-44.64, -15.02, 0.00) | (-20.50, -59.63, 0.00) | (-53.43, -40.61, 0.00) | (-124.50, -94.63, 0.00) | (-124.49, -94.63, 0.00) | (-0.01, 0.01, 0.00) |
| `reticle_CHEVRON` | reticle | `Socket_Reticle` | (-18.03, 24.89, 0.00) | (0.00, 0.00, 0.00) | (-18.03, 24.89, 0.00) | (-42.00, 58.00, 0.00) | (-42.01, 58.01, 0.00) | (0.01, -0.01, 0.00) |
| `reticle_CIRCLE` | reticle | `Socket_Reticle` | (-18.03, 24.89, 0.00) | (0.00, -0.00, 0.00) | (-18.03, 24.89, 0.00) | (-42.00, 58.00, 0.00) | (-42.01, 57.99, 0.00) | (0.01, 0.01, 0.00) |
| `reticle_CROSS` | reticle | `Socket_Reticle` | (-18.03, 24.89, 0.00) | (0.00, 0.00, 0.00) | (-18.03, 24.89, 0.00) | (-42.00, 58.00, 0.00) | (-42.01, 58.01, 0.00) | (0.01, -0.01, 0.00) |
| `reticle_DOT` | reticle | `Socket_Reticle` | (-18.03, 24.89, 0.00) | (0.00, -0.00, 0.00) | (-18.03, 24.89, 0.00) | (-42.00, 58.00, 0.00) | (-42.01, 58.01, 0.00) | (0.01, -0.01, 0.00) |
| `stock_FIELD` | stock | `Socket_Stock` | (-68.67, 0.43, 0.00) | (-156.29, -24.77, 0.00) | (-135.75, -10.20, 0.00) | (-316.29, -23.77, 0.00) | (-316.30, -23.77, 0.00) | (0.01, 0.00, 0.00) |
| `stock_LIGHT` | stock | `Socket_Stock` | (-68.67, 0.43, 0.00) | (-140.29, -24.77, 0.00) | (-128.88, -10.20, 0.00) | (-300.29, -23.77, 0.00) | (-300.29, -23.77, 0.00) | (0.00, 0.00, 0.00) |
| `underbarrel_ANGLE` | underbarrel | `Socket_Underbarrel` | (75.11, -11.16, 0.00) | (-1.67, -18.86, 0.00) | (74.39, -19.25, 0.00) | (173.33, -44.86, 0.00) | (173.33, -44.85, 0.00) | (-0.00, -0.01, 0.00) |
| `underbarrel_VERT` | underbarrel | `Socket_Underbarrel` | (75.11, -11.16, 0.00) | (-0.21, -38.50, 0.00) | (75.02, -27.68, 0.00) | (174.79, -64.50, 0.00) | (174.78, -64.49, 0.00) | (0.00, -0.01, 0.00) |

### 3. One variant per slot (composed kit log)

`v3_compose_check.py --kit optic=AT103,reticle=CROSS` (the kit used in the renders):

```
kit: base, muzzle_CAN, magazine_LONG, stock_FIELD, underbarrel_ANGLE, rear_grip_TAPE, optic_AT103, reticle_CROSS
  slot receiver     -> base
  slot muzzle       -> muzzle_CAN
  slot magazine     -> magazine_LONG
  slot stock        -> stock_FIELD
  slot underbarrel  -> underbarrel_ANGLE
  slot rear_grip    -> rear_grip_TAPE
  slot optic        -> optic_AT103
  slot reticle      -> reticle_CROSS
meshes added: 26 (base 8, parts 18); modules: 8
```

The check exits 1 (build stop) if a slot receives two parts, if a module is selected
twice, if a mesh (source LMA, node, material) is added twice, if a kit module has no mesh,
or if the placed centre of any module differs from the reference. The default preview kit
(optic AT101, reticle DOT) passes the same check with 26 meshes.

### 4. Mesh log: every mesh added, by source LMA and mesh name

| Module | Source LMA | Mesh node (engine mesh) | Material | Tris | X span (mm) | Length (mm) |
| --- | --- | --- | --- | --- | --- | --- |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | FB Finish M4_Gunmetal | 9728 | [-168.6, 403.0] | 571.6 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | FB Finish M4_Dark_Steel | 59704 | [-322.0, 405.0] | 727.0 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | M4_Markings | 2560 | [-117.5, 19.9] | 137.5 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | FB Finish M4_Anodized_Black | 14728 | [-171.9, 299.0] | 470.9 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | M4_Recess | 13884 | [-167.0, 290.5] | 457.5 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | FB Finish M4_Polymer | 6980 | [-161.6, -84.1] | 77.5 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | M4_Rubber | 1060 | [-163.4, -102.1] | 61.3 |
| `base` | `m4v3_base.lma` | `M4V3_base` (`gun:M4V3_base`) | M4_Anodized_Black | 2240 | [-90.6, -30.4] | 60.3 |
| `muzzle_CAN` | `m4v3_muzzle_CAN.lma` | `M4V3_muzzle_CAN` (`gun:M4V3_muzzle_CAN`) | FB Workshop Satin | 1904 | [409.0, 505.0] | 96.0 |
| `muzzle_CAN` | `m4v3_muzzle_CAN.lma` | `M4V3_muzzle_CAN` (`gun:M4V3_muzzle_CAN`) | FB Workshop Traction | 1772 | [431.5, 513.3] | 81.8 |
| `muzzle_CAN` | `m4v3_muzzle_CAN.lma` | `M4V3_muzzle_CAN` (`gun:M4V3_muzzle_CAN`) | FB Workshop Carbon | 956 | [400.0, 513.0] | 113.0 |
| `magazine_LONG` | `m4v3_magazine_LONG.lma` | `M4V3_magazine_LONG` (`gun:M4V3_magazine_LONG`) | FB Workshop Carbon | 8972 | [-17.7, 64.1] | 81.7 |
| `magazine_LONG` | `m4v3_magazine_LONG.lma` | `M4V3_magazine_LONG` (`gun:M4V3_magazine_LONG`) | FB Workshop Traction | 824 | [-14.2, 85.9] | 100.1 |
| `magazine_LONG` | `m4v3_magazine_LONG.lma` | `M4V3_magazine_LONG` (`gun:M4V3_magazine_LONG`) | FB Finish New | 812 | [-26.5, 81.3] | 107.8 |
| `stock_FIELD` | `m4v3_stock_FIELD.lma` | `M4V3_stock_FIELD` (`gun:M4V3_stock_FIELD`) | FB Finish New | 384 | [-398.9, -226.3] | 172.6 |
| `stock_FIELD` | `m4v3_stock_FIELD.lma` | `M4V3_stock_FIELD` (`gun:M4V3_stock_FIELD`) | FB Workshop Carbon | 2268 | [-406.2, -250.0] | 156.3 |
| `stock_FIELD` | `m4v3_stock_FIELD.lma` | `M4V3_stock_FIELD` (`gun:M4V3_stock_FIELD`) | FB Workshop Traction | 292 | [-405.0, -277.3] | 127.7 |
| `underbarrel_ANGLE` | `m4v3_underbarrel_ANGLE.lma` | `M4V3_underbarrel_ANGLE` (`gun:M4V3_underbarrel_ANGLE`) | FB Workshop Satin | 216 | [151.0, 199.0] | 48.0 |
| `underbarrel_ANGLE` | `m4v3_underbarrel_ANGLE.lma` | `M4V3_underbarrel_ANGLE` (`gun:M4V3_underbarrel_ANGLE`) | FB Workshop Carbon | 972 | [148.0, 201.0] | 53.0 |
| `underbarrel_ANGLE` | `m4v3_underbarrel_ANGLE.lma` | `M4V3_underbarrel_ANGLE` (`gun:M4V3_underbarrel_ANGLE`) | FB Workshop Traction | 216 | [134.1, 194.7] | 60.6 |
| `underbarrel_ANGLE` | `m4v3_underbarrel_ANGLE.lma` | `M4V3_underbarrel_ANGLE` (`gun:M4V3_underbarrel_ANGLE`) | FB Finish New | 160 | [124.1, 222.6] | 98.5 |
| `rear_grip_TAPE` | `m4v3_rear_grip_TAPE.lma` | `M4V3_rear_grip_TAPE` (`gun:M4V3_rear_grip_TAPE`) | FB Workshop Traction | 2556 | [-155.0, -94.0] | 61.0 |
| `optic_AT103` | `m4v3_optic_AT103.lma` | `M4V3_optic_AT103` (`gun:M4V3_optic_AT103`) | FB3 Graphite | 3440 | [-58.0, -26.0] | 32.0 |
| `optic_AT103` | `m4v3_optic_AT103.lma` | `M4V3_optic_AT103` (`gun:M4V3_optic_AT103`) | FB3 Rubber | 1144 | [-56.0, -28.0] | 28.0 |
| `optic_AT103` | `m4v3_optic_AT103.lma` | `M4V3_optic_AT103` (`gun:M4V3_optic_AT103`) | FB3 Edge | 3440 | [-53.8, -30.2] | 23.6 |
| `reticle_CROSS` | `m4v3_reticle_CROSS.lma` | `M4V3_reticle_CROSS` (`gun:M4V3_reticle_CROSS`) | FB3 Illumination | 684 | [-42.0, -42.0] | 0.1 |

- No mesh is 870-900 mm long and none is longer than 800 mm: the rod check passes.
- Longest single mesh: `gun:M4V3_base` (`m4v3_base.lma`, `FB Finish M4_Dark_Steel`)
  727.0 mm, X[-322.0, +405.0] mm. The `Shared/SF/Model.cpp` `add_geometry` makes one engine
  mesh per LMA submesh, named `"gun:" + node name`; the 8 base submeshes are 8 material
  parts of the one base node, not 8 copies.
- Nothing is drawn twice: each module adds its own node once; no `(LMA, node, material)`
  pair repeats.
- The assembled dev assets `m4v3_fp.lma` / `m4v3_tp.lma` are one 919.6 mm mesh each; not
  packed into `weapon_903.sff`, not loaded by `load_v3_weapon`.

### 5. Re-export, new evidence renders, checks run here

`m4v3_export.py` was re-run (exit 0, `source_unchanged True`); the manifest, data JSON and
header were regenerated; `m4v3_render_composed.py` rendered the five PNGs.

| Check | Result |
| --- | --- |
| Placement / slot / mesh check | `python3 game/tools/m4a1_v3/v3_compose_check.py` -> PASS: 17 modules placed, max delta 0.01 mm; one part per slot; no duplicate mesh |
| Same check, render kit | `--kit optic=AT103,reticle=CROSS` -> PASS, 26 meshes (base 8, parts 18), 8 modules |
| Export | `m4v3_export.py --src ref/test1.blend --out game/assets/m4a1_v3/out` -> exit 0, `source_unchanged True`, manifest `socket_overrides.Socket_Underbarrel = [75.1073, -11.1588, 0.0]`, `assembly_checks.tape_fit_mm` 9 bands |
| Reference blend | `ref/test1.blend` SHA-256 `8150e62c30e8f9501cf10faafd741068ea389605084ccfc0b5a6635f67925cf0`, 580564 bytes (unchanged) |
| Data mapping | `m4v3_gunsmith.py` -> 17 modules, mapped 17, new parts 1, errors 0 |
| Generator check | `gen_gunsmith.py --check` -> header matches data (14 slots, 72 platforms, 50 parts, 17 v3 modules, 14 v3 sockets) |
| V3 kit header selftest | `v3kit_selftest`: 3017 checks, 0 failed |
| Service tests | `python3 -m unittest test_gunsmith_v3 test_attachments` -> 13 tests, OK (budgets 20,000 / 14,000 / 3,000, atlases 2048 / 1024 / 256 unchanged) |
| Composed renders | 5 PNGs, 1440x810, mode RGB, 8-bit, no palette, dither off (flat background): base 236,761 B; full side 269,215 B; 3/4 356,151 B; FP 417,019 B; detail 513,124 B |

### 6. Evidence PNGs in git

Five 1440x810 PNGs, 8-bit RGB (Pillow mode RGB, no palette, full colour, about 0.24-0.51 MB
each), rendered from the composed modules by `m4v3_render_composed.py` (new; reads the
manifest, builds each module mesh from its LMA at its socket with the baked atlas, Cycles
CPU, 24 samples, denoise, dither off, opens `ref/test1.blend` read-only for lights and World
only):

| File | View |
| --- | --- |
| `docs/evidence/m4a1_v3/m4a1_v3_base.png` | base receiver module GS101 alone, side ortho |
| `docs/evidence/m4a1_v3/m4a1_v3_full_side.png` | full kit, side ortho, ortho width 0.99 m |
| `docs/evidence/m4a1_v3/m4a1_v3_full_3q.png` | full kit, three-quarter view, 60 mm lens |
| `docs/evidence/m4a1_v3/m4a1_v3_full_fp.png` | full kit, first-person framing, 33 mm lens, from the right shoulder behind the stock |
| `docs/evidence/m4a1_v3/m4a1_v3_detail_grip_mag.png` | full kit, close-up of the pistol grip and magazine, ortho width 0.40 m |

Kit (one module per slot): base GS101, muzzle AT204 (`muzzle_CAN`), magazine AT401
(`magazine_LONG`), stock GS141 (`stock_FIELD`), underbarrel AT302 (`underbarrel_ANGLE`),
rear grip GS131 (`rear_grip_TAPE`), optic AT103 (`optic_AT103`), reticle GS174
(`reticle_CROSS`). AT103 is an open reflex frame, so the orange cross reticle is visible
in the frame in the side, three-quarter and first-person views; the preview optic AT101 is
a closed tube and hides the reticle from the side.

The old 480x270 palette PNGs (`m4a1_v3_fp.png`, `m4a1_v3_tp.png`, `m4a1_v3_icon.png`,
`m4a1_v3_detail_optic.png`, `m4a1_v3_detail_reticle_cross.png`) are deleted in the same
commit; `m4a1_v3_base.png` is overwritten. The workspace-only module renders
(`m4v3_*.png`) are not in git.

### Windows commands

From the repository root, in PowerShell:

```
cd game
powershell -ExecutionPolicy Bypass -File .\Build-Frontborne.ps1
```

`Build-Frontborne.ps1` runs `Get-Source.ps1`, which unpacks upstream `9c3c278`, applies the
fork (`Apply-Fork.py`: every patch in `game/fork/patches` in sorted order, i.e. the earlier
fork patches first and then 2563-2573 in number order) and builds `bin\Frontborne.exe` and
`bin\FrontborneServer.exe` (Release, MSVC C++23). Export the V3 assets if
`game\assets\m4a1_v3\out` is empty, then pack them into the data folder. `build_m4a1_v3.cmd`
runs the export, `m4v3_gunsmith.py`, `gen_gunsmith.py`, the compose check (stops the build
on a placement defect or two parts in one slot) and the composed render:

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
