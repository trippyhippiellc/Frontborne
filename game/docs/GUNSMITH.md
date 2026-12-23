# Gunsmith: modular weapon parts

This round extends the existing attachment system (the four-slot optic/muzzle/underbarrel/magazine
kit from patches 0620-0659) into the 14-slot modular weapon system. There is no second attachment
system: the same `Attachments.hpp`, the same account `attachments` map, the same `effective_weapon`
path on the server and `my_weapon` path on the client, and the same Home "ATTACH" picker are used.

## What already existed (audit)

- `Shared/Game/Attachments.hpp`: `AttachDef` table, `sanitize_kit`, `attach_weapon` (old four
  slots: optic, muzzle, underbarrel, magazine; old classes like `AK_RIFLE` expanded per gun).
- `game/service/catalog_attachments.py`: Python copy of the same table, shop payload, ownership.
- `game/service/progression.py`, `progression_extra.py`: starter attachments and `save_loadout`.
- `Server/Source/Accounts.cpp`: stored `attachments` per weapon code with a generic slot loop.
- `Server/Source/Match.cpp`: `effective_weapon` applied the saved kit only when the cell still
  held the same gun; `take_account` loaded the kit per cell.
- `Server/Source/Modes.cpp`: Battle Royale strips the loadout at spawn; `br_take_crate` gives crate
  weapons with `Rearm`.
- `Client/Source/Game/Net/Session.hpp/.cpp`: `attach_kits` as `std::array<std::string, 4>` and
  hard-coded slot names.
- `Client/Source/Game/World/GameWorld.cpp`: `my_weapon` called `attach_weapon`; `Rearm` updated the
  gun but not its kit.
- `Client/Source/Game/Screens/Home.cpp` (assembled from `fork/home/Home.cpp.1..3`): four-row picker.

## Data model

`game/data/gunsmith_parts.json` (meta, slots, platforms) and the `game/data/gunsmith_parts_*.json`
part lists (`_at_a`, `_at_b`, `_gs`, `_v3`) together are the single source of truth.
`game/tools/gunsmith/gen_gunsmith.py` validates them and writes
`game/fork/devcontent/GunsmithParts.hpp` (copied to `Shared/Game/` by `Get-Source.ps1`).
`game/service/catalog_attachments.py` reads the same files. The consistency check runs
`gen_gunsmith.py --check` and compares the JSON and the header.

- 14 slots, in fixed wire and calculation order: `receiver`, `barrel`, `muzzle`, `handguard`,
  `underbarrel`, `rear_grip`, `stock`, `magazine`, `ammo`, `optic`, `reticle`, `laser`, `skin`,
  `charm`.
- `reticle`, `skin` and `charm` are cosmetic slots: their parts have no stat changes and do not
  count toward the gameplay part limit.
- Each part has `id`, `code`, `name`, `slot`, compatible base platforms (`platforms`, model ids
  such as `m4a1`, 72 platforms in total including the admin-only variants), percent stat changes,
  `asset` name, price, `colour`, `unlock_level` (data only; no unlock UI or gating yet).
- 50 parts: the existing 24 (AT101-AT406, ids 7001-7036) were converted to the new model and 25
  new M4A1 parts (GS101-GS192, ids 7101-7192) fill the new slots. GS174 Cross Reticle (id 7174,
  asset `gs_reticle_m4_cross`) is the 50th part: it was added for the M4A1 V3 export so all four
  reticles are selectable; it is cosmetic, changes no stats, and its price/unlock/colour are copied
  from GS173. Starters owned by every account: GS101, GS151, GS171, GS181.
- `part_limit` is 5. `mode_part_limits` is empty (an object of mode name to limit, e.g.
  `{"Battle Royale": 3}`, overrides a mode without recompiling).

## Stats

All part changes are percent deltas; positive always means better for the player (for ADS time and
reload time, positive = faster). Stats: damage, accuracy, recoil control, mobility, handling, ADS
time, reload time, magazine capacity.

`compute_gun_stats()` in `Shared/Game/Attachments.hpp` is the one calculation:

1. `sanitize_kit(base, kit, limit)` drops unknown parts, parts in the wrong slot, parts that do
   not fit the base platform, and gameplay parts past the limit. Cosmetic parts never count
   toward the limit. When a kit carries more gameplay parts than the limit, the parts in the
   later slots are dropped.
2. Percent deltas are summed per stat in fixed slot order and applied to the base **once**:
   damage and mobility grow (`base * (1 + pct/100)`), accuracy (spread), recoil control (kick),
   handling (draw time), ADS time and reload time shrink (`base / (1 + pct/100)`), magazine
   grows `round(base * (1 + pct/100))`.
3. Clamps: percent total -90%..+400%; damage 1..500; spread 0.005..30 deg; recoil up 0.005..20
   deg; recoil side 0..20 deg; move speed 0.5..1.3; draw time 0.05..3.0 s; ADS time
   0.20/3.0..0.20/0.25 s; reload time 0.1..10 s; magazine 1..999 rounds.
4. Rounding: floats to 0.001, magazine to a whole round.

