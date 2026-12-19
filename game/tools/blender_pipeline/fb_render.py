"""Render inspection views of a Blender asset for the Frontborne weapon pipeline.

Run inside Blender 4.x (headless):
  blender -b gun.blend --python fb_render.py -- --out renders/
  blender -b gun.blend --python fb_render.py -- --out renders/ --res 960 540 --samples 24

Views written (PNG, 8-bit RGB):
  left_ortho.png            left orthographic, textured   (camera on +Y: muzzle points left)
  right_ortho.png           right orthographic, textured  (camera on -Y: muzzle points right)
  three_quarter_front.png   front three-quarter, textured  (camera ahead of the muzzle, right side)
  three_quarter_rear.png    rear three-quarter, textured   (camera behind the stock, right side)
  wireframe.png             three-quarter wireframe over clay
  clay.png                  three-quarter untextured clay (shows form and normals only)
  textured.png              front three-quarter, textured, left side (front-left camera)
  sheet.png                 contact sheet of all views above
  render_manifest.json      files, cameras, bounds, sample count

The .blend is not modified or saved.  Rendering uses Cycles on the CPU, so it works on a
headless Linux box with no GPU.  The camera convention matches the pipeline frame:
Blender +X is the muzzle, +Z is up, -Y is the weapon's right side.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import zlib
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError:  # pragma: no cover
    bpy = None

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fb_common as fc  # noqa: E402
from fb_common import png_read_rgb as _png_read_rgb, png_write_rgb as _png_write_rgb, make_sheet  # noqa: E402,F401


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Render inspection views of a .blend asset")
    ap.add_argument("--out", required=True, help="output folder for the PNG renders")
    ap.add_argument("--res", nargs=2, type=int, default=[960, 540], metavar=("W", "H"))
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--views", default="all", help="comma list: left_ortho,right_ortho,three_quarter_front,three_quarter_rear,wireframe,clay,textured")
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--sheet-cols", type=int, default=4)
    ap.add_argument("--bg", type=float, default=0.16, help="background grey (linear 0..1)")
    return ap.parse_args(argv)


# ── Blender scene helpers ───────────────────────────────────────────────────────
def _visible_meshes():
    scene = bpy.context.scene
    objs = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    return objs


def _bounds(objs):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    lo = Vector((float("inf"),) * 3)
    hi = Vector((float("-inf"),) * 3)
    for o in objs:
        oe = o.evaluated_get(depsgraph)
        me = oe.to_mesh()
        try:
            for v in me.vertices:
                p = oe.matrix_world @ v.co
                for c in range(3):
                    lo[c] = min(lo[c], p[c])
                    hi[c] = max(hi[c], p[c])
        finally:
            oe.to_mesh_clear()
    center = (lo + hi) * 0.5
    size = hi - lo
    return lo, hi, center, size


def _add_camera(name, loc, target, ortho=False, ortho_scale=1.0, lens=60.0):
    cam_data = bpy.data.cameras.new(name)
    cam_data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam_data.sensor_fit = "VERTICAL"
        cam_data.ortho_scale = ortho_scale
    else:
        cam_data.lens = lens
    cam_data.clip_start = 0.01
    cam_data.clip_end = 100.0
    cam = bpy.data.objects.new(name, cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = loc
    direction = Vector(target) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam


def _look(loc, target, up_hint=None):
    direction = (Vector(target) - Vector(loc)).normalized()
    quat = direction.to_track_quat("-Z", "Y")
    return quat.to_euler()


def _make_clay_material():
    mat = bpy.data.materials.new("FB_Render_Clay")
    mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.32, 0.34, 0.37, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.55
        bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def _make_wire_material():
    mat = bpy.data.materials.new("FB_Render_Wire")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new("ShaderNodeOutputMaterial")
    mix = nodes.new("ShaderNodeMixShader")
    wire = nodes.new("ShaderNodeWireframe")
    try:
        wire.use_pixel_size = True
    except Exception:
        pass
    try:
        if "Size" in wire.inputs:
            wire.inputs["Size"].default_value = 1.1
    except Exception:
        pass
    clay = nodes.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.40, 0.42, 0.45, 1.0)
    clay.inputs["Roughness"].default_value = 0.8
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (0.015, 0.015, 0.02, 1.0)
    emit.inputs["Strength"].default_value = 1.0
    links.new(wire.outputs["Fac"], mix.inputs[0])
    links.new(clay.outputs[0], mix.inputs[1])
    links.new(emit.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def _setup_scene(args, res):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.samples)
    scene.cycles.use_adaptive_sampling = True
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.render.resolution_x = int(res[0])
    scene.render.resolution_y = int(res[1])
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    try:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0
    except Exception:
        pass
    scene.display_settings.display_device = "sRGB"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    # World: flat neutral grey that also feeds soft ambient light.
    world = bpy.data.worlds.get("FB_Render_World") or bpy.data.worlds.new("FB_Render_World")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = (args.bg, args.bg * 1.04, args.bg * 1.08, 1.0)
        bg.inputs["Strength"].default_value = 1.0
    scene.world = world
    # Four suns from around the asset so left/right ortho views are both well lit:
    # key from front-right-above, fill from back-left-above, and two softer side lights.
    for nm, energy, rot in (("FB_Render_Key", 1.6, (math.radians(52), 0.0, math.radians(-38))),
                            ("FB_Render_Fill", 1.1, (math.radians(52), 0.0, math.radians(142))),
                            ("FB_Render_Left", 0.7, (math.radians(64), 0.0, math.radians(40))),
                            ("FB_Render_Right", 0.7, (math.radians(64), 0.0, math.radians(-140)))):
        ld = bpy.data.lights.new(nm, "SUN")
        ld.energy = energy
        ld.angle = math.radians(20)
        lo = bpy.data.objects.new(nm, ld)
        lo.rotation_euler = rot
        scene.collection.objects.link(lo)
    return scene


def render_views(out_dir, res=(960, 540), samples=24, views="all", no_sheet=False, cols=4, bg=0.16):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    meshes = _visible_meshes()
    if not meshes:
        raise SystemExit("fb_render: no visible mesh objects in this .blend")
    lo, hi, center, size = _bounds(meshes)
    aspect = res[0] / res[1]
    radius = max(size.length * 0.5, 1e-3)
    fov_x = 2 * math.atan(18.0 / 60.0)
    fov_y = 2 * math.atan(math.tan(fov_x / 2) / aspect)
    fov_min = min(fov_x, fov_y)
    persp_dist = radius / math.sin(fov_min * 0.5) * 1.12
    ortho_scale = max(size.z * 1.18, size.x / aspect * 1.18, 1e-3)
    _setup_scene(type("A", (), {"samples": samples, "bg": bg})(), res)

    def cam_for(kind):
        if kind == "left":
            loc = center + Vector((0.0, 1.0, 0.0))
            return _add_camera("FB_Cam_Left", loc, center, ortho=True, ortho_scale=ortho_scale)
        if kind == "right":
            loc = center + Vector((0.0, -1.0, 0.0))
            return _add_camera("FB_Cam_Right", loc, center, ortho=True, ortho_scale=ortho_scale)
        if kind == "front34":   # in front of the muzzle, on the weapon's right (-Y), above
            d = Vector((0.78, -0.60, 0.42)).normalized() * persp_dist
            return _add_camera("FB_Cam_Front34", center + d, center, lens=60.0)
        if kind == "rear34":    # behind the stock, on the weapon's right, above
            d = Vector((-0.78, -0.60, 0.42)).normalized() * persp_dist
            return _add_camera("FB_Cam_Rear34", center + d, center, lens=60.0)
        if kind == "front34_left":  # in front of the muzzle, weapon's left (+Y)
            d = Vector((0.78, 0.60, 0.42)).normalized() * persp_dist
            return _add_camera("FB_Cam_Front34Left", center + d, center, lens=60.0)
        raise ValueError(kind)

    clay = _make_clay_material()
    wire = _make_wire_material()
    view_layer = bpy.context.view_layer

    plan = [
        ("left_ortho", "left", None, "left orthographic, textured; muzzle points left"),
        ("right_ortho", "right", None, "right orthographic, textured; muzzle points right"),
        ("three_quarter_front", "front34", None, "front three-quarter, textured, right side"),
        ("three_quarter_rear", "rear34", None, "rear three-quarter, textured, right side"),
        ("wireframe", "front34", wire, "three-quarter wireframe over clay"),
        ("clay", "front34", clay, "three-quarter untextured clay"),
        ("textured", "front34_left", None, "front three-quarter, textured, left side"),
    ]
    wanted = [v.strip() for v in views.split(",")] if views != "all" else [p[0] for p in plan]
    then = views.split(",") if views != "all" else []
    if views != "all":
        plan = [p for p in plan if p[0] in wanted]
    cams = {}
    for name, camkind, override, desc in plan:
        if camkind not in cams:
            cams[camkind] = cam_for(camkind)
        scene.camera = cams[camkind]
        view_layer.material_override = override
        scene.render.filepath = str(out_dir / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[fb_render] {name}.png")
    view_layer.material_override = None
    files = [f"{p[0]}.png" for p in plan]
    sheet = None
    if not no_sheet and len(files) > 1:
        sheet = make_sheet(out_dir, files, cols=cols)
    manifest = {
        "format": "frontborne-blender-pipeline-render/1",
        "blend": bpy.data.filepath,
        "engine": f"Blender {bpy.app.version_string} Cycles CPU",
        "resolution": list(res), "samples": samples,
        "bounds_blender_m": {"lo": [round(x, 5) for x in lo], "hi": [round(x, 5) for x in hi],
                             "center": [round(x, 5) for x in center], "size": [round(x, 5) for x in size]},
        "camera_frame": "+X muzzle, +Z up, -Y weapon right; left view camera on +Y, right view on -Y",
        "views": [{"file": f"{n}.png", "camera": c, "description": d} for n, c, _o, d in plan],
        "sheet": sheet,
    }
    fc.write_json(out_dir / "render_manifest.json", manifest)
    return manifest


def main():
    args = parse_args()
    render_views(args.out, tuple(args.res), args.samples, args.views, args.no_sheet, args.sheet_cols, args.bg)


if __name__ == "__main__":
    if bpy is None:
        print("fb_render.py must run inside Blender (blender -b asset.blend --python fb_render.py -- --out DIR)")
        sys.exit(2)
    main()
