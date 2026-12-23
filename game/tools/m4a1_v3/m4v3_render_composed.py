"""Render the composed M4A1 V3 model from the exported LMA modules and kV3Sockets.

This is not a second generator: it reads the same files the game loads
(m4a1_v3_manifest.json -> module LMA + atlas PNG, sockets, default kit) and composes
them the way sf::load_v3_weapon does: the base module at the root, every selected part
at its socket. Nothing from the raw test1.blend object layout is drawn; the .blend is
opened read-only for lights and World only and is never saved.

Run (Blender 5.1.1, headless, from the repository root):
  blender -b --factory-startup --python-exit-code 1 -P game/tools/m4a1_v3/m4v3_render_composed.py -- \
      --src ref/test1.blend --manifest game/assets/m4a1_v3/out/m4a1_v3_manifest.json \
      --out docs/evidence/m4a1_v3

Render kit (one module per slot): base + muzzle_CAN + magazine_LONG + stock_FIELD +
underbarrel_ANGLE + rear_grip_TAPE + optic_AT103 + reticle_CROSS. Optic AT103 and
reticle CROSS replace the preview optic AT101 / reticle DOT: the AT103 is an open
reflex frame, so the orange cross is visible in the frame in every view.

Outputs (1440x810, 8-bit RGB PNG, full colour, no palette):
  m4a1_v3_base.png            base receiver module alone, side view
  m4a1_v3_full_side.png       full kit, side view
  m4a1_v3_full_3q.png         full kit, three-quarter view
  m4a1_v3_full_fp.png         full kit, first-person framing
  m4a1_v3_detail_grip_mag.png full kit, close-up of the pistol grip and magazine
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (REPO / "game/tools/blender_pipeline",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import fb_lma  # noqa: E402

MM = 2.33 / 1000.0  # file unit -> metres (x forward, y up, z left)
KIT_SLOTS = ("muzzle", "magazine", "stock", "underbarrel", "rear_grip", "optic", "reticle")


def preview_material(png_path, name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(png_path), check_existing=True)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    return mat


def add_part(key, entry, atlas_dir, sock):
    """One Blender object per LMA module: LMA local vertex + socket position in the
    file frame (x forward, y up, z left), converted to Blender metres
    (bx = x, by = z, bz = y), with the module's baked atlas. Same composition as
    sf::load_v3_weapon: node position = socket, mesh vertices = module local."""
    lma_path = atlas_dir / entry["lma"]
    model = fb_lma.read_lma(lma_path.read_bytes())
    co, tris, uvloops = [], [], []
    for mesh in model["meshes"]:
        for sub in mesh["submeshes"]:
            base = len(co)
            for v in sub["vertices"]:
                p = v["pos"]
                fx, fy, fz = p[0] + sock[0], p[1] + sock[1], p[2] + sock[2]
                co.append((fx * MM, fz * MM, fy * MM))
            idx = sub["indices"]
            for t in range(0, len(idx), 3):
                a, b, c = idx[t], idx[t + 1], idx[t + 2]
                tris.append((base + a, base + c, base + b))  # mirror back to Blender: reverse winding
                for j in (a, c, b):
                    v = sub["vertices"][j]
                    uvloops.append((v["uv"][0], 1.0 - v["uv"][1]))
    me = bpy.data.meshes.new("M4V3_" + key)
    me.from_pydata(co, [], tris)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for i, loop in enumerate(me.loops):
        uvl.data[i].uv = uvloops[i]
    for poly in me.polygons:
        poly.use_smooth = True
    me.materials.append(preview_material(atlas_dir / entry["atlas_png"], "M4V3_" + key))
    ob = bpy.data.objects.new("M4V3_" + key, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob, len(co), len(tris)


def make_camera(name, loc, target=None, ortho=None, lens=55.0, rot=None):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.clip_start = 0.02
    if ortho:
        cam.type = "ORTHO"
        cam.ortho_scale = ortho
    ob = bpy.data.objects.new(name, cam)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    if rot is not None:
        ob.rotation_euler = rot
    else:
        d = Vector(target) - Vector(loc)
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--only", default="")
    ap.add_argument("--fp-loc", default="")
    ap.add_argument("--fp-target", default="")
    ap.add_argument("--fp-lens", type=float, default=0.0)
    ap.add_argument("--tq-lens", type=float, default=60.0)
    ap.add_argument("--fp-rot", default="")
    ap.add_argument("--diag", action="store_true")
    args = ap.parse_args(argv)
    man_path = Path(args.manifest).resolve()
    man = json.loads(man_path.read_text())
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    lma_dir = man_path.parent
    sockets = man["sockets"]
    mods = man["modules"]
    preview = man["preview"]

    # The preview kit, one module per slot. Optic AT103 (open reflex frame) and reticle
    # CROSS (GS174) replace the preview optic AT101 and reticle DOT: the AT103 has no
    # tube, so the orange cross is visible in the open frame in every view. The other
    # slots use the default preview part.
    kit = ["base"]
    kit_override = {"reticle": "CROSS", "optic": "AT103"}
    for slot in KIT_SLOTS:
        variant = kit_override.get(slot, str(preview.get(slot, "")))
        key = f"{slot}_{variant}"
        if key not in mods:
            raise SystemExit(f"kit module {key} is not in the manifest")
        kit.append(key)
    if len(set(kit)) != len(kit):
        raise SystemExit("two modules share a slot in the render kit")

    bpy.ops.wm.open_mainfile(filepath=str(Path(args.src).resolve()))
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        if ob.type in ("MESH", "CURVE", "FONT", "CAMERA"):
            ob.hide_render = True
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.film_transparent = False
    scene.render.dither_intensity = 0.0

    objs = {}
    lo = [1e18] * 3
    hi = [-1e18] * 3
    for key in kit:
        e = mods[key]
        sock = [0.0, 0.0, 0.0] if e["socket"] == "M4A1_ROOT" else sockets[e["socket"]]
        ob, nv, nt = add_part(key, e, lma_dir, sock)
        objs[key] = ob
        print(f"RENDER PART {key:20s} lma={e['lma']} socket={e['socket']} {sock} verts={nv} tris={nt}")
        xs = [v.co.x for v in ob.data.vertices]
        ys = [v.co.y for v in ob.data.vertices]
        zs = [v.co.z for v in ob.data.vertices]
        for i, (a, b) in enumerate(((min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs)))):
            lo[i] = min(lo[i], a)
            hi[i] = max(hi[i], b)
    print(f"RENDER KIT {kit}")
    print(f"RENDER BOUNDS m x[{lo[0]:.3f},{hi[0]:.3f}] y[{lo[1]:.3f},{hi[1]:.3f}] z[{lo[2]:.3f},{hi[2]:.3f}]")

    def show(keys):
        for k, ob in objs.items():
            ob.hide_render = k not in keys

    cx = 0.5 * (lo[0] + hi[0])
    cz = 0.5 * (lo[2] + hi[2])
    # base-only bounds for its own framing
    b = objs["base"]
    bxs = [v.co.x for v in b.data.vertices]
    bzs = [v.co.z for v in b.data.vertices]
    bcx = 0.5 * (min(bxs) + max(bxs))
    bcz = 0.5 * (min(bzs) + max(bzs))
    bw = (max(bxs) - min(bxs)) + 0.07

    fp_rot = None
    fp_loc = (-0.52, -0.21, 0.085)
    fp_target = (0.15, 0.01, -0.075)
    fp_lens = 33.0
    if args.fp_rot:
        fp_rot = tuple(float(x) for x in args.fp_rot.split(","))
    if args.fp_loc:
        fp_loc = tuple(float(x) for x in args.fp_loc.split(","))
    if args.fp_target:
        fp_target = tuple(float(x) for x in args.fp_target.split(","))
    if args.fp_lens:
        fp_lens = args.fp_lens
    views = [
        ("m4a1_v3_base.png", ["base"],
         make_camera("C_base", (bcx, -1.5, bcz), ortho=bw, rot=(math.pi / 2, 0.0, 0.0))),
        ("m4a1_v3_full_side.png", kit,
         make_camera("C_side", (cx, -1.5, cz), ortho=(hi[0] - lo[0]) + 0.07, rot=(math.pi / 2, 0.0, 0.0))),
        ("m4a1_v3_full_3q.png", kit,
         make_camera("C_3q", (-0.70, -1.20, 0.42), target=(cx - 0.050, 0.0, cz), lens=args.tq_lens)),
        # First-person framing: camera at the shooter's right shoulder behind the stock,
        # looking forward along the gun (wide lens as in a game view model); the stock is
        # close in the lower-left of the frame, as held.
        ("m4a1_v3_full_fp.png", kit,
         make_camera("C_fp", fp_loc, target=None if fp_rot else fp_target, lens=fp_lens, rot=fp_rot)),
        ("m4a1_v3_detail_grip_mag.png", kit,
         make_camera("C_detail", (-0.015, -1.5, -0.112), ortho=0.40, rot=(math.pi / 2, 0.0, 0.0))),
    ]
    if args.diag:
        views.append(("diag_optic_side.png", kit,
                      make_camera("C_d1", (-0.042, -1.5, 0.058), ortho=0.18, rot=(math.pi / 2, 0.0, 0.0))))
        views.append(("diag_optic_rear.png", kit,
                      make_camera("C_d2", (-0.26, -0.035, 0.075), target=(-0.042, 0.0, 0.058), lens=70.0)))
        views.append(("diag_optic_front.png", kit,
                      make_camera("C_d3", (0.21, -0.045, 0.09), target=(-0.042, 0.0, 0.058), lens=70.0)))
    only = set(x for x in args.only.split(",") if x)
    for fname, keys, cam in views:
        if only and fname not in only:
            continue
        show(keys)
        scene.camera = cam
        scene.render.filepath = str(out_dir / fname)
        bpy.ops.render.render(write_still=True)
        size = (out_dir / fname).stat().st_size
        print(f"RENDERED {fname} {size} bytes")
    print("RENDER DONE")


if __name__ == "__main__":
    main()
