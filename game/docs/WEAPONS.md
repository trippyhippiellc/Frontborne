# Frontborne pack weapons: VIPER V9, BREACHER 12, LONGSHOT X7, BULWARK MG, POCKET-9, KESTREL BP-5

Patches **2020-2023** (fork chain on `main`). These six guns were samples in
`game/devconsole/samples/guns_*` (round 1380-1419). They are now first-class weapons: their models
are in the weapon data archive, their stats are in `Shared/Game/Rules.cpp`, they have their own
gunshot cues, they are in the shop catalog with a price, and they can be picked in a match, in
the loadout and in the armory/inventory viewers.

## What changed

| Patch | File | What |
| --- | --- | --- |
| 2020 | `Shared/Game/Rules.cpp` | six rows (ids 82-87, codes A601-A606) and one stat block per model |
| 2021 | `Client/Source/Game/Audio/Sounds.hpp` | six `Cue` values: `ShotViper`, `ShotBreacher`, `ShotLongshot`, `ShotBulwark`, `ShotPocket`, `ShotKestrel` |
| 2022 | `Client/Source/Game/Audio/Sounds.cpp` | six `kCues` rows for `shot_viper.wav` ... `shot_kestrel.wav` |
| 2023 | `Client/Source/Game/World/MatchAudio.cpp` | `MatchAudio::fire` picks the gun's own cue (attachment variants, pitch and distance falloff work as before) |

Repo files (not patches):

- `game/tools/gunmodel/install_guns.py` - installs the six models and textures into
  `<data>/weapon/weapon_900.sff`; also `--check`.
- `game/tools/gunmodel/check_guns.py` - self-test (installer, archive, Rules patch, catalog,
  audio).
- `game/fork/gunpack_selftest.cpp` - C++ self-test of the six weapon rows and stats.
- `game/tools/audio_extra.py` + `game/audio/manifest.json` - six new shot cues.
- `game/service/catalog.py` - six shop entries (ids 65-70 in the list = weapon ids 82-87).

No existing gun row, model or default was changed or replaced. No protocol change: the new ids
(82-87) are base roster ids below `kFirstPackWeapon`, carried in the existing `u16` weapon id. No
new archive key replaces an existing one; `weapon_900.sff` is one extra file with new folders.

## Stats

All numbers are in `Shared/Game/Rules.cpp` (patch 2020). The six guns have no Soldier Front
`weapon.kst` row, so the class base (`Shared/Game/Combat.hpp` `base_for`) is kept and every number
below is set on top of it. Recoil pattern: each gun uses the fixed per-class pattern
`combat::recoil_pattern_x` of its class, scaled by its own `recoil_side`.

| Gun | Id | Code | Class | Slot | Mode | Damage | Pellets | RPM | Mag / reserve | Reload | Draw | Range / falloff start / min | Spread stand / crouch | Recoil up / side | Move | ADS speed / zoom |
| --- | ---: | --- | --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- | --- | ---: | --- |
| VIPER V9 | 82 | A601 | Smg | Primary | auto | 20 | 1 | 980 | 32 / 128 | 2.0 s | 0.35 s | 4500 / 1200 cm / 0.55 | 0.34 / 0.20 | 0.18 / 0.10 | 1.02 | 1.10 / 1.15 |
| BREACHER 12 | 83 | A602 | Shotgun | Secondary | semi (pump) | 24 x 8 | 8 | 70 | 6 / 30 | 3.8 s | 0.75 s | 2800 / 600 cm / 0.22 | 2.4 / 1.9 | 1.15 / 0.22 | 0.88 | 0.95 / 1.05 |
| LONGSHOT X7 | 84 | A603 | Sniper | Primary | bolt | 200 | 1 | 40 | 5 / 25 | 3.4 s | 1.0 s | 15000 / 9000 cm / 0.90 | 2.0 / 1.4 | 1.6 / 0.24 | 0.82 | 0.90 / 12x scope |
| BULWARK MG | 85 | A604 | MachineGun | Primary | auto | 28 | 1 | 700 | 150 / 300 | 5.5 s | 1.15 s | 9500 / 3200 cm / 0.72 | 0.40 / 0.20 | 0.26 / 0.14 | 0.74 | 0.82 / 1.0 |
| POCKET-9 | 86 | A605 | Pistol | Secondary | semi | 31 | 1 | 430 | 15 / 60 | 1.6 s | 0.25 s | 4800 / 1600 cm / 0.60 | 0.30 / 0.18 | 0.38 / 0.15 | 1.08 | 1.25 / 1.05 |
| KESTREL BP-5 | 87 | A606 | Rifle | Primary | auto | 27 | 1 | 660 | 30 / 90 | 2.3 s | 0.50 s | 9500 / 3500 cm / 0.74 | 0.08 / 0.045 | 0.30 / 0.14 | 0.94 | 1.15 / 1.20 |

