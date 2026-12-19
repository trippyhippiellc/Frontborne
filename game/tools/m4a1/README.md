# M4A1 asset pipeline

These scripts build the M4A1 in Blender and install it into the game.
The generated files are large and stay out of git: `m4a1.blend`, `export/*.lma`, `export/*.png`, `textures/*.png`.

## Windows, one command

1. Build the game once, so the game data folder exists.
2. Double-click `game\tools\m4a1\Build M4A1.cmd`.
   It finds Blender, builds the gun, bakes the textures, rigs it, exports the engine files and installs `weapon\weapon_902.sff` into the game data.
3. Use a specific Blender: `Build M4A1.cmd "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"`.
4. Use a specific data folder: `Build M4A1.cmd "" "D:\Frontborne\play-soldier-front\data"`.
5. The log is `game\assets\m4a1\build_log.txt`. If a step fails, send that file.

Written and tested headless on Blender 4.5 LTS. A newer Blender can change the API. If a step errors, the log names the line.

## Steps, by hand

```
blender -b --factory-startup -P game/tools/m4a1/m4_build.py
blender -b --factory-startup -P game/tools/m4a1/m4_finish.py
py -3 game/tools/m4a1/install_m4a1.py --data <data folder>
py -3 game/tools/m4a1/install_m4a1.py --data <data folder> --check
```

`m4_build.py` writes `game/assets/m4a1/m4a1_geometry.blend` and `geometry_inventory.json`.
`m4_finish.py` reads the geometry, bakes the atlas, rigs, animates and exports.
`install_m4a1.py` writes one new archive, `weapon/weapon_902.sff`. It changes no shipped file.

## Check and remove

`check_m4a1.py --lma-check <tmp folder>` checks the LMA, the sockets and a clean install.
`install_m4a1.py --data <data folder> --uninstall` removes `weapon_902.sff`.

## Needs

- Blender 4.5 LTS or newer, with Cycles (CPU is enough).
- Python 3 for the installer.
- One LOD only. Bolt, charging handle, magazine, trigger, dust cover and selector are rigged bones; the shipped clips do not drive them yet.