`attach_weapon()` sanitizes once, calls `compute_gun_stats()` once, copies the result onto a
`WeaponDef` (other spread/kick fields follow the standing spread and upward kick ratios, reserve
ammo is `base.reserve + 3 * (magazine - base.magazine)`), then applies the non-stat extras
(zoom, scope image, firing sound) in the same slot order. Both the server (`Match::effective_weapon`)
and the client (`GameWorld::my_weapon`) use it.

## Loadout saving, validation and matches

- The account record stores `attachments[weapon_code][slot_id] = part_code`; every slot id from
  the JSON is accepted (the server loop in `Accounts.cpp` is generic over slot names).
- The service validates on save: part exists, slot matches, fits the weapon's platform, and the
  kit has at most `PART_LIMIT` (5) gameplay parts (cosmetics excluded). It rejects unknown or
  incompatible parts; the client cannot invent parts or stats.
- `MatchPlayer.attach` and `Spawn.attach` carry 3 cells x 14 slots = 42 u16; `Rearm` also carries
  the changed cell's 14 u16, so a Battle Royale crate roll or a pickup reaches the client with
  the same kit the server uses. Protocol is 39 (was 38).
- Match start loads the saved kit per cell and cleans it with the mode's limit.
  `Match::effective_weapon` cleans and applies the kit against the gun now in the cell in every
  mode, so the saved kit follows the same platform and the mode's limit is always enforced.
- Battle Royale has no loadout drop feature (BR strips the loadout at spawn). Instead, a BR
  weapon crate gives a soldier a gun with up to two random compatible gameplay parts
  (`roll_br_kit`, helper: `Loadout rifle crate` style loot); the kit is sent in `Rearm`. Bots get
  the plain gun.
- M4A1 V3 (`fork/devcontent/V3Kits.hpp`): kit save line format `m4v3|A006|slot=CODE|...` and the
  V3 kit message (`KitMsg`, 35 bytes) for the same protocol 40 attach arrays; see
  `game/docs/M4A1_V3_STEP_F.md`.

## Blender asset specification

No models are built in this round. The table below is the export contract for the Blender
pipeline for each part (`asset` field in `data/gunsmith_parts.json`).

- Each part is a separate asset named after the JSON `asset` field (for example `gs_barrel_m4_gs111`
  or `gs_optic_at101`); the exact name is in `data/gunsmith_parts.json` and `GunsmithParts.hpp`.
- Model in its own local space: forward **+X**, up **+Z**, right-handed, root object scale **0.001**
  as used by the existing M4A1 export.
- The base M4A1 (reference platform `m4a1`, item `A006`) carries the sockets; a part's origin sits
  on its socket and it is exported without the base gun.
- Required sockets on the base gun: `Socket_Optic`, `Socket_Muzzle`, `Socket_Underbarrel`,
  `Socket_Magazine`, `Socket_Stock`. The pipeline also reads the other sockets listed in the data
  (`Socket_Receiver`, `Socket_Barrel`, `Socket_Handguard`, `Socket_RearGrip`, `Socket_Laser`,
  `Socket_Charm`). Ammo type, reticle and skin have no socket (empty `socket`).

| Slot | Socket | First part asset | Code |
| --- | --- | --- | --- |
| Receiver | Socket_Receiver | `gs_receiver_m4_standard` | GS101 |
| Barrel | Socket_Barrel | `gs_barrel_m4_gs111` | GS111 |
| Muzzle | Socket_Muzzle | `gs_muzzle_at201` | AT201 |
| Handguard | Socket_Handguard | `gs_handguard_m4_gs121` | GS121 |
| Underbarrel | Socket_Underbarrel | `gs_underbarrel_at301` | AT301 |
| Rear Grip | Socket_RearGrip | `gs_rear_grip_m4_gs131` | GS131 |
| Stock | Socket_Stock | `gs_stock_m4_gs141` | GS141 |
| Magazine | Socket_Magazine | `gs_magazine_at401` | AT401 |
| Ammo Type | (none) | `gs_ammo_m4_standard` | GS151 |
| Optic | Socket_Optic | `gs_optic_at101` | AT101 |
| Reticle | (none) | `gs_reticle_m4_circle_dot` | GS171 |
| Laser | Socket_Laser | `gs_laser_m4_gs161` | GS161 |
| Skin | (none) | `gs_skin_m4_matte_black` | GS181 |
| Charm | Socket_Charm | `gs_charm_m4_gold_tag` | GS191 |

## Not done in this round

- The M4A1 V3 export (see `game/docs/M4A1_V3.md`, `M4A1_V3_STEP_F.md`) supplies exported LMA/DDS
  modules and generated tables (`GunsmithParts.hpp` `kV3Sockets`/`kV3Modules`, `fork/devcontent/V3Kits.hpp`:
  placement, kit save format, kit message). The fork client does not load them yet: the model loader
  and draw code is upstream. Other parts still change data/stats only and are shown as names, colours
  and effect text in the picker.
- `unlock_level` is data only (no unlock UI or gating).
- BR has no dedicated loadout drop; BR crates roll random parts instead.
- The Windows client was not compiled here (see the README for the build steps).
