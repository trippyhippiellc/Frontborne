"""Build the small PIPELINE TEST asset with Blender itself.

This is NOT a game asset and NOT a weapon.  It is a labelled test block (a beveled
bracket and a collar) made only to exercise the Blender pipeline: modelling, UVs,
material/texture reference, pivots, validation, export, render, re-import and
clip export.  Do not install it into the game.

Run inside Blender 4.x:
  blender -b --factory-startup --python fb_make_test_asset.py -- --out build/test_asset/pipeline_test.blend

Writes beside the .blend:
  pipeline_test.blend       the asset (meshes test_body, test_collar; pivots SF_B_root,
                            flame, cartridge; material PT_Atlas with a generated 256x256 PNG;
                            a hidden text object carrying the PIPELINE TEST label)
  pipeline_test_tex.png     the generated 256x256 texture atlas

Conventions used (same as the pipeline README):
  * metres; +X front (flame at the front face), +Z up, -Y right side (cartridge);
  * SF_B_root at the origin; part objects carry their own names, which become LMA part nodes.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

try:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
except ImportError:  # pragma: no cover
    bpy = None

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fb_common as fc  # noqa: E402

TEX_SIZE = 256
TEX_STEM = "pipeline_test_tex"
LABEL = "PIPELINE TEST ASSET - NOT A GAME ASSET"


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Build the Blender pipeline test asset")
    ap.add_argument("--out", required=True, help="output .blend path")
    return ap.parse_args(argv)


def _bevel_box(name, size, center, bevel=0.003, segments=2, smooth=False):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, offset_type="OFFSET", segments=segments,
                    profile=0.5, affect="EDGES", clamp_overlap=True)
    if smooth:
        for f in bm.faces:
            f.smooth = True
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(50):
                e.smooth = False
    bmesh.ops.translate(bm, verts=list(bm.verts), vec=Vector(center))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _bevel_cylinder_x(name, radius, depth, center, segments=24, bevel=0.0015, bevel_segs=2):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments, radius1=radius,
                          radius2=radius, depth=depth)
    bmesh.ops.rotate(bm, verts=list(bm.verts), cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "Y"))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, offset_type="OFFSET", segments=bevel_segs,
                    profile=0.5, affect="EDGES", clamp_overlap=True)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(55):
            e.smooth = False
    bmesh.ops.translate(bm, verts=list(bm.verts), vec=Vector(center))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _smart_uv(obj):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02, area_weight=0.0,
                                 correct_aspect=True, scale_to_bounds=False)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    obj.select_set(False)


def _make_texture(path: Path):
    import numpy as np
    n = TEX_SIZE
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    u = xx / (n - 1)
    v = yy / (n - 1)
    rgba = np.zeros((n, n, 4), dtype=np.float32)
    # painted steel base with a soft vertical gradient
    rgba[..., 0] = 0.22 + 0.10 * v
    rgba[..., 1] = 0.29 + 0.10 * v
    rgba[..., 2] = 0.36 + 0.12 * v
    # fine brushed lines
    streak = (np.sin(yy * 2.7) * 0.5 + 0.5) * 0.035
    for c in range(3):
        rgba[..., c] += streak
    # grid panel lines every 32 px
    grid = ((xx.astype(int) % 32 == 0) | (yy.astype(int) % 32 == 0)).astype(np.float32)
    for c in range(3):
        rgba[..., c] = rgba[..., c] * (1.0 - 0.45 * grid) + 0.05 * grid
    # orange hazard band across the middle (diagonal stripes)
    band = (np.abs(v - 0.5) < 0.10).astype(np.float32)
    stripe = ((np.floor((u * 8.0 + v * 8.0)) % 2) == 0).astype(np.float32)
    orange = band * stripe
    dark = band * (1.0 - stripe)
    rgba[..., 0] = np.where(orange > 0.5, 0.86, np.where(dark > 0.5, 0.10, rgba[..., 0]))
    rgba[..., 1] = np.where(orange > 0.5, 0.42, np.where(dark > 0.5, 0.10, rgba[..., 1]))
    rgba[..., 2] = np.where(orange > 0.5, 0.07, np.where(dark > 0.5, 0.11, rgba[..., 2]))
    # corner markers so mirrored or rotated UVs are obvious
    for (x0, y0) in ((8, 8), (n - 40, 8), (8, n - 40), (n - 40, n - 40)):
        rgba[y0:y0 + 32, x0:x0 + 32, 0] = 0.78
        rgba[y0:y0 + 32, x0:x0 + 32, 1] = 0.82
        rgba[y0:y0 + 32, x0:x0 + 32, 2] = 0.20
    rgba = np.clip(rgba, 0.0, 1.0)
    # Write the PNG bytes with the pipeline's own encoder (Blender's Image.save() does not
    # flush generated pixels in background mode), then load the file as a normal image.
    rgb8 = (rgba[..., :3] * 255.0 + 0.5).astype(np.uint8)
    rgb8 = rgb8[::-1]  # numpy rows are bottom-up like image pixels; flip to top-down PNG rows
    path.parent.mkdir(parents=True, exist_ok=True)
    fc.png_write_rgb(path, n, n, rgb8.tobytes())
    img = bpy.data.images.load(str(path), check_existing=False)
    img.name = TEX_STEM
    # keep the texture path relative to the .blend (the .blend and the PNG live together)
    img.filepath = "//" + path.name
    return img


def _make_material(img):
    mat = bpy.data.materials.new("PT_Atlas")
    mat.use_nodes = True
    mat["fb_layer"] = TEX_STEM
    nodes = mat.node_tree.nodes
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.55
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.name = "Frontborne Diffuse"
    tex.location = (-420, 120)
    if bsdf is not None:
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _empty(name, loc, parent=None, size=0.03):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = size
    e.location = Vector(loc)
    bpy.context.scene.collection.objects.link(e)
    if parent is not None:
        e.parent = parent
        e.location = Vector(loc) - Vector(parent.location)
    return e


def build(out_blend):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    out = Path(out_blend).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    tex_path = out.parent / f"{TEX_STEM}.png"

    img = _make_texture(tex_path)
    mat = _make_material(img)

    # A 24 cm beveled steel block and a 3.2 cm collar at its front (+X).  Not a gun.
    body = _bevel_box("test_body", (0.24, 0.064, 0.036), (0.0, 0.0, 0.02), bevel=0.004, segments=1)
    collar = _bevel_cylinder_x("test_collar", 0.017, 0.026, (0.133, -0.006, 0.02), segments=16, bevel_segs=1)
    for o in (body, collar):
        o.data.materials.append(mat)
        _smart_uv(o)
        o["fb_layer"] = TEX_STEM
        o["fb_test_asset"] = True

    root = _empty("SF_B_root", (0.0, 0.0, 0.0))
    root["fb_node"] = "SF_B_root"
    flame = _empty("flame", (0.146, -0.006, 0.02), parent=root)
    cart = _empty("cartridge", (0.02, -0.034, 0.032), parent=root)

    # Human-readable label in the .blend; not rendered and not exported (it is a FONT object).
    curve = bpy.data.curves.new("PIPELINE_TEST_LABEL", "FONT")
    curve.body = LABEL
    curve.size = 0.012
    label = bpy.data.objects.new("PIPELINE_TEST_LABEL", curve)
    label.location = Vector((-0.11, 0.0, 0.085))
    label.hide_render = True
    scene.collection.objects.link(label)

    scene["fb_asset_name"] = "pipeline_test"
    scene["fb_cm_per_unit"] = fc.WEAPON_CM_PER_UNIT
    scene["fb_test_asset"] = True
    scene["fb_note"] = LABEL

    bpy.ops.wm.save_as_mainfile(filepath=str(out), relative_remap=True)
    tris = sum(len(o.data.polygons) for o in (body, collar))
    print(f"[fb_make_test_asset] saved {out} ({tris} polygons, texture {tex_path.name}, label: {LABEL})")
    return out


def main():
    args = parse_args()
    build(args.out)


if __name__ == "__main__":
    if bpy is None:
        print("fb_make_test_asset.py must run inside Blender")
        sys.exit(2)
    main()
