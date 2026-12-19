# M4A1 texture handoff (geometry chat / owner)

The M4A1 geometry and `.blend` are not on `main` yet (as of 22:10 UTC, 19 Dec 2026), so the
texture set is finished and validated against the prior mesh only. This is how to finish the
integration as soon as the final model lands.

## Engine fact

`ps_model` in `Client/Source/Shaders/world.hlsl` samples **one diffuse `Texture2D` at `t0`**
with the vertex normal. There is no normal, roughness, metallic, AO or detail slot.
`Shared/SF/Image.cpp` passes opaque DXT1/BC1 DDS straight through to D3D11 with a GPU mip chain;
`Materials::index_for` (`Shared/SF/Model.cpp`) resolves a texture stem to `.dds` before `.png`.
So the only runtime map to ship is `sf_a_g_m4a1_hi.dds` (one 2048x2048 opaque DXT1 atlas,
2,796,344 B file, 2,796,216 B GPU including all 12 mips). The normal/roughness/metallic PNGs
belong in the `.blend` only and must not be added as runtime layers or extra draw calls.

## Files

* Runtime atlas (generate with the committed tool):
  `game/assets/m4a1/textures/sf_a_g_m4a1_hq.dds` -> **rename / regenerate as `sf_a_g_m4a1_hi.dds`**
  to match `m4_finish.py` (`LAYER = 'sf_a_g_m4a1_hi'`).
* Authoring copy: `sf_a_g_m4a1_hq.png` (RGB, 2048x2048) -> `sf_a_g_m4a1_hi.png`.
* Atlas SHA-256 / layout / cost: `game/assets/m4a1/textures/m4a1_materials.json`.
* Band + decal layout: `game/assets/m4a1/m4a1_uv_layout.json`.
* Role -> painted band map: `game/assets/m4a1/m4a1_material_map.json`.
* Previews (proxy mesh, not final geometry): `game/assets/m4a1/previews/`.

The binaries are not committed to `main` because this repo stores no game art and the GitHub
app cannot carry multi-megabyte payloads. Regenerate them bit-exactly from the committed
tools (`m4lib.py` fetches the two pinned OFL fonts on first use and checks their SHA-256):

```powershell
py -3 game/tools/m4a1_materials/m4lib.py --out game/assets/m4a1/textures --layer sf_a_g_m4a1_hi
py -3 game/tools/m4a1_materials/check_m4a1_textures.py --textures game/assets/m4a1/textures
```

Expected DDS SHA-256 (independent of file name):
`6092b360126f23a330ea1a274c5eb31502999114853c1def41769507e95261b5`.
Expected PNG SHA-256:
`fcd717dd7b158e9c42afbe0ba423860e66dd434ff96d4741d9ba8d3d2484b2f3`.

## Which atlas to use

1. **Final model with real UVs (preferred).** Export the finished mesh to OBJ (keep per-part
   material names such as `M4A1_role_anod`, `M4A1_role_phos`, `M4A1_role_poly`,
   `M4A1_role_rubber`, `M4A1_role_steel`, `M4A1_role_mags`), or use the exported LMA. Then bake
   the painted atlas in the model's own UV layout:

   ```powershell
   py -3 game/tools/m4a1_materials/bake_model_atlas.py --model <export.obj> --unit-mm 2.33 ^
       --out game/assets/m4a1/textures --layer sf_a_g_m4a1_hi ^
       --material-map game/assets/m4a1/m4a1_material_map.json
   ```

   Bake from an OBJ in millimetres with `--unit-mm 1`; from the LMA use the default 2.33.
   Optional `--decals game/assets/m4a1/decals.json` projects the marking stencil boxes
   (`m4a1_uv_layout.json` -> `decal_quads`) in 3D; without it the rollmarks are omitted.
   The bake adds convex-edge wear, concave grime, mottled anodized/parkerized/polymer/magazine
   finishes, and dilates UV gutters for mip safety. Then replace
   `game/assets/m4a1/export/sf_a_g_m4a1_hi.png` with the baked PNG and copy the baked DDS beside
   it as `sf_a_g_m4a1_hi.dds`; keep the LMA material layer stem `sf_a_g_m4a1_hi`.

2. **No UVs yet.** Use the band atlas (`m4lib.py`) and `uv_layout.py` `retexture_lma()`
   (projection into the seven material bands + marking quads from `m4a1_uv_layout.json`).
   This is what the proxy previews show. Seams on curved parts are acceptable for a fallback,
   not for the production mesh; ask for real UVs instead.

3. **If `m4_finish.py` keeps its own procedural basecolor atlas.** That atlas and its
   `m4a1_*.png` PBR set are the geometry chat's files; this handoff does not overwrite them.
   Either replace the exported diffuse atlas with our bake above, or tell the owner which
   single-source atlas is authoritative so the benchmark has one material set.

## Still required from the geometry chat

* Push the final `m4a1.blend` / exported mesh with unwrapped UVs and per-part/role material
  names, plus the final LMA in `game/assets/m4a1/export/`.
* Confirm the runtime material layer stem is `sf_a_g_m4a1_hi` (matches `m4_finish.py`).
* Run the bake on the real model, regenerate the 8 preview views with
  `render_m4a1_previews.py`, inspect them, and replace the proxy previews.
* In-engine verification on Windows (D3D11 `sfrender` or the built client) is still required;
  only the texture header/decoder path and Blender Cycles previews were verified here.
