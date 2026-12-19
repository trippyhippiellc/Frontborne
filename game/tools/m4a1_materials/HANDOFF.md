# M4A1 texture handoff (geometry chat / owner)

Status at 22:40 UTC, 19 Dec 2026: the M4A1 pipeline scripts are on `main`
(`m4_build.py`, `m4_finish.py`), and the texture set has now been baked and rendered on the
real model built by those scripts. The binary asset files (`m4a1.blend`, `export/*.lma`,
`export/*.png`, PBR PNGs) are still not on `main`.

## Engine fact

`ps_model` in `Client/Source/Shaders/world.hlsl` samples **one diffuse `Texture2D` at `t0`**
with the vertex normal. There is no normal, roughness, metallic, AO or detail slot.
`Shared/SF/Image.cpp` passes opaque DXT1/BC1 DDS straight through to D3D11 with a GPU mip chain;
`Materials::index_for` (`Shared/SF/Model.cpp`) resolves a texture stem to `.dds` before `.png`.
So the only runtime map to ship is `sf_a_g_m4a1_hi.dds` (one 2048x2048 opaque DXT1 atlas,
2,796,344 B file, 2,796,216 B GPU including all 12 mips). The normal/roughness/metallic PNGs
belong in the `.blend` only and must not be added as runtime layers or extra draw calls.

## Files

* Model-bake atlas on the real final UV layout (the preferred runtime set):
  `game/assets/m4a1/textures/sf_a_g_m4a1_hi.dds` and `.png`
  (DDS SHA-256 `f3e7db7e3658521f09e7e5ca5486452155555d3d974053f2b2a5302542952305`,
  PNG SHA-256 `98f4f43055547e06442b2d24cd9e87b49c5e04e253bb8a8b012c3e11d67931ba`).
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
Expected band-atlas PNG SHA-256:
`fcd717dd7b158e9c42afbe0ba423860e66dd434ff96d4741d9ba8d3d2484b2f3`.

## Baked and verified on the real model (22:32-22:37 UTC)

Blender 4.5.18 headless ran the committed pipeline scripts on this workspace:
`m4_build.py` (64 parts, 26,760 tris) then `m4_finish.py` (saved `m4a1.blend`, exported
`game/assets/m4a1/export/sf_a_g_m4a1.lma` = 1,118,255 B, 8 meshes, 26,760 tris, 10 nodes).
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
2. **Installer change needed.** `game/tools/m4a1/install_m4a1.py` currently packs only
   `export/sf_a_g_m4a1_hi.png` into `weapon_902.sff`; it will not pick up a `.dds` until it
   adds `sf_a_g_m4a1_hi.dds` to the archive rows. Otherwise the game loads the 4.3 MB PNG
   (22.4 MB uncompressed RGBA8 at runtime) instead of the 2.8 MB DXT1 atlas.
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

* Owner: run `Build M4A1.cmd` (or the three manual steps) on Windows with the final files;
  add the DDS to the installer; confirm the layer name `sf_a_g_m4a1_hi`.
* In-engine verification on Windows (D3D11 `sfrender` or built client) is still required;
  only the texture header/decoder path and Blender Cycles previews were verified here.
* FP/ADS preview framing in `model_bake_fp.jpg`/`model_bake_ads.jpg` comes from this
  previewer's generic camera rig, not the game's weapon viewmodel pose; check in-engine.
