# Frontborne soldier look v3: selectable operator skins (patches 2180-2219)

The four modern soldier looks of `game/devconsole/sample_soldier_v3` (round 1420-1459) are now
real, selectable operator skins in the game. They are **new looks**, not a replacement: the
default look (LOOK01, Frontborne Night) and every shipped force model are unchanged.

## The looks

| Look | Code | Look id | Catalog id | Price (coins) | Model folder | Sample LMA | Tris |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: |
| Standard V3 | LOOK07 | 7 | 8107 | 900 | `sf_c_v3standard` | `frontborne_soldier_v3.lma` | 21,032 |
| Recon V3 | LOOK08 | 8 | 8108 | 1000 | `sf_c_v3recon` | `frontborne_recon_v3.lma` | 18,888 |
| Heavy V3 | LOOK09 | 9 | 8109 | 1500 | `sf_c_v3heavy` | `frontborne_heavy_v3.lma` | 24,108 |
| Urban V3 | LOOK10 | 10 | 8110 | 1200 | `sf_c_v3urban` | `frontborne_urban_v3.lma` | 21,976 |

Each look has a name, a short description (on its Customize card and info line), a set of swatch
colours, and a model reference: `LookDef::model` in `Shared/Game/Cosmetics.hpp` names the force
archive folder (`v3recon` -> `sf_c_v3recon` in `force_900.sff`). All four use the same 51-bone
Delta biped skeleton as the shipped soldier (node names, parents and bind transforms identical;
`delta_skeleton.json`), 1024 x 1024 textures and per-vertex skin weights (1-3 influences).

**Prices and ownership.** The four looks have no play condition: they are not granted by rank,
kills, wins or headshots. They are bought with coins in the shop (`/v1/shop/buy` with the code
or the numeric id) and equipped in Home > Customize, through the same account paths
(`catalog_cosmetics.py`, `progression.py`, `/v1/loadout`, `owned_looks`/`look`) as LOOK01-LOOK06.
The starter look LOOK01 is still the only free and default look.

## Install on the owner's PC

From the repo root (real data folder):

```powershell
py -3 game\tools\soldiermodel\install_soldiers.py --data C:\path\to\play-soldier-front\data
py -3 game\tools\soldiermodel\install_soldiers.py --data C:\path\to\play-soldier-front\data --check
```

`--data` also accepts `bin`, the game root or the `play-soldier-front` folder. The script:

1. builds any missing v3 sample files (`devconsole\sample_soldier_v3\build_v3.py --look <look>
   --no-export`, about 1.5 min per look, Python standard library only),
2. reads the template force **delta** from the shipped force archives: its `*_bone` rig file, its
   worn-gear accessories (`sf_o_delta_*`) with their `_point` mount files and textures. If the
   data folder has no `delta` character folder, or the sample folder is missing, it stops with a
   clear message. Nothing in the shipped archives is changed,
