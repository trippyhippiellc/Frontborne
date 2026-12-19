#!/usr/bin/env python3
"""Build the single shipping M4A1 diffuse atlas: model-bake PNG + DXT1 DDS with mips.

Run inside Blender, after game/tools/m4a1/m4_finish.py has written m4a1.blend:

  blender -b --factory-startup --python-exit-code 1 -P game/tools/m4a1_materials/build_final_dds.py

It reads the real final UV layout and role tags (`fb_role`) from m4a1.blend, bakes the
painted diffuse atlas in 3D using bake_model_atlas.py, replaces the exported
export/sf_a_g_m4a1_hi.png with that model-bake atlas, and writes the runtime
export/sf_a_g_m4a1_hi.dds (opaque BC1/DXT1, 2048x2048, full 12-level mip chain).

This step needs only Blender (its bundled Python has numpy) and the standard library:
Pillow is not used on this path. If anything fails it deletes the DDS output, prints a
clear error and exits non-zero, so the build cannot continue on a stale DDS or fall
back to a PNG-only install.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
ASSETS = GAME / "assets" / "m4a1"
EXPORT = ASSETS / "export"
BLEND = ASSETS / "m4a1.blend"
MATERIAL_MAP = ASSETS / "m4a1_material_map.json"
LAYER = "sf_a_g_m4a1_hi"
TEX = 2048
EXPECTED_MIPS = 12
EXPECTED_GPU_BYTES = 2796216
EXPECTED_FILE_BYTES = 2796344
DDS = EXPORT / f"{LAYER}.dds"
PNG = EXPORT / f"{LAYER}.png"
TMP_DDS = EXPORT / f"{LAYER}.dds.tmp"
TMP_PNG = EXPORT / f"{LAYER}.png.tmp"


def log(*args) -> None:
    print("FB_M4_DDS", *args, flush=True)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        log(f"WARN could not remove {path}: {exc}")


def _clean_outputs(include_dds: bool = True) -> None:
    for path in (TMP_DDS, TMP_PNG):
        _unlink(path)
    if include_dds:
        _unlink(DDS)


def _role_for(ob) -> str:
    role = str(ob.get("fb_role", "")).strip()
    if not role:
        for mat in getattr(ob.data, "materials", []) or []:
            if mat is not None:
                role = str(mat.name)
                break
    for prefix in ("M4A1_role_", "ROLE_", "M4A1_"):
        if role.startswith(prefix):
            role = role[len(prefix):]
    return role.strip().lower()


def build() -> None:
    if not BLEND.is_file():
        raise RuntimeError(f"missing {BLEND}; run game/tools/m4a1/m4_finish.py first")

    EXPORT.mkdir(parents=True, exist_ok=True)
    # Remove any old DDS first: a failed build must never leave a stale atlas behind.
    _clean_outputs(include_dds=True)

    import bpy  # noqa: E402  (only available inside Blender)

    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    meshes = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"{BLEND} has no mesh objects; run m4_finish.py first")

    explicit = json.loads(MATERIAL_MAP.read_text(encoding="utf-8")) if MATERIAL_MAP.is_file() else None
    roles: dict[str, int] = {}
    for ob in meshes:
        role = _role_for(ob)
        if not role:
            raise RuntimeError(f"mesh object {ob.name!r} has no fb_role or usable material name")
        roles[role] = roles.get(role, 0) + 1
    log("roles", json.dumps(roles, sort_keys=True), "meshes", len(meshes))

    # In-memory only (never saved): give every object a role-named material so the OBJ
    # exporter writes usemtl ROLE_<role> and bake_model_atlas.py can pick the finish.
    for ob in meshes:
        role = _role_for(ob)
        mat = bpy.data.materials.get("ROLE_" + role)
        if mat is None:
            mat = bpy.data.materials.new("ROLE_" + role)
        ob.data.materials.clear()
        ob.data.materials.append(mat)
        for poly in ob.data.polygons:
            poly.material_index = 0
    bpy.ops.object.select_all(action="DESELECT")
    for ob in meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]

    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import bake_model_atlas as B  # noqa: E402
    import m4dds  # noqa: E402

    with tempfile.TemporaryDirectory(prefix="m4a1_bake_") as td:
        obj_path = Path(td) / "m4a1_roles.obj"
        res = bpy.ops.wm.obj_export(
            filepath=str(obj_path),
            export_selected_objects=True,
            export_materials=True,
            export_uv=True,
            export_normals=True,
            export_triangulated_mesh=True,
            forward_axis="NEGATIVE_Z",
            up_axis="Y",
        )
        if "FINISHED" not in res or not obj_path.is_file():
            raise RuntimeError(f"Blender OBJ export failed: {res}")
        # Blender exports metres; the atlas painter works in millimetres.
        tris = B.load_obj(obj_path, 1000.0)
        if len(tris["tris_pos"]) == 0:
            raise RuntimeError("role-named OBJ export has no triangles")
        fn = lambda name, obj, idx: B.default_mat_for_name(name, obj, idx, explicit)  # noqa: E731
        rgb, info = B.bake(tris, fn, size=TEX, decals=None, seed=4401, log=log)

    if tuple(rgb.shape) != (TEX, TEX, 3):
        raise RuntimeError(f"baked atlas has shape {rgb.shape}, expected {(TEX, TEX, 3)}")
    coverage = float(info.get("coverage", 0.0))
    if coverage < 0.30:
        raise RuntimeError(f"UV coverage is only {coverage:.3f}; model UV layout looks broken")
    if len(info.get("materials", [])) < 2:
        raise RuntimeError(f"bake found too few painted materials: {info.get('materials')}")

    blob, nlev, lens = m4dds.encode_dds_bc1(rgb)
    gpu = sum(lens)
    if blob[:4] != b"DDS " or blob[84:88] != b"DXT1":
        raise RuntimeError("DDS header is not DXT1/BC1")
    if nlev != EXPECTED_MIPS or gpu != EXPECTED_GPU_BYTES or len(blob) != EXPECTED_FILE_BYTES:
        raise RuntimeError(
            f"DDS layout is wrong: {nlev} mips, GPU {gpu} B, file {len(blob)} B; "
            f"expected {EXPECTED_MIPS} mips, GPU {EXPECTED_GPU_BYTES} B, file {EXPECTED_FILE_BYTES} B"
        )

    # Keep the authoring PNG identical to the DDS so there is one diffuse atlas only.
    TMP_DDS.write_bytes(blob)
    TMP_DDS.replace(DDS)
    m4dds.save_png(TMP_PNG, rgb)
    TMP_PNG.replace(PNG)

    sha = hashlib.sha256(blob).hexdigest()
    log(f"wrote {PNG} {PNG.stat().st_size} bytes (authoring copy of the same atlas)")
    log(f"wrote {DDS} {len(blob)} bytes, {nlev} mips, GPU {gpu} bytes, sha256 {sha}")
    log("materials", json.dumps(info.get("materials", [])))
    log("uv", json.dumps(info.get("uv", {})))
    log("OK")


def main() -> None:
    try:
        build()
    except SystemExit:
        _clean_outputs(include_dds=True)
        raise
    except Exception as exc:  # noqa: BLE001
        _clean_outputs(include_dds=True)
        log(f"ERROR: {exc}")
        traceback.print_exc()
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
