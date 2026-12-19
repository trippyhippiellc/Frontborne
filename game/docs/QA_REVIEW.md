# QA review, rounds 1700-2156 (patches 2260-2299)

Date: 2026-12-19. Reviewed on `main` at `431db2d3` (after the soldier-skin and Free-for-All patches
landed). Patch numbers used by this review: **2260** and **2261** only. No patch in 2180-2199 or
2220-2259 was changed.

## Fresh tree result

The pinned OpenSF base (`9c3c278dea08123c8a09a86f727b7e836c855f57`) was extracted, the Get-Source
copy list was repeated (252 base files, Home.cpp joined from 3 parts, 22 `fork/devcontent` files to
`Shared/Game/`, `LanDiscovery.hpp` to `Shared/Game/`, `Hosting.hpp/.cpp` to
`Client/Source/Game/Net/`, `Servers.cpp` joined from 3 parts, `Transitions.cpp`), then:

```
python3 fork/Apply-Fork.py .
```

Result: **exit 0, 452 files written, 0 failed hunks, 0 missing targets**, 453 patches on `main`
(including 2260 and 2261). `tools/gen_audio.py` and `tools/audio_music.py` then generated all WAVs.
Synthetic data was made with `mkdir -p data/area data/lobby` and `tools/mapgen.py --all --install`.

## What was run and what passed

All self-tests were compiled with g++ 13 (`-std=c++23`, `-O2`) on Linux in the fresh tree.

| Test | Result |
|---|---|
| `hud_selftest` | 54 checks, 0 failed |
| `rules_selftest br_maps.cfg` | 44 checks, 0 failed |
| `matchrules_selftest` | 69 checks, 0 failed |
| `weaponmotion_selftest` | 45 checks, 0 failed |
| `deathcam_selftest` | 60 checks, 0 failed |
| `ui_layout_selftest` | 4288 checks, 0 failed |
| `hud_v2_selftest` | 1912 checks, 0 failed (was 1864; 48 new throwable-row checks) |
| `feedback_selftest` | 127 checks, 0 failed |
| `transitions_selftest` | 1000 checks, 0 failed |
| `online_selftest` | 19 passed, 0 failed |
| `gunpack_selftest` | 32 checks, 0 failed |
| `perf_selftest` | 244 checks, 0 failed |
| `perf_round2_selftest` | 12 checks, 0 failed |
| `minimap_selftest` | 70 checks, 0 failed |
| `smooth_selftest` | 26 checks, 0 failed |
| `movement_selftest` | 76 checks, 0 failed |
| `options_selftest` | 79 checks, 0 failed |
| `keybinds_selftest` | 256 checks, 0 failed (was 4 failed, see below) |
| `aimassist_selftest` | 57 checks, 0 failed |
| `combat_selftest` | 47 checks, 0 failed |
| `bot_modes_selftest` | 92 checks, 0 failed |
| `ffa_selftest` (new on `main`) | 79 checks, 0 failed |
| `hitbox_selftest` | 46 checks, 0 failed |
| `grenade_selftest` | 59 checks, 0 failed |
| `throwables_selftest` | 94 checks, 0 failed |
| `tools/map_nav_test` (7 synthetic maps) | 58 checks, 0 failed |
| `tools/mapload_test` (7 synthetic maps) | 4 maps OK, 3 maps fail only on missing texture `Texture\SF_M_ETC\water.tga` |
| `tools/gunmodel/check_guns.py --tree <tree>` | 197 checks, 0 failures (2.25 MB archive, idempotent re-run) |
| `tools/audio_check.py` | all checks passed |
| `tools/audio_check2.py` | all checks passed |
| `tools/maplayout_check.py` | all 7 maps OK |
| `python3 -m unittest discover -s service -p "test_*.py"` | 51 tests OK (92 s) |
| `python3 fork/consistency_check.py` (new) | 313 checks, 0 failed |
| `g++ -std=c++23 -fsyntax-only` on 118 source files | 118/118 passed |

Not syntax-checked: Windows/Android-only files (`Client/PC/main.cpp`, `Client/Desktop`,
`Client/Android`, `Window*.cpp`, D3D11/D3D12/GLES backends, `CrashHandler.cpp`, `Embedded.cpp`) and
the fork duplicate copies (`fork/online/*.cpp`, `fork/transitions/Transitions.cpp`). No MSVC build
and no game launch were done.

## Bugs found and fixed

1. **Keybinds self-test broke after throwables round 2.** `Action::ThrowCycle` now defaults to `J`,
   so the test's use of `J` as a free key returned `Swapped` instead of `Bound` at 4 checks, and the
   save/load check expected `BigMap == J` after binding it to the free key. Fixed in
   `fork/keybinds_selftest.cpp` by using `L` as the free key (5 lines). Result: 256/0.
2. **Throwable HUD rows overflowed below the ammo plate and the safe margin (real layout bug).**
   `World/Hud.cpp::draw_frag_hud` drew FRAG/SMOKE/FLASH counts and the cycle hint at
   `y0 + 44 + 15*k` with fixed pixels. With ammo `y0 = H - 112`, the fourth row sat at `H - 23`
   and left the 18-unit safe margin (`H - 18`) and the canvas. Fixed with small shared constants
   (`kThrowRowPitch = 15`, `kThrowRowLift = 68`, `kThrowRowCount = 4`) in `Shared/Game/HudFeedback.hpp`
   (patch **2260**) and scaled placement above the ammo plate:
   `y = y0 - (kThrowRowLift - kThrowRowPitch * k) * s`, right edge `x1 - 18*s` (patch **2261**).
   The last row now ends at `y0 - 11*s` (11 units above the plate). `hud_v2_selftest` now checks
   the row count, the gap below the right column and that every row stays between the safe margin
   and the ammo plate on all layout cases (+48 checks).
