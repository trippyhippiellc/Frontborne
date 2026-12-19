# Frontborne optional content: one-step install and preflight

The optional content packs live in the game data folder:

- generated maps: `area\area_900.sff`, `area\area_901.sff` (map texture pack) and `frontborne\*`
- pack guns (VIPER V9, BREACHER 12, LONGSHOT X7, BULWARK MG, POCKET-9, KESTREL BP-5):
  `weapon\weapon_900.sff`
- soldier looks (Standard V3, Recon V3, Heavy V3, Urban V3): `force\force_900.sff`

All three installers write only their own higher-numbered archives. They never delete or edit a
shipped game file. The game reads the higher-numbered archives first.

## One-step command

From the repository root on Windows:

```powershell
py -3 game\tools\install_all.py
```

From the `game\` folder (the same thing):

```powershell
py -3 tools\install_all.py
```

`--data` defaults to `game\bin\data` (the `game\bin\data` junction points at
`play-soldier-front\data` when the play kit already downloaded the data). To use another
folder:

```powershell
py -3 game\tools\install_all.py --data C:\path\to\play-soldier-front\data
```

Other options:

```powershell
py -3 game\tools\install_all.py --check                         # verify only, change nothing
py -3 game\tools\install_all.py --only maps,guns,soldiers       # select steps
py -3 game\tools\install_all.py --check --quiet                 # no output; use the exit code
```

The default data folder must exist. If `game\bin\data` is missing, the script stops with a clear
message and asks for `--data`. The script detects Python through `py -3` and falls back to
`python`. It uses the Python standard library only.

Steps run in this order: `maps`, `guns`, `soldiers`. A step is skipped with a note when its
installer, its sample data, or its required template data is not present. A skipped step is not
a failure. The exit code is **0 only when no step failed**.

Optional future installers are found automatically when a script exists at
`game\tools\<name>\install*.py` (for example `game\tools\gunremake\install_remakes.py`). The
step name is the folder name (`gunremake`). Such a script must accept `--data <folder>` and
should accept `--check`. It must write only its own new archive(s).

## Per-step commands

From the repository root (use the same `--data` folder as above):

```powershell
# 1. Generated maps (area_900.sff, texture pack area_901.sff, frontborne\*)
py -3 game\tools\mapgen.py --all --install game\bin\data

# 2. Pack guns (weapon_900.sff)
py -3 game\tools\gunmodel\install_guns.py --data game\bin\data

# 3. Soldier looks (force_900.sff)
py -3 game\tools\soldiermodel\install_soldiers.py --data game\bin\data
```

These commands still work on their own exactly as before. `mapgen.py` has no `--check` flag;
`install_all.py --check` checks its installed files directly. `install_guns.py` and
`install_soldiers.py` have their own checks:

```powershell
py -3 game\tools\gunmodel\install_guns.py --data game\bin\data --check
py -3 game\tools\soldiermodel\install_soldiers.py --data game\bin\data --check
```

## Build and play scripts

- `Build Frontborne.cmd` / `Build-Frontborne.ps1`: after a successful CMake build, the script
  runs `game\tools\install_all.py` against the default data folder. If the install fails, it
  prints a warning and still reports `BUILD OK`; the build result is not hidden. The scripts
  detect `py -3`, then fall back to `python`. There is no `pause`.
- `Play Frontborne.cmd`: before the launcher opens, it runs
  `install_all.py --check --quiet`. If exit code is not 0, it prints one warning line and still
  starts the launcher. The game is not blocked.

## Where each archive goes and how to uninstall it

Uninstall by deleting only the files the installer added. Do not delete shipped archives such
as `area_001.sff` .. `area_047.sff`, `weapon_001.sff` .., `force_001.sff` .. or any other
shipped game file.

| Pack | Files added in `<data>` | Uninstall |
| --- | --- | --- |
| Maps | `area\area_900.sff`, `area\area_901.sff`, `frontborne\maps.json`, `frontborne\iron_valley_br_spawns.json`, `frontborne\frost_harbor_br_spawns.json` | Delete `area\area_900.sff`, `area\area_901.sff` and those three files in `frontborne\`. Remove the `frontborne\` folder if it now holds only files from this pack. |
| Pack guns | `weapon\weapon_900.sff` | Delete `weapon\weapon_900.sff`. |
| Soldier looks | `force\force_900.sff` | Delete `force\force_900.sff`. |

Optional future installers follow the same rule: delete only the archive(s) named by that
installer or its README.

Installing again is safe. The gun and soldier archives are deterministic; the installer skips
the write when the bytes are already equal.

## What the check prints

`--check` prints the same one-line-per-step format as an install. A complete data folder looks
like this (paths depend on your PC):

```text
Frontborne optional content check - data: C:\Frontborne\game\bin\data
maps       OK      all 7 maps, BR spawn files and texture pack installed
guns       OK      all six guns present in C:\Frontborne\game\bin\data\weapon\weapon_900.sff
soldiers   OK      all four soldier v3 looks present in C:\Frontborne\game\bin\data\force\force_900.sff
Summary: 3 OK, 0 SKIPPED, 0 FAILED
```

A missing pack fails the check and gives the reason:

```text
Frontborne optional content check - data: C:\Frontborne\game\bin\data
maps       OK      all 7 maps, BR spawn files and texture pack installed
guns       FAILED  missing archive C:\Frontborne\game\bin\data\weapon\weapon_900.sff
soldiers   FAILED  missing archive C:\Frontborne\game\bin\data\force\force_900.sff
Summary: 1 OK, 0 SKIPPED, 2 FAILED
Run the same command without --check to install the missing content.
```

An install can skip a step when its required template data is missing:

```text
guns       SKIPPED required template weapon folders missing: mp5, m870, awp, m249, glock23, aug
soldiers   SKIPPED required template force 'delta' missing from C:\Frontborne\game\bin\data\force
```

The map check looks for all seven map ids in `area\area_900.sff`, `frontborne\maps.json`, the
two Battle Royale spawn files and the texture pack `area\area_901.sff`. The gun and soldier
checks run the installers' own `--check` modes. `--quiet` prints nothing; a non-zero exit code
means at least one step failed. In `Play Frontborne.cmd`, that non-zero exit code prints the
one-line warning.
