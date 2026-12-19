#!/usr/bin/env python3
"""Blender (headless) preview renderer for the M4A1 material benchmark.

Run inside Blender:
  blender --background --python render_m4a1_previews.py -- \
      --model model.obj|glb|gltf|blend --texture sf_a_g_m4a1_hq.png \
      --out previews --prefix m4a1 [--views right,left,front3q,rear3q,fp,ads,detail] \
      [--width 1280 --height 720 --samples 24] [--sight-ratio 0.94]

It imports the actual model, replaces its materials with a neutral Principled BSDF that
only uses the supplied diffuse atlas (the same single-texture limitation as the game's
`ps_model`), lights it with studio area lights, and renders with Cycles CPU. It does not
edit the model. Camera coordinates assume the imported weapon runs along Blender +X
(muzzle) with +Z up and the right side at -Y; that is what Blender's OBJ importer gives
for the game's X-forward / Y-up / Z-right frame, and what Blender's glTF importer gives
for a Y-up glTF rotated to Z-up.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--texture", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prefix", default="m4a1")
    ap.add_argument("--views", default="right,left,front3q,rear3q,fp,ads,detail,detail_left")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--sight-ratio", type=float, default=0.94)
    ap.add_argument("--yaw", type=float, default=0.0, help="rotate the model about Z before framing (degrees)")
    return ap.parse_args(argv)


def clear_objects():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for item in list(coll):
            if item.users == 0:
                coll.remove(item)


def import_model(path: Path):
    ext = path.suffix.lower()
    before = set(o.name for o in bpy.context.scene.objects)
    if ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".blend":
        with bpy.data.libraries.load(str(path), link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
        for ob in data_to.objects:
            if ob is not None:
                bpy.context.scene.collection.objects.link(ob)
    else:
        raise SystemExit(f"unsupported model format: {ext}")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise SystemExit("no mesh objects were imported")
    return meshes


def world_bounds(meshes):
    lo = Vector((1e30, 1e30, 1e30))
    hi = Vector((-1e30, -1e30, -1e30))
    for ob in meshes:
        for c in ob.bound_box:
            p = ob.matrix_world @ Vector(c)
            lo.x, lo.y, lo.z = min(lo.x, p.x), min(lo.y, p.y), min(lo.z, p.z)
            hi.x, hi.y, hi.z = max(hi.x, p.x), max(hi.y, p.y), max(hi.z, p.z)
    return lo, hi


def apply_preview_material(meshes, texture_path: Path):
    mat = bpy.data.materials.new("M4A1_Preview_Diffuse")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(texture_path), check_existing=False)
    img.colorspace_settings.name = "sRGB"
    tex.image = img
    tex.interpolation = "Linear"
    tex.extension = "EXTEND"
    bsdf.inputs["Roughness"].default_value = 0.58
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.42
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    for ob in meshes:
        ob.data.materials.clear()
        ob.data.materials.append(mat)


def prepare(meshes, args):
    clear_objects()
    meshes = import_model(Path(args.model))
    # apply a yaw correction if the model's length is not along X
    if abs(args.yaw) > 1e-6:
        for ob in meshes:
            ob.rotation_euler.rotate_axis("Z", math.radians(args.yaw))
        bpy.context.view_layer.update()
    lo, hi = world_bounds(meshes)
    ext = hi - lo
    if ext.y > ext.x and ext.y > ext.z:
        # model runs along Y in Blender: rotate 90 degrees so length is X
        for ob in meshes:
            ob.matrix_world = ob.matrix_world @ Matrix.Rotation(math.radians(-90.0), 4, "Z")
        bpy.context.view_layer.update()
        lo, hi = world_bounds(meshes)
        ext = hi - lo
    length = max(ext.x, ext.y, ext.z)
    scale = 0.84 / length
    for ob in meshes:
        ob.location *= scale
        ob.scale = ob.scale * scale
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for ob in meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo, hi = world_bounds(meshes)
    apply_preview_material(meshes, Path(args.texture))
    return meshes, lo, hi


def make_scene(args):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    # dark neutral studio backdrop
    world = bpy.data.worlds.new("M4A1_World")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.028, 0.033, 0.042, 1.0)
    bg.inputs["Strength"].default_value = 0.30
    scene.world = world
    # camera
    cam_data = bpy.data.cameras.new("M4A1_Cam")
    cam = bpy.data.objects.new("M4A1_Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    # lights
    lights = []
    for name, size, energy, color in (("Key", 1.1, 38.0, (1.0, 0.97, 0.92)),
                                      ("Fill", 1.6, 15.0, (0.78, 0.86, 1.0)),
                                      ("Rim", 0.8, 28.0, (0.85, 0.92, 1.0))):
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = "DISK"
        ld.size = size
        ld.energy = energy
        ld.color = color
        ob = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(ob)
        lights.append(ob)
    return cam, lights


def aim(ob, eye: Vector, target: Vector):
    ob.location = eye
    d = target - eye
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def place_lights(lights, eye: Vector, target: Vector, strength=1.0):
    fwd = (target - eye).normalized()
    right = fwd.cross(Vector((0.0, 0.0, 1.0))).normalized()
    up = right.cross(fwd).normalized()
    key, fill, rim = lights
    aim(key, target - fwd * 0.65 - right * 0.55 + up * 0.75, target)
    aim(fill, target - fwd * 0.55 + right * 0.85 + up * 0.15, target)
    aim(rim, target + fwd * 0.65 + right * 0.30 + up * 0.55, target)
    key.data.energy = 38.0 * strength
    fill.data.energy = 15.0 * strength
    rim.data.energy = 28.0 * strength


def make_views(lo, hi, sight_ratio):
    c = (lo + hi) * 0.5
    ext = hi - lo
    L = ext.x
    H = ext.z
    Wd = ext.y
    aspect = 16.0 / 9.0
    views = {}

    def ortho(name, eye, target, scale_wh):
        w, h = scale_wh
        views[name] = {"eye": eye, "target": target, "ortho": max(w, h * aspect) * 1.05}

    def persp(name, eye, target, lens):
        views[name] = {"eye": eye, "target": target, "lens": lens}

    D = L * 2.2
    # right side = -Y (ejection port side), left side = +Y
    ortho("right", c + Vector((0.0, -D, 0.0)), c, (L, H))
    ortho("left", c + Vector((0.0, D, 0.0)), c, (L, H))
    persp("front3q", c + Vector((0.62, -0.74, 0.30)).normalized() * L * 2.25, c, 62.0)
    persp("rear3q", c + Vector((-0.62, -0.74, 0.30)).normalized() * L * 2.25, c, 62.0)
    # detail close-up of the receiver / markings, right side
    det_c = Vector((c.x - L * 0.02, c.y, lo.z + H * 0.64))
    ortho("detail", det_c + Vector((0.0, -D, 0.0)), det_c, (L * 0.46, L * 0.30))
    ortho("detail_left", det_c + Vector((0.0, D, 0.0)), det_c, (L * 0.46, L * 0.30))
    # first-person hip fire: eye behind the stock, slightly right (shooter's right = -Y) and above
    sight_z = lo.z + H * sight_ratio
    hip_eye = Vector((c.x - L * 0.25, 0.070, sight_z + H * 0.025))
    hip_tgt = Vector((hi.x, 0.035, sight_z - H * 0.015))
    persp("fp", hip_eye, hip_tgt, 28.0)
    # aiming down sights: eye on the iron sight line behind the rear sight
    ads_eye = Vector((c.x - L * 0.30, 0.0, sight_z))
    ads_tgt = Vector((hi.x, 0.0, sight_z))
    persp("ads", ads_eye, ads_tgt, 46.0)
    persp("top3q", c + Vector((0.25, -0.55, 0.80)).normalized() * L * 2.25, c, 62.0)
    return views


def render_view(cam, lights, view, path: Path, width, height):
    if "ortho" in view:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = view["ortho"]
    else:
        cam.data.type = "PERSP"
        cam.data.lens = view["lens"]
    cam.data.clip_start = 0.005
    cam.data.clip_end = 100.0
    aim(cam, view["eye"], view["target"])
    place_lights(lights, view["eye"], view["target"])
    bpy.context.scene.render.filepath = str(path)
    bpy.context.scene.cycles.seed = 7
    bpy.ops.render.render(write_still=True)


def main():
    args = parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    meshes, lo, hi = prepare(None, args)
    print(f"BOUNDS lo={tuple(round(v, 4) for v in lo)} hi={tuple(round(v, 4) for v in hi)}")
    cam, lights = make_scene(args)
    views = make_views(lo, hi, args.sight_ratio)
    for name in [v.strip() for v in args.views.split(",") if v.strip()]:
        if name not in views:
            print("skip unknown view", name)
            continue
        p = out / f"{args.prefix}_{name}.png"
        render_view(cam, lights, views[name], p, args.width, args.height)
        print("RENDERED", p, p.stat().st_size if p.exists() else 0)


if __name__ == "__main__":
    main()