3. **Stale current-facing docs fixed.**
   - `README.md`: patch count 83/432 -> **453**; protocol 37 -> **38** (Free-for-All raised
     `kProtocolVersion` to 38 while this review ran); handshake check number 37 -> 38.
   - `docs/KEYBINDS.md`: added `ThrowCycle` (`bind_throw_cycle`, default J); corrected `ThrowFrag`
     row/default text.
   - `docs/MINIMAP.md`: `M` is `Action::BigMap` / `bind_br_map`, default M and rebindable (not
     "fixed, not bound").
   - `docs/BOTS.md`: removed two stale "No protocol change (stays 28)" lines; now notes protocol
     was 28 then and current is 38.
   - `docs/MOVEMENT.md`: protocol 28 -> 38.
   - `docs/THROWABLES.md`, `fork/FRAG.md`: notes that their 37 protocol text is historical and
     current is 38; Options/keybind and "above the ammo plate" wording.
   - `docs/HUD.md`: radar/team-list boxes updated to the 224 radar box and y 254 roster; added the
     throwable rows; test count note updated to 1912.
   - `docs/SWEEP3.md`: "Later state" note updated to protocol 38, 453 patches, 22 devcontent files,
     new tests including FFA.
   - `fork/README.md`: added rows for Minimap, Perf, Perf round 2, Gunpack, Map nav, FFA; added
     `-Ivendor/stb` to Frag/Throwables; documented `check_guns.py`, `consistency_check.py` and
     service tests; map load note needs `area/` and `lobby/`.
4. **No automated cross-round check existed.** Added `fork/consistency_check.py` (313 checks) and
   wired it into `fork/README.md`. It checks the protocol value across code and current docs,
   devcontent vs `Get-Source.ps1`, unique patch prefixes and valid patch targets, README patch
   count, `Sounds.hpp` enum vs `kCues` vs both manifests vs WAV files, 88 weapon rows unique ids /
   codes / models vs the service catalog (including the six new A601-A606 guns' SP/100 coin price
   and slots), every `kActions` key in KEYBINDS, HUD throw-row constants, throwable spawn resets /
   alive-phase guards / live caps, and BotNav fixed-array and empty-graph guards.

## Cross-checks that needed no code change

- Protocol is one value in code: `Rules.hpp` `kProtocolVersion = 38` (patch 2220).
- All 22 `fork/devcontent/` files are in the `Get-Source.ps1` copy list and in the prepared tree.
- `Sounds.hpp` has 98 cues, `Sounds.cpp` has 98 `kCues`, manifests have 74 + 24 cues, all 98 ids
  agree (ignoring the digit-underscore spelling differences such as `shot_rifle2` vs
  `announce_countdown_10`), and every WAV exists.
- Patch prefixes are unique; only historical letter suffixes (`0088`, `0100`, `0141`, `0144`) and
  the intentional `2066` / `2066b` split exist; sorted order applies `2066-` before `2066b-`.
- Throwables: `spawn()` resets frags, smokes, flashes, cook state and blind state for every mode and
  respawn; `on_*_action` rejects non-Live phases, dead, downed, left and observer players; smoke and
  flash reject zero count; live cap 16 and per-player cap 2 are enforced; `clear_frags` clears live
  objects and blind state. Bounds are u8-safe. S&D freeze still lets a throw happen but suppresses
  its effect, as `throwables_selftest` expects.
- `BotNav.hpp`: node/link/degree fixed arrays have guards (`kMaxNodes 4096`, `kMaxLinks 32768`,
  degree cap 12); `plan()` returns false on an empty graph; `Bots.cpp` keeps the NavFollower
  fallback.
- Six pack guns: ids 82-87, codes A601-A606, models, names, classes, slots and SP/coin prices match
  between `Rules.cpp`, `docs/WEAPONS.md`, the service catalog and the gun installer check.

## Found but left alone

- `mapload_test` on synthetic data fails 3 of 7 maps only on `missing textures` =
  `Texture\SF_M_ETC\water.tga`. `tools/mapgen.py` texgen deliberately skips `water.tga` as a
  shipped texture, and the shipped archives are not present in this Linux tree. All other map
  checks pass and `map_nav_test` passes all 7 maps. Not a code bug.
- Historical round documents keep the test counts and protocol values of their own round
  (`docs/FEEDBACK.md`, `docs/MINIMAP.md`, `docs/PERF.md`, `docs/TRANSITIONS.md`, `docs/SOLDIERS.md`,
  `docs/THROWABLES.md` section heading "Protocol (37)", `docs/SWEEP3.md` original table). They are
  snapshots, not current claims; current values are in `README.md`, the current-facing notes above,
  and this file.
- S&D freeze/reject and observer rules were not changed: current behavior matches the throwables
  self-test and docs.
- No balance number, price, damage, radius, fuse or timing was changed. No rendering mode, Home or
  launcher layout was changed.
- The service unit test log prints one expected `Admin token file not found` message from its own
  negative test; the run still ends `OK`.

## Not verified

- No Windows/MSVC compile, link, `Frontborne.exe` or `FrontborneServer.exe` build. `Client/PC/main.cpp`
  and the Windows/Android backends were not syntax-checked here.
- No game launch, menu, HUD render or play test. The HUD throwable-row fix is checked by the layout
  self-test and source syntax only; it was **not viewed in a rendered window**.
- WAVs were checked for existence, manifest agreement and `audio_check*.py` rules; they were not
  listened to.
- Synthetic map data only. Real shipped data archives were not available here.