Head multipliers: 2.6 (VIPER, POCKET-9), 2.0 (BREACHER 12), 2.5 (LONGSHOT X7, KESTREL BP-5),
2.4 (BULWARK MG). Leg multipliers: 0.8 (VIPER, BULWARK, POCKET), 0.85 (BREACHER), 0.35 (LONGSHOT),
0.75 (KESTREL). LONGSHOT X7 is scoped (`zoom 12`, `scope2.bmp`, base `scope_move 1.5`, one zoom
step) with `bolt_time 1.15 s`. Attachments fit by class as before (`attach_class`).

Roles: VIPER is the fastest SMG with the lowest kick and short falloff; BREACHER is the 8-pellet
pump gun with heavy close damage and slow cycle/reload; LONGSHOT is a bolt sniper that kills in
one upper-body hit; BULWARK has a 150-round box, wide bloom and slow movement and ADS; POCKET-9
draws fastest and hits medium-hard at close range; KESTREL is a balanced bullpup rifle with a
tight standing cone and fast ADS.

## Prices (shop)

| Gun | Code | Coins (`catalog.price`) | SP (`catalog.sp_price`, `Rules.cpp price`) |
| --- | --- | ---: | ---: |
| VIPER V9 | A601 | 1200 | 120000 |
| BREACHER 12 | A602 | 1800 | 180000 |
| LONGSHOT X7 | A603 | 3200 | 320000 |
| BULWARK MG | A604 | 3000 | 300000 |
| POCKET-9 | A605 | 800 | 80000 |
| KESTREL BP-5 | A606 | 2200 | 220000 |

Coins = SP / 100, same rule as the old catalog entries. Starter kit codes are unchanged
(`A006`, `A002`, `K001`, `A010`).

## Sounds

Six new cues in `game/tools/audio_extra.py` (`shot_viper`, `shot_breacher`, `shot_longshot`,
`shot_bulwark`, `shot_pocket`, `shot_kestrel`), 22.05 kHz mono 16-bit, one per gun, sized
13-34 KiB each. `tools/gen_audio.py` writes the WAVs and `game/audio/manifest.json` (the manifest
is committed; WAVs are generated on the owner's PC by Get-Source / the generator, same as before).
`MatchAudio::fire` uses the gun's cue in all three paths (attachment variant, own archive row,
class fallback) so each gun sounds like itself.

## Install on the owner's PC

From the repo root or `game\` (real data folder):

```powershell
py -3 game\tools\gunmodel\install_guns.py --data C:\path\to\play-soldier-front\data
py -3 game\tools\gunmodel\install_guns.py --data C:\path\to\play-soldier-front\data --check
```

`--data` also accepts `bin`, the game root or the `play-soldier-front` folder. The script reads
the templates `mp5, m870, awp, m249, glock23, aug` from the existing weapon archives and needs
them to be present in the data folder. It writes one file, `<data>\weapon\weapon_900.sff`
(2.25 MB with the synthetic test data; LMA + PNG about 0.5 MB per gun plus the borrowed
rig/hands/clips/config), and skips the write when the bytes are already equal. Delete that one
file to remove the guns.

## Checks done here (Linux, Python 3.12, g++ 13.3)

- `python3 tools/gunmodel/check_guns.py --tree <prepared tree>`: **197 checks, 0 failures**.
  Covers: install twice byte-identical (idempotent), `install_guns.check`, all six folders found
  by `DataIndex`/`weapon_sets` with LMA (material layer `sf_a_g_<id>`, mesh), PNG, rig, hands,
  clips, `.sfc`, `.sfm`; Rules patch rows and stat blocks; catalog ids/codes/models/slots/classes/
  prices; manifest, `Sounds.hpp`, `Sounds.cpp`, `MatchAudio.cpp` cue wiring.
- `gunpack_selftest` built against the prepared tree: **32 checks, 0 failures** (rows, ids, codes,
  models, classes, slots, `weapon_by_model`, positive stats, roles, old guns unchanged).
- `tools/audio_check.py` and `tools/audio_check2.py` run in a prepared tree layout: see the
  report in the commit message (cue table, enum and manifest match).
- `game/service` tests: `python3 -m unittest discover -s . -p 'test_*.py'` passes.
- Fresh-tree check: upstream base + repo `game/` copies + `python3 fork/Apply-Fork.py` applies
  all patches including 2020-2023.

## Not verified / risks

- Not built on Windows (MSVC 2022) and not run in the game here; no shipped data pack here, so
  the synthetic data test proves the code path, not the real template archive contents.
- First-person pose, hand placement, ADS/sight alignment and reload/fire clips reuse the paired
  templates (`.sfc`, rig, hands, clips). Check the six guns in-game and adjust `view_eye` or the
  copied `.sfc` if a sight sits off-centre. The LONGSHOT uses `scope2.bmp` with `zoom 12`.
- The new shot WAVs were generated and checked for format, length and peak; they were not
  listened to in the game.
- Bots still use the starter loadout; the new guns enter Battle Royale loot/supply tables
  automatically through the `weapons()` loop. No special bot loadout was added.