3. writes **one** new archive, `<data>\force\force_900.sff` (higher number than every shipped
   force archive, so the game reads it first and finds four new character folders):
   - `sf_c_v3<look>/sf_c_v3<look>_bone.lma` (the delta rig file),
   - `sf_c_v3<look>/sf_c_v3<look>_body.lma` (the v3 body; only its mesh node is renamed
     `<folder>_body`, geometry, rig and weights are unchanged),
   - `sf_c_v3<look>/fb_<look>_*.png` (that look's own textures),
   - `sf_c_v3<look>/sf_o_delta_*` (copies of the delta gear accessories and their point files),
   - the textures all looks share (`fb_v3_face`, `fb_v3_skin`, `fb_v3_pads`, `fb_v3_boots`) and
     any gear texture once at the archive root (`force/<name>.png`), where `sf::Materials` finds
     them by layer name,
4. reads the archive back and prints the file count and size.

The install is **idempotent**: the archive bytes are deterministic and the script skips the
write when they are already equal. Delete `force_900.sff` to remove the looks.

**Size.** The 1024 x 1024 textures are re-saved as 256-colour palette PNGs (the same resolution,
about 4x smaller; cached beside each source PNG as `<stem>.p256.png`, about 15 s per texture the
first time). The archive is **9.7 MB** (target under 20 MB). `--full-colour` keeps the original
RGBA PNGs (about 30 MB). The first run takes about 5-6 minutes (samples + palette cache); later
runs take a few seconds.

## What changed in the game

| Patch / file | What |
| --- | --- |
| `fork/devcontent/Cosmetics.hpp` (`Shared/Game/Cosmetics.hpp`) | `LookDef::model` and `LookDef::desc`; rows LOOK07-LOOK10; `look_model(id)` helper |
| 2180 `Client/Source/Game/Render/WorldRenderer.cpp` | a look with its own model is not recoloured by `StyleLook` |
| 2181 `Client/Source/Game/World/GameWorld.hpp` | `load_force_model(force, parts, look)`, `look_of(force, parts, look)` |
| 2182 `Client/Source/Game/World/GameWorld.cpp` | the look id is part of the look key and picks the look's own character folder; loaded once per match (the existing `force_models_` cache) and hit-tested apart (`hit_meshes_`) |
| 2183 `Client/Source/Game/World/Objectives.cpp` | passes `p.op_look` at the respawn look update |
| 2184 `Client/Source/Game/Render/ModelStage.hpp` | `live`/`loading`/`failed`/`request`/`look_key` take the look id |
| 2185 `Client/Source/Game/Render/ModelStage.cpp` | loads the previewed look's own body for the Customize 3D preview |
| `fork/home/Home.cpp.3`, `fork/devcontent/UiLayout.hpp` | Customize picker shows all ten looks (two columns, five compact rows, description line), asks the stage for the chosen look's model |
| `game/service/catalog_cosmetics.py`, `catalog.py` | four buy-only looks (ids 8107-8110, prices above); `unlock_met` no longer hands out looks with no play condition; `catalog.py` re-exports `LOOKS`/`CAMOS` |
| `game/tools/soldiermodel/install_soldiers.py`, `check_soldiers.py` | installer (+ `--check`, `--full-colour`) and self-test |

**Protocol: no bump by this round.** The look id already travels as `MatchPlayer.look` and
`Spawn.look` (`u8`, patches 1060-1061; it has been in the protocol since look 8101-8106). This
round does not change `kProtocolVersion` (it is 38 on `main` after the Free-for-All round set it
from 37 to 38). The service profile
maps the record's `look` code with `look_from_code`, so LOOK07-LOOK10 flow to the server and to
every client in the match without a new field. A client without these four rows in its table
draws the old recolour instead (or no look); every player of this release sees the chosen body.

**How it is drawn.** For self and for every remote player, `GameWorld` builds the look key from
`force`, worn parts and the operator look (`look_of(force, parts, op_look)`). When the look has
its own model, `load_force_model` loads `sf_c_<look model>` from the force archives instead of
the force's model, on the same rig and with the same worn gear list (`worn`). The body is used in
third person, spectate and the kill cam; hit boxes and the knife arc come from the same model
mesh (`hit_meshes_`, keyed by the same look key). First-person arms and your gun are unchanged.
The model is loaded on the match loader thread, once per look key per match, and cached in
`force_models_`; the default look adds no per-frame work. The Customize preview uses the same
`ModelStage` soldier cache with the look id appended to its key.

**Gear.** The 51 bone names are identical to the shipped Delta rig, so every clip (`motion/`)
drives all four bodies by name. Worn gear parts of the player's force keep working: accessories
`sf_o_delta_*` and their `_point` mount files are copied into each look folder, so
`sf::load_force` mounts them on the same bone names (a shipped part/body piece of the force has no
matching piece in the v3 folder and is skipped, because the v3 body is one complete mesh).

## Checks done here (Linux, Python 3.12, g++ 13.3)

- `python3 game/tools/soldiermodel/check_soldiers.py --tree <prepared tree>`: **186 checks,
  0 failures**. Covers: install twice byte-identical (idempotent), `install_soldiers.check`,
  DataIndex/`force_sets` finds all four folders, 52 nodes with all 51 Delta bone names, texture
  for every material layer, shared textures at archive root, archive 9.7 MB (< 20 MB), gear
  accessory + mount point + texture copied, missing template force fails clearly, Cosmetics.hpp
  rows (id, name, colours, price, model, desc), no id/code collisions, old looks and default
  unchanged, catalog entries (ids, codes, names, prices, colours, buy-only), `unlock_met` never
  grants the V3 looks by play, and the prepared-tree wiring (protocol fields, GameWorld,
  Objectives, ModelStage, WorldRenderer, UiLayout, Home).
- Real game loader check (g++ 23, `Shared/SF/Data.cpp` + `Shared/SF/Model.cpp` +
  `Shared/SF/Lma.cpp` and the vendored SFSDK data readers) on the installed synthetic archive:
  `sf::discover_forces` + `sf::load_force` loads all four looks (bones/meshes/materials, no
  missing rig bone, every material texture resolves); loading with worn gear
  `sf_o_delta_helmet` adds the accessory and binds it to `Bip01 Spine2` (weights 255).
- `g++ -std=c++23 -fsyntax-only -Wall -Wextra` on `WorldRenderer.cpp`, `ModelStage.cpp`,
  `GameWorld.cpp`, `Objectives.cpp`, `Home.cpp`: clean (one pre-existing warning in
  `Screens.hpp`, not from this change).
- Self-tests on the prepared tree: `hud_v2_selftest` **1864/1864**, `ui_layout_selftest`
  **4288/4288**, `feedback_selftest` **127/127**, `combat_selftest` **47/47**.
- `game/service`: `python3 -m unittest discover -s . -p 'test_*.py'`: **51 tests, OK**
  (`test_cosmetics` 6 tests, including the new V3 buy-only/equip test).
- Fresh tree from `main` (`3ff7389`, after the Free-for-All round) + pinned upstream base + the
  Get-Source copies + `Apply-Fork.py`: **all patches apply cleanly** (exit 0, 451 files written,
  including 2065/2066 and 2180-2185 and 2220-2234). On that fresh tree: `check_soldiers.py
  --tree` **186/186**, syntax check of the five touched C++ files clean, the four self-tests pass
  with the counts above, service tests 51 OK.
  (At the older main `94fc811` the chain stopped at other rounds' patches 2065/2066; fixed on
  later main by the perf round 2.)

## Not verified / limits

- **Not built or run on Windows / MSVC and not viewed in the game.** The D3D11 renderer, the
  Customize screen at 1600x900/1280x720, the 3D preview, and the in-match look of the four bodies
  were not seen. The layout self-test checks rectangles only.
- **Not tried with the real shipped data.** The synthetic data has the delta folder with one
  accessory; the real `sf_c_delta` folder's bone file name (`.lma` or `.fxa`) and its accessory
  set were not available here. If a shipped delta accessory uses piece names other than
  `sf_o_delta_*`, or the delta folder is absent, `install_soldiers.py` prints what is missing;
  check `--check` output and the `sf_c_v3*` folders after install.
- **Gear fit on the v3 bodies is unverified.** Accessories mount by bone name on the same rig,
  but a shipped helmet/pack made for the older Delta silhouette may sit differently on the new
  body. Body pieces (upperbody/lowerbody) of a force are not overlaid on the v3 body.
- **Textures are palette PNGs (256 colours)** by default to stay under 20 MB; `--full-colour`
  gives the original RGBA textures. Neither was viewed in the game.
- **Poses with real motion clips** were not rendered here (no shipped `force/motion` data).
- Other players must run a client with this round (looks LOOK07-LOOK10 in `Cosmetics.hpp`);
  no protocol version change is needed (the look id rides the existing `u8 look` field).
