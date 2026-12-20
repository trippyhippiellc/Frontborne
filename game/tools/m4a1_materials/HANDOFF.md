# M4A1 texture handoff (geometry chat / owner)

Status at 23:10 UTC, 19 Dec 2026: the owner chose the model-bake atlas as the single
shipping diffuse texture. `Build M4A1.cmd` now runs `m4_build.py`, `m4_finish.py`, then
`game/tools/m4a1_materials/build_final_dds.py` (Blender only, no Pillow), which writes
`export/sf_a_g_m4a1_hi.dds` and replaces `export/sf_a_g_m4a1_hi.png` with the matching
model-bake PNG. The installer packs the DDS when present and `--require-dds` (used by the
build) refuses a missing DDS. Binary asset files are still not committed to `main`.

The LMA export now matches the shipped gun frame: +X forward, +Y up, +Z left of the
shooter (cartridge socket on -Z), with face winding reversed for the reflection. It adds a
`sight` socket at the rear-sight aperture, 66 mm above the bore axis. Rebuilt LMA:
1,118,451 B, 11 nodes, 8 meshes, 26,760 tris, 22,075 verts, SHA-256
`2e35c95ea22bf9b9e78db14b435ec2c7cc86b800a6322d675aa225dbc9a8fb22`. The DDS atlas is
unchanged because the geometry and UV layout did not change.

## Engine fact

`ps_model` in `Client/Source/Shaders/world.hlsl` samples **one diffuse `Texture2D` at `t0`**
with the vertex normal. There is no normal, roughness, metallic, AO or detail slot.
`Shared/SF/Image.cpp` passes opaque DXT1/BC1 DDS straight through to D3D11 with a GPU mip chain;
`Materials::index_for` (`Shared/SF/Model.cpp`) resolves a texture stem to `.dds` before `.png`.
So the only runtime map to ship is `sf_a_g_m4a1_hi.dds` (one 2048x2048 opaque DXT1 atlas,
2,796,344 B file, 2,796,216 B GPU including all 12 mips). The normal/roughness/metallic PNGs
belong in the `.blend` only and must not be added as runtime layers or extra draw calls.

## Files

* Model-bake atlas on the real final UV layout (the single shipping diffuse set):
  `game/assets/m4a1/export/sf_a_g_m4a1_hi.dds` and `.png`
  (DDS SHA-256 `5bfc0411109228adf21ad41560d03b67cd62424f3651f04b4e933f196f1b8a7f`,
  PNG SHA-256 `5db0e631250e37a8ccbc12da2841c33a09545bfa873549969d522359be888986`).
  Workspace copies: `game/assets/m4a1/textures/sf_a_g_m4a1_hi.dds` and `.png`.
  Its manifest is `game/assets/m4a1/textures/m4a1_materials_model_bake.json`.
* Generic band atlas (fallback when a mesh has no usable UVs):
  `sf_a_g_m4a1_hq.dds` / `.png` (regenerated bit-exactly by `m4lib.py`, see below).
  Its manifest is `game/assets/m4a1/textures/m4a1_materials.json`.
* Band + decal layout: `game/assets/m4a1/m4a1_uv_layout.json`.
* Role -> painted band map: `game/assets/m4a1/m4a1_material_map.json`.
* Model-bake previews (real `m4_finish.py` geometry, our diffuse atlas only):
  `game/assets/m4a1/previews/model_bake_*.jpg` and `model_bake_contact_sheet.jpg`.
  Proxy previews (prior main mesh, band atlas): `band_atlas_proxy_*.jpg`.

Binaries are not committed to `main` because this repo stores no game art and the GitHub
app cannot carry multi-megabyte payloads. Regenerate the band atlas bit-exactly from the
committed tools (`m4lib.py` fetches the two pinned OFL fonts on first use and checks SHA-256):

```powershell
py -3 game/tools/m4a1_materials/m4lib.py --out game/assets/m4a1/textures --layer sf_a_g_m4a1_hq
py -3 game/tools/m4a1_materials/check_m4a1_textures.py --textures game/assets/m4a1/textures
```

