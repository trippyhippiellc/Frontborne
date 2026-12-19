# Soldier model tools: look v3 operator skins (patches 2180-2219)

Turns the four sample soldier looks in `game/devconsole/sample_soldier_v3` (standard, recon,
heavy, urban) into selectable operator skins LOOK07-LOOK10 on the real game data folder.

- `install_soldiers.py` - packs the four looks into one new archive,
  `<data>/force/force_900.sff`: per look a character folder `sf_c_v3<look>/` (the template
  `delta` rig file, the v3 body LMA, its textures, copies of the delta gear accessories
  `sf_o_delta_*` and their `_point` mount files), plus the shared v3 textures once at the
  archive root. Idempotent (same bytes on re-run, skips the write), never touches shipped
  files, `--check` verifies an installed archive, `--full-colour` keeps the RGBA PNGs (default
  is 256-colour palette PNGs, archive 9.7 MB instead of about 30 MB).
- `check_soldiers.py` - self-test on synthetic data (installer twice, archive read-back,
  DataIndex/force_sets, 51-bone rig, textures, gear copy, Cosmetics.hpp rows, catalog, service
  unlock rule), and with `--tree <prepared tree>` the client protocol/wiring checks.

```powershell
py -3 game\tools\soldiermodel\install_soldiers.py --data C:\path\to\play-soldier-front\data
py -3 game\tools\soldiermodel\install_soldiers.py --data C:\path\to\play-soldier-front\data --check
python3 game/tools/soldiermodel/check_soldiers.py --tree <prepared tree>
```

Needs Python 3 (standard library only) and the shipped `delta` character folder in the data
folder as the rig and gear template. See `game/docs/SOLDIERS.md` for the looks, prices, what
changed and what is not verified.
