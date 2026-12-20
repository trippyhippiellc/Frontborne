# M4A1 asset pipeline

These scripts build the M4A1 in Blender and install it into the game.
The generated files are large and stay out of git: `m4a1.blend`, `export/*.lma`,
`export/*.png`, `export/*.dds`, `textures/*.png`.

## Windows, one command

1. Build the game once, so the game data folder exists.
2. Double-click `game\tools\m4a1\Build M4A1.cmd`.
   It finds Blender, builds the gun, bakes the textures, rigs it, exports the engine files,
   bakes the single shipping diffuse atlas to `export\sf_a_g_m4a1_hi.dds` (opaque DXT1/BC1,
   2048x2048, 12 mips), and installs `weapon\weapon_902.sff` into the game data.
   If the DDS atlas cannot be built or is missing, the build stops with an error. It does
   not fall back to the PNG.
3. Use a specific Blender: `Build M4A1.cmd "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"`.
4. Use a specific data folder: `Build M4A1.cmd "" "D:\Frontborne\play-soldier-front\data"`.
5. The log is `game\assets\m4a1\build_log.txt`. If a step fails, send that file.

Tested headless on Blender 4.5 LTS in this workspace. The owner's Blender is 5.1.1; a newer
Blender can change the API. If a step errors, the log names the line. The build requires no
pip packages: the atlas bake and DDS encoder use Blender's bundled Python (numpy) and the
standard library, and the installer uses only the standard library.

## Steps, by hand

Run these from the repository root:

```
blender -b --factory-startup --python-exit-code 1 -P game/tools/m4a1/m4_build.py
blender -b --factory-startup --python-exit-code 1 -P game/tools/m4a1/m4_finish.py
blender -b --factory-startup --python-exit-code 1 -P game/tools/m4a1_materials/build_final_dds.py
py -3 game/tools/m4a1/install_m4a1.py --data <data folder> --require-dds
py -3 game/tools/m4a1/install_m4a1.py --data <data folder> --check --require-dds
```

`m4_build.py` writes `game/assets/m4a1/m4a1_geometry.blend` and `geometry_inventory.json`.
`m4_finish.py` reads the geometry, builds the rig and actions, exports `sf_a_g_m4a1.lma` and
bakes its own PBR maps for the `.blend`. The LMA uses the shipped gun frame: +X forward,
+Y up, +Z left of the shooter (the cartridge socket is on -Z, the shooter's right). Its
sockets are `flame` (muzzle), `cartridge` (ejection port) and `sight` (rear-sight line,
66 mm above the bore axis).
`build_final_dds.py` reads the real UV layout and role tags from `m4a1.blend`, replaces the
exported diffuse atlas `export/sf_a_g_m4a1_hi.png` with the model-bake atlas, and writes
`export/sf_a_g_m4a1_hi.dds`. It removes any old DDS first and fails if it cannot write a
valid 2048x2048 DXT1 DDS with 12 mips.
`install_m4a1.py` packs `sf_a_g_m4a1_hi.dds` when it exists (and never packs both DDS and
PNG). It packs the PNG only when the DDS is missing and `--require-dds` is not given. It
writes one new archive, `weapon/weapon_902.sff`, and changes no shipped file.

## Check and remove

`check_m4a1.py --lma-check <tmp folder>` checks the LMA, the sockets and a clean install.
`install_m4a1.py --data <data folder> --uninstall` removes `weapon_902.sff`.

## Needs

- Blender 4.5 LTS or newer (the owner uses 5.1.1), with Cycles (CPU is enough). Blender's
  bundled Python must include numpy (it does in standard Blender builds).
- Python 3 for the installer (standard library only).
- One LOD only. Bolt, charging handle, magazine, trigger, dust cover and selector are
  rigged bones; the shipped clips do not drive them yet.