Expected band-atlas DDS SHA-256 (independent of file name):
`6092b360126f23a330ea1a274c5eb31502999114853c1def41769507e95261b5`.
Expected band-atlas PNG SHA-256 (stdlib PNG writer; DDS hash above is unchanged):
`2f7136cb1bc67569d0bf55a2b8689295929472eb257279322dc713c797120f42`.

## Baked and verified on the real model (22:32-22:37 UTC)

Blender 4.5.18 headless ran the committed pipeline scripts on this workspace:
`m4_build.py` (64 parts, 26,760 tris) then `m4_finish.py` (saved `m4a1.blend`, exported
`game/assets/m4a1/export/sf_a_g_m4a1.lma` = 1,118,451 B, 8 meshes, 26,760 tris, 11 nodes).
From the final `m4a1.blend`, each mesh object's `fb_role` was copied to a `ROLE_<role>`
material and the 64 objects were exported to one OBJ (1,000 mm per BLEND unit, so
`--unit-mm 1000`). Baked with:

```powershell
py -3 game/tools/m4a1_materials/bake_model_atlas.py --model <role_named.obj> --unit-mm 1000 ^
    --out game/assets/m4a1/textures --layer sf_a_g_m4a1_hi ^
    --material-map game/assets/m4a1/m4a1_material_map.json
```

Result: 26,751 triangles, 26,622 with UV area, UV coverage 0.6324, 12 mips, engine DDS loader
check `ok=1 kind=1 2048x2048 mips=12 bytes=2796216`. The 8 preview views in `model_bake_*.jpg`
were rendered from that OBJ with only this PNG as a neutral diffuse texture (Cycles CPU,
1280x720, 20 samples, single-texture material like the engine) and inspected. Material
separation reads clearly (dark anodized receiver, mid parkerized barrel/rings, bright bare
steel bolt/dust cover/pins, mottled magazine, dark polymer furniture and rubber buttpad).
The rollmarks are **not** in this bake because no 3D decal projections were supplied for
the real UV layout; the mesh does not use the band atlas's marking boxes.

## Integrating on the owner's machine

1. **Run the pipeline, then replace only the diffuse atlas.** Keep the geometry chat's
   `m4_finish.py` output (`m4a1.blend`, `sf_a_g_m4a1.lma`, PBR PNGs) and keep the LMA layer
   stem `sf_a_g_m4a1_hi`. Put the baked `sf_a_g_m4a1_hi.dds` beside
   `game/assets/m4a1/export/sf_a_g_m4a1_hi.png` (or replace the PNG with the matching baked
   PNG). The engine resolves `.dds` before `.png`, so the DDS is what the game loads.
2. **Installer now packs the DDS.** `game/tools/m4a1/install_m4a1.py` packs
   `sf_a_g_m4a1_hi.dds` when it exists and checks that the archive resolves to the DDS.
   `--require-dds` (passed by `Build M4A1.cmd`) makes a missing DDS a hard error; without
   the flag the installer warns and falls back to PNG so manual installs still work.
3. **Single source of the diffuse atlas.** `m4_finish.py` bakes its own procedural base
   colour plus `m4a1_normal/roughness/metallic.png`. Pick one diffuse atlas for the
   benchmark: our model bake above, or `m4_finish.py`'s. Do not ship both.
4. **Optional rollmarks.** To add the painted marking set to the real model, supply 3D
   projection boxes/faces (`--decals decals.json`) and rebake; otherwise the model relies on
   its geometry embossing only.
5. **Fallback without UV use.** The band atlas (`m4lib.py`) plus `uv_layout.py`
   `retexture_lma()` projects into seven material bands with markings. Seams on curved
   parts make it a fallback, not the production mesh.

## Still required

* Owner: run `Build M4A1.cmd` on Windows (Blender 5.1.1 and `py -3`); confirm the layer
  name `sf_a_g_m4a1_hi` and the new build step work with Blender 5.1.1. The step was
  verified here with Blender 4.5.18.
* In-engine verification on Windows (D3D11 `sfrender` or built client) is still required;
  only the texture header/decoder path and Blender Cycles previews were verified here.
* FP/ADS preview framing in `model_bake_fp.jpg`/`model_bake_ads.jpg` comes from this
  previewer's generic camera rig, not the game's weapon viewmodel pose; check in-engine.
