"""Frontborne M4A1 V3 export pipeline (Blender 5.1.1, headless).

Reads the approved test1.blend reference and NEVER writes to it.  It builds one LMA
module per interchangeable component, unwraps UVs, bakes the procedural colours to
one DXT1 atlas per module, validates the LMA, and renders evidence images.

Run:
  blender -b --factory-startup --python-exit-code 1 -P m4v3_export.py -- \
      --src ref/test1.blend --out game/assets/m4a1_v3/out --evidence docs/evidence/m4a1_v3

Frame: engine weapon frame +X muzzle, +Y up, +Z shooter's left, 2.33 mm per unit.
Scene world units are metres (root scale 0.001); conversion to engine file units is
the mirror (x, z, y) * 1000 / 2.33 proven in game/tools/blender_pipeline (winding
is reversed).
"""
import bpy, bmesh, json, math, os, sys, hashlib, time, argparse, struct
from pathlib import Path
from mathutils import Vector

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (REPO / "game/tools/blender_pipeline", REPO / "game/tools/texgen_lib", REPO / "game/tools/blender_pipeline"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import fb_lma, fb_common  # noqa: E402
try:
    import dds as ddsmod  # texgen_lib/dds.py
except Exception:  # pragma: no cover
    ddsmod = None

MM_PER_UNIT = 2.33
# test1.blend world units are METRES: 1 BU = 1000 mm -> K_FILE engine units per BU
K_FILE = 1000.0 / MM_PER_UNIT
SLOTS = ("receiver", "barrel", "muzzle", "handguard", "underbarrel", "rear_grip", "stock",
         "magazine", "ammo", "optic", "reticle", "laser", "skin", "charm")
# Variant slot -> engine socket empty (from test1.blend hierarchy).
VARIANT_SOCKET = {
    "muzzle": "Socket_Muzzle", "underbarrel": "Socket_Underbarrel", "stock": "Socket_Stock",
    "magazine": "Socket_Magazine", "rear_grip": "Socket_RearGrip", "optic": "Socket_Optic",
    "reticle": "Socket_Reticle",
}
# Real Gunsmith part codes on main that these variants replace in the same slot.
# None = no matching part id on main; the variant stays a V3-only option.
GUNSMITH = {
    ("muzzle", "CAN"): ("AT204", "gs_muzzle_at204"),
    ("muzzle", "VENT"): ("AT201", "gs_muzzle_at201"),
    ("underbarrel", "VERT"): ("AT301", "gs_underbarrel_at301"),
    ("underbarrel", "ANGLE"): ("AT302", "gs_underbarrel_at302"),
    ("stock", "FIELD"): ("GS141", "gs_stock_m4_gs141"),
    ("stock", "LIGHT"): ("GS142", "gs_stock_m4_gs142"),
    ("magazine", "LONG"): ("AT401", "gs_magazine_at401"),
    ("magazine", "SHORT"): ("AT404", "gs_magazine_at404"),
    ("rear_grip", "TAPE"): ("GS131", "gs_rear_grip_m4_gs131"),
    ("optic", "AT101"): ("AT101", "gs_optic_at101"),
    ("optic", "AT102"): ("AT102", "gs_optic_at102"),
    ("optic", "AT103"): ("AT103", "gs_optic_at103"),
    ("reticle", "DOT"): ("GS173", "gs_reticle_m4_mil_dot"),
    ("reticle", "CIRCLE"): ("GS171", "gs_reticle_m4_circle_dot"),
    ("reticle", "CHEVRON"): ("GS172", "gs_reticle_m4_chevron"),
    ("reticle", "CROSS"): (None, None),
    ("receiver", "BASE"): ("GS101", "gs_receiver_m4_standard"),
    ("handguard", "BASE"): ("GS121", "gs_handguard_m4_gs121"),
    ("barrel", "BASE"): (None, None),
}
PATHS = {"base": "game/assets/m4a1_v3/out"}
V3NORMALS = {}
# Composed-model fixes (defect report on main 923a1de):
# - rear_grip_TAPE (GS131) bands are refitted around the base pistol grip (Ergonomic_Pistol_Grip
#   and its Grip_* parts) so the wrap sits on the grip and no longer reads as a second magazine.
# - Socket_Underbarrel moves 5.0 mm up (file y -13.3047 -> -11.1588) so the ANGLE/VERT rail foot
#   clamps the handguard rail. Module local geometry stays as authored; the assembled preview
#   assets (default/fp/tp/icon) get the same 5.0 mm lift so they match the composed model.
UNDERBARREL_LIFT_M = 0.005
SOCKET_OVERRIDE = {"Socket_Underbarrel": (75.1073, -11.1588, 0.0)}
GRIP_OBJECT_PREFIXES = ("Ergonomic_Pistol_Grip", "Grip_")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fpoint(v_bl, pivot_bl):
    """Blender world (metres) relative to pivot -> engine file units (mirror x,z,y)."""
    rx = v_bl[0] - pivot_bl[0]
    ry = v_bl[1] - pivot_bl[1]
    rz = v_bl[2] - pivot_bl[2]
    return (rx * K_FILE, rz * K_FILE, ry * K_FILE)


def fdir(n_bl):
    v = Vector((n_bl[0], n_bl[2], n_bl[1]))
    if v.length < 1e-9:
        return (0.0, 1.0, 0.0)
    v.normalize()
    return (v.x, v.y, v.z)


def eval_world_verts(ob, dg):
    """World-space vertices (metres, Blender axes) of one evaluated object."""
    oe = ob.evaluated_get(dg)
    me = oe.to_mesh()
    try:
        mw = oe.matrix_world.copy()
        return [mw @ v.co for v in me.vertices]
    finally:
        oe.to_mesh_clear()


def compute_fit_maps(base_objs, modules, dg):
    """World-space fits for the composed model. Returns (tape_fit, assembled_fit, report).
    tape_fit: band object name -> ('tape', current_cx, target_cx, scale_x, scale_y).
    assembled_fit: tape rules plus ('lift', +5 mm) for the underbarrel objects."""
    grip_pts = []
    for o in base_objs:
        if o.name.startswith(GRIP_OBJECT_PREFIXES):
            grip_pts.extend(eval_world_verts(o, dg))
    body_ob = bpy.data.objects.get("Ergonomic_Pistol_Grip")
    grip_body = eval_world_verts(body_ob, dg) if body_ob is not None else []
    tape_fit = {}
    report = {"underbarrel_lift_mm": UNDERBARREL_LIFT_M * 1000.0, "tape_fit_mm": {}}
    for o in modules.get("rear_grip_TAPE", {}).get("objects", []):
        pts = eval_world_verts(o, dg)
        zs = [p.z for p in pts]
        z0, z1 = min(zs), max(zs)
        band = [p for p in grip_pts if z0 - 0.002 <= p.z <= z1 + 0.002]
        body_band = [p for p in grip_body if z0 - 0.002 <= p.z <= z1 + 0.002]
        if len(body_band) < 10:
            zc = 0.5 * (z0 + z1)
            body_band = [p for p in grip_body if abs(p.z - zc) < 0.01]
        if not body_band:
            body_band = band
        gx0 = min(p.x for p in body_band)
        gx1 = max(p.x for p in body_band)
        gy = max(abs(p.y) for p in band) if band else 0.017
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        x0, x1 = min(xs), max(xs)
        tx0 = gx0 - 0.0020
        tx1 = gx1 + 0.0020
        sx = (tx1 - tx0) / max(1e-6, x1 - x0)
        ty = max(abs(min(ys)), abs(max(ys)))
        sy = (gy + 0.0012) / max(1e-6, ty)
        tape_fit[o.name] = ("tape", 0.5 * (x0 + x1), 0.5 * (tx0 + tx1), sx, sy)
        report["tape_fit_mm"][o.name] = {
            "grip_x_mm": [round(gx0 * 1000, 1), round(gx1 * 1000, 1)],
            "wrap_x_mm": [round(tx0 * 1000, 1), round(tx1 * 1000, 1)],
            "scale_x": round(sx, 3), "scale_y": round(sy, 3)}
    assembled_fit = dict(tape_fit)
    lifted = []
    for key in ("underbarrel_ANGLE", "underbarrel_VERT"):
        for o in modules.get(key, {}).get("objects", []):
            assembled_fit[o.name] = ("lift", UNDERBARREL_LIFT_M)
            lifted.append(o.name)
    report["underbarrel_objects"] = sorted(lifted)
    return tape_fit, assembled_fit, report


def world_bounds_file(objs, fit, dg):
    """Intended composed-model bbox in file units (x forward, y up, z left), from the
    object world vertices after the fit rules (tape refit / underbarrel lift)."""
    lo = [1e18, 1e18, 1e18]
    hi = [-1e18, -1e18, -1e18]
    for ob in objs:
        if ob.type not in ("MESH", "CURVE", "FONT"):
            continue
        rule = fit.get(ob.name) if fit else None
        for p in eval_world_verts(ob, dg):
            w = p.copy()
            if rule:
                if rule[0] == "tape":
                    w.x = rule[2] + (w.x - rule[1]) * rule[3]
                    w.y *= rule[4]
                elif rule[0] == "lift":
                    w.z += rule[1]
            f = (w.x * K_FILE, w.z * K_FILE, w.y * K_FILE)
            for i in range(3):
                lo[i] = min(lo[i], f[i])
                hi[i] = max(hi[i], f[i])
    return [[round(v, 2) for v in lo], [round(v, 2) for v in hi]]


def build_object(name, sources, pivot_mm, dg, out_dir, mat_list, fit=None):
    """sources: list of (bpy object, hide_flag_skip). Returns a Blender object in
    Blender coordinates (file <- Blender via mirror) ready for UV unwrap and bake.
    fit: optional world-space rules by object name (tape refit, underbarrel lift)."""
    verts = []
    normals = []
    faces = []
    face_mats = []
    for ob in sources:
        if ob.type not in ("MESH", "CURVE", "FONT"):
            continue
        rule = fit.get(ob.name) if fit else None
        oe = ob.evaluated_get(dg)
        me = oe.to_mesh()  # curves and text are converted to triangles here, in memory
        try:
            me.calc_loop_triangles()
            mw = oe.matrix_world.copy()
            # per-corner custom normals if present
            try:
                cn = [tuple(n.vector) for n in me.corner_normals]
            except Exception:
                cn = None
            mat_names = [s.material.name if s.material else "default" for s in ob.material_slots] or ["default"]
            for tri in me.loop_triangles:
                poly = me.polygons[tri.polygon_index]
                mname = mat_names[poly.material_index] if poly.material_index < len(mat_names) else mat_names[0]
                if mname not in mat_list:
                    mat_list.append(mname)
                mi = mat_list.index(mname)
                base = len(verts)
                for li in tri.loops:
                    vi = me.loops[li].vertex_index
                    w = mw @ me.vertices[vi].co
                    if rule:
                        if rule[0] == "tape":
                            w.x = rule[2] + (w.x - rule[1]) * rule[3]
                            w.y *= rule[4]
                        elif rule[0] == "lift":
                            w.z += rule[1]
                    # mesh is stored relative to the socket pivot, in Blender axes
                    verts.append((w.x - pivot_mm[0], w.y - pivot_mm[1], w.z - pivot_mm[2]))
                faces.append((base, base + 1, base + 2))
                face_mats.append(mi)
                for k in range(3):
                    li = tri.loops[k]
                    vi = me.loops[li].vertex_index
                    w = mw @ me.vertices[vi].co
                    nm = cn[li] if cn else tuple(me.vertices[vi].normal)
                    r = mw.to_3x3() @ Vector(nm)
                    if rule:
                        if rule[0] == "tape":
                            r.x /= rule[3]
                            r.y /= rule[4]
                        elif rule[0] == "lift":
                            pass
                    normals.append(fdir(r))  # file-frame direction
        finally:
            oe.to_mesh_clear()
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    for mname in mat_list:
        me.materials.append(bpy.data.materials.get(mname) or bpy.data.materials.new(mname))
    for poly, mi in zip(me.polygons, face_mats):
        poly.material_index = mi
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = pivot_mm  # preview placement at the socket; LMA ignores object location
    V3NORMALS[ob.name] = normals
    return ob


def unwrap(ob):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.0, island_margin=0.003, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake_atlas(ob, size, png_path, stem, out_dir, samples=1):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = max(1, samples)
    scene.cycles.use_denoising = False
    img = bpy.data.images.new(stem + "_atlas", size, size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "sRGB"
    img.generated_color = (0.05, 0.05, 0.05, 1.0)
    tmp_mats = []
    for slot in ob.material_slots:
        src = slot.material
        mat = src.copy()
        mat.name = "BAKE_" + src.name
        mat.use_nodes = True
        nt = mat.node_tree
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node
        slot.material = mat
        tmp_mats.append(mat)
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    scene.render.bake.margin = max(2, size // 128)
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=max(2, size // 128), use_clear=True)
    img.filepath_raw = str(png_path)
    img.file_format = "PNG"
    img.save()
    # DDS from the saved PNG (pure python reader) -> DXT1 + full mips
    w, h, rgb = fb_common.png_read_rgb(png_path)
    if ddsmod is None:
        raise RuntimeError("texgen_lib/dds.py not importable")
    dds_bytes = ddsmod.make_dds(rgb, w, h, mips=True)
    dds_path = out_dir / (stem + ".dds")
    dds_path.write_bytes(dds_bytes)
    for slot, mat in zip(ob.material_slots, tmp_mats):
        slot.material = None
    for mat in tmp_mats:
        bpy.data.materials.remove(mat)
    return dds_path, png_path


def lma_from_object(ob, module_name, texture_stem, mat_list, extra_nodes=None):
    me = ob.data
    me.calc_loop_triangles()
    uvl = me.uv_layers.active
    try:
        cn = [tuple(n.vector) for n in me.corner_normals]
    except Exception:
        cn = None
    subs = {i: {"material": i, "vertices": [], "indices": [], "_map": {}, "source": mat_list[i]} for i in range(len(mat_list))}
    snorm = V3NORMALS.get(ob.name) if len(me.loops) == len(V3NORMALS.get(ob.name, [])) else None
    blo = [1e18, 1e18, 1e18]
    bhi = [-1e18, -1e18, -1e18]
    for tri in me.loop_triangles:
        mi = me.polygons[tri.polygon_index].material_index
        sub = subs[mi]
        made = []
        for li in tri.loops:
            vi = me.loops[li].vertex_index
            v = me.vertices[vi]
            # Blender preview coords are file*mm in Blender order -> convert to file units
            p = (v.co.x * K_FILE, v.co.z * K_FILE, v.co.y * K_FILE)
            for ai in range(3):
                blo[ai] = min(blo[ai], p[ai]); bhi[ai] = max(bhi[ai], p[ai])
            if snorm:
                n = Vector(snorm[li])  # already file frame
            else:
                nm = cn[li] if cn else tuple(v.normal)
                n = Vector((nm[0], nm[2], nm[1]))
            if n.length < 1e-9:
                n = Vector((0, 1, 0))
            n.normalize()
            uv = tuple(uvl.data[li].uv) if uvl else (0.0, 0.0)
            # Direct3D v: Blender v is bottom-up, file v is top-down
            uv = (float(uv[0]), float(1.0 - uv[1]))
            key = (round(p[0], 4), round(p[1], 4), round(p[2], 4), round(n.x, 3), round(n.y, 3), round(n.z, 3),
                   round(uv[0], 4), round(uv[1], 4))
            idx = sub["_map"].get(key)
            if idx is None:
                idx = len(sub["vertices"])
                sub["_map"][key] = idx
                sub["vertices"].append({"original": idx, "pos": p, "normal": (n.x, n.y, n.z), "uv": uv})
            made.append(idx)
        # mirror (x,z,y) flips winding: reverse triangle order in file space
        sub["indices"].extend((made[0], made[2], made[1]))
    nodes = [{"name": "SF_B_root", "parent": "", "pos": (0.0, 0.0, 0.0), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)}]
    if extra_nodes:
        nodes.extend(extra_nodes)
    mesh_node = len(nodes)
    nodes.append({"name": module_name, "parent": "SF_B_root", "pos": (0.0, 0.0, 0.0),
                  "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)})
    materials = [{"name": m, "layers": [texture_stem]} for m in mat_list]
    submeshes = []
    for i in range(len(mat_list)):
        s = subs[i]
        if s["indices"]:
            submeshes.append({"material": i, "vertices": s["vertices"], "indices": s["indices"]})
        del s["_map"]
    mesh = {"node": mesh_node, "original_vertices": sum(len(s["vertices"]) for s in submeshes) or 1,
            "uv_sets": 1, "unknown": 0, "submeshes": submeshes}
    model = {"kind": "LMA", "nodes": nodes, "materials": materials, "meshes": [mesh], "motion": []}
    model["_bounds"] = ([round(x, 1) for x in blo], [round(x, 1) for x in bhi])
    return model


def build_camera(name, loc_bl, look_at_bl, lens=70.0, ortho=None):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    if ortho:
        cam.type = "ORTHO"
        cam.ortho_scale = ortho
    ob = bpy.data.objects.new(name, cam)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc_bl
    d = Vector(look_at_bl) - Vector(loc_bl)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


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


def decimate_to(ob, budget):
    n = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if n <= budget:
        return n
    ratio = max(0.02, budget / float(n))
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    mod = ob.modifiers.new("budget", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--evidence", default="")
    ap.add_argument("--atlas-base", type=int, default=1024)
    ap.add_argument("--atlas-variant", type=int, default=512)
    ap.add_argument("--samples", type=int, default=1)
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args(argv)
    src = Path(args.src).resolve()
    out = Path(args.out).resolve()
    ev = Path(args.evidence).resolve() if args.evidence else None
    out.mkdir(parents=True, exist_ok=True)
    if ev:
        ev.mkdir(parents=True, exist_ok=True)
    src_hash = sha256(src)
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=str(src))
    scene = bpy.context.scene
    # Hidden variant objects are not evaluated by the depsgraph and keep stale matrices.
    # Un-hide them in memory ONLY (the file is never saved) so every matrix_world is the
    # true metre-space transform under M4A1_ROOT (root scale 0.001, children in mm).
    def walk_col(c):
        c.hide_viewport = False
        for o in c.objects:
            o.hide_viewport = False
            o.hide_set(False)
        for ch in c.children:
            walk_col(ch)
    def walk_lc(lc):
        lc.exclude = False
        lc.hide_viewport = False
        walk_col(lc.collection)
        for ch in lc.children:
            walk_lc(ch)
    for o in bpy.data.objects:
        o.hide_viewport = False
        o.hide_set(False)
    walk_lc(bpy.context.view_layer.layer_collection)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    root = bpy.data.objects["M4A1_ROOT"]
    root_w = root.matrix_world.translation.copy()
    socket_m = {}  # socket position relative to root, in Blender metres (Blender axes)
    for o in bpy.data.objects:
        if o.type == "EMPTY" and (o.name.startswith("Socket_") or o.get("frontborne_socket")):
            socket_m[o.name] = o.matrix_world.translation - root_w
    sockets_blend = {k: fpoint(v, Vector((0.0, 0.0, 0.0))) for k, v in socket_m.items()}  # file frame
    sockets = dict(sockets_blend)
    sockets.update(SOCKET_OVERRIDE)  # composed-model fixes (Socket_Underbarrel +5 mm)
    preview = {}
    try:
        preview = json.loads(str(root.get("fb4_preview", "{}")))
    except Exception:
        preview = {}
    # ---- classify objects -------------------------------------------------------
    modules = {}  # key -> {'slot','variant','objects':[]}
    base_objs, skipped_hidden = [], 0
    for o in bpy.data.objects:
        if o.type not in ("MESH", "CURVE", "FONT"):
            continue
        slot, variant = None, None
        if "frontborne_workshop_4" in o:
            slot = str(o["frontborne_workshop_4"])
            variant = str(o.get("variant", ""))
        elif "fb_v3_optics" in o:
            v = str(o["fb_v3_optics"])
            slot = "optic" if v.startswith("AT") else "reticle"
            variant = v
        if slot and variant:
            key = f"{slot}_{variant}"
            modules.setdefault(key, {"slot": slot, "variant": variant, "objects": []})["objects"].append(o)
        else:
            if o.hide_render:
                skipped_hidden += 1
                continue
            base_objs.append(o)
    # ---- base module ------------------------------------------------------------
    manifest = {"source": {"file": src.name, "sha256": src_hash, "size": src.stat().st_size},
                "converted_non_mesh_to_mesh": [{"name": o.name, "type": o.type, "hide_render": o.hide_render,
                                                "text": getattr(o.data, "body", "") if o.type == "FONT" else ""}
                                               for o in bpy.data.objects if o.type in ("FONT", "CURVE")],
                "frame": {"forward": "+X", "up": "+Y", "left": "+Z", "mm_per_unit": MM_PER_UNIT},
                "sockets": {k: [round(c, 4) for c in v] for k, v in sockets.items()},
                "preview": preview, "modules": {}, "skipped_hidden_base_objects": skipped_hidden}
    extra = []
    for name, eng in (("flame", "Socket_Muzzle"), ("cartridge", "Socket_Ejection"), ("sight", "Socket_Optic")):
        p = sockets.get(eng, (0.0, 0.0, 0.0))
        extra.append({"name": name, "parent": "SF_B_root", "pos": tuple(p), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)})
    for sname, p in sockets.items():
        if sname not in ("Socket_Muzzle", "Socket_Ejection", "Socket_Optic"):
            extra.append({"name": sname, "parent": "SF_B_root", "pos": tuple(p), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)})
    only = set(x for x in args.only.split(",") if x)
    old_manifest = out / "m4a1_v3_manifest.json"
    if only and old_manifest.exists():
        try:
            prev = json.loads(old_manifest.read_text())
            manifest["modules"] = {k: v for k, v in prev.get("modules", {}).items() if k not in only}
        except Exception:
            pass
    tape_fit, assembled_fit, fit_report = compute_fit_maps(base_objs, modules, dg)
    module_fits = {"rear_grip_TAPE": tape_fit}
    jobs = [("base", None, None, base_objs, root_w, args.atlas_base, extra)]
    for key, mod in sorted(modules.items()):
        sock = VARIANT_SOCKET.get(mod["slot"], "Socket_Receiver")
        pivot_w = root_w + socket_m.get(sock, Vector((0.0, 0.0, 0.0)))
        jobs.append((key, mod["slot"], mod["variant"], mod["objects"], pivot_w, args.atlas_variant, None))
    # default composed kit, then budgets
    def variant_objs(slot, variant):
        return modules.get(f"{slot}_{variant}", {}).get("objects", [])
    default_objs = list(base_objs)
    for slot, key in (("muzzle", "muzzle"), ("magazine", "magazine"), ("stock", "stock"),
                      ("underbarrel", "underbarrel"), ("rear_grip", "rear_grip"),
                      ("optic", "optic"), ("reticle", "reticle")):
        default_objs += variant_objs(slot, str(preview.get(key, "")))
    jobs.append(("default", None, None, default_objs, root_w, 2048, extra))
    jobs.append(("fp", None, None, default_objs, root_w, 2048, extra))
    jobs.append(("tp", None, None, default_objs, root_w, 1024, extra))
    jobs.append(("icon", None, None, default_objs, root_w, 256, extra))
    budgets = {"default": None, "fp": 20000, "tp": 14000, "icon": 3000}
    all_objs = [o for o in bpy.data.objects if o.type == "MESH"]
    saved_hide = {o.name: o.hide_render for o in all_objs}
    results = {}
    preview_objs = {}
    for key, slot, variant, objs, pivot_w, atlas, enodes in jobs:
        if only and key not in only:
            continue
        tk = time.time()
        stem = f"m4v3_{key}"
        mat_list = []
        if key in ("default", "fp", "tp", "icon"):
            job_fit = assembled_fit
        elif key == "base":
            job_fit = None
        else:
            job_fit = module_fits.get(key)
        ob = build_object("M4V3_" + key, objs, pivot_w, dg, out, mat_list, fit=job_fit)
        src_tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        if budgets.get(key):
            decimate_to(ob, budgets[key])
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        unwrap(ob)
        if args.render and ev and key == "default":
            pre = ob.copy(); pre.data = ob.data.copy(); pre.name = "M4V3_prebake"
            scene.collection.objects.link(pre)
            for o in bpy.data.objects:
                if o.type not in ("CAMERA", "LIGHT") and o is not pre:
                    o.hide_render = True
            scene.render.engine = "CYCLES"
            scene.cycles.samples = 16
            scene.cycles.use_denoising = True
            scene.render.resolution_x, scene.render.resolution_y = 960, 540
            scene.render.image_settings.file_format = "PNG"
            for cam_name, suffix in (("M4A1_Side_Profile", "prebake_side"), ("M4A1_Studio_Camera", "prebake_studio")):
                cam = bpy.data.objects.get(cam_name)
                if cam:
                    scene.camera = cam
                    scene.render.filepath = str(ev / f"m4v3_{suffix}.png")
                    bpy.ops.render.render(write_still=True)
            bpy.data.objects.remove(pre, do_unlink=True)
            ob.hide_render = False
            for o in bpy.data.objects:
                if o.type == "MESH" and o.name in saved_hide and o is not ob:
                    o.hide_render = saved_hide[o.name]
        png_path = out / (stem + "_atlas.png")
        dds_path, _ = bake_atlas(ob, atlas, png_path, stem, out, samples=args.samples)
        model = lma_from_object(ob, "M4V3_" + key, stem, mat_list, extra_nodes=enodes)
        wb_fit = assembled_fit if (slot or key == "base") else None
        world_bounds = world_bounds_file(objs, wb_fit, dg)
        lma_path = out / (stem + ".lma")
        lma_path.write_bytes(fb_lma.write_lma(model))
        profile = "weapon" if key in ("base", "default", "fp", "tp", "icon") else "asset"
        bounds = model.pop("_bounds", None)
        report = fb_lma.validate_model(model, profile="asset", tex_dirs=[out], max_tris=300000)
        tris_lma = fb_lma.triangle_count(model)
        code, asset = GUNSMITH.get((slot, variant), (None, None)) if slot else (None, None)
        entry = {
            "lma": lma_path.name, "dds": dds_path.name, "atlas_png": png_path.name,
            "atlas_size": atlas, "dds_bytes": dds_path.stat().st_size, "lma_bytes": lma_path.stat().st_size,
            "texture_stem": stem, "tris": tris_lma, "tris_before_budget": src_tris,
            "submeshes": len(mat_list), "materials": mat_list,
            "objects": len(objs), "socket": VARIANT_SOCKET.get(slot) if slot else ("M4A1_ROOT" if key not in ("default", "fp", "tp", "icon") else "M4A1_ROOT"),
            "slot": slot, "variant": variant, "gunsmith_code": code, "gunsmith_asset": asset,
            "validate_ok": bool(report["ok"]), "validate_errors": report["errors"][:5],
            "bounds_file": bounds, "world_bounds_file": world_bounds,
            "seconds": round(time.time() - tk, 1),
        }
        manifest["modules"][key] = entry
        results[key] = (ob, png_path, entry)
        # evidence renders: hide everything, show the preview object with baked atlas
        if args.render and ev:
            pm = preview_material(png_path, "PREVIEW_" + key)
            vis = ob.copy()
            vis.data = ob.data.copy()
            vis.data.materials.clear()
            vis.data.materials.append(pm)
            scene.collection.objects.link(vis)
            for o in bpy.data.objects:
                if o.type not in ("CAMERA", "LIGHT") and o is not vis:
                    o.hide_render = True
            views = [("M4A1_Side_Profile", "side")]
            if key in ("base", "default", "fp", "tp", "icon"):
                views.append(("M4A1_Studio_Camera", "studio"))
            for cam_name, suffix in views:
                cam = bpy.data.objects.get(cam_name)
                if cam is None:
                    continue
                scene.camera = cam
                scene.render.resolution_x, scene.render.resolution_y = 960, 540
                scene.render.resolution_percentage = 100
                scene.render.image_settings.file_format = "PNG"
                scene.render.filepath = str(ev / f"{stem}_{suffix}.png")
                scene.cycles.samples = 16
                scene.cycles.use_denoising = True
                bpy.ops.render.render(write_still=True)
            # close-up for optics / reticles
            if slot == "optic":
                tb = root_w + socket_m.get("Socket_Optic", Vector((0.0, 0.0, 0.0)))
                cam = build_camera("EV_opt_" + key, tb + Vector((-0.05, 0.18, 0.055)), tb, ortho=0.16)
                scene.camera = cam
                scene.render.filepath = str(ev / f"{stem}_closeup.png")
                scene.cycles.use_denoising = True
                bpy.ops.render.render(write_still=True)
                bpy.data.objects.remove(cam, do_unlink=True)
            if slot == "reticle":
                tb = root_w + socket_m.get("Socket_Reticle", Vector((0.0, 0.0, 0.0)))
                cam = build_camera("EV_ret_" + key, tb + Vector((-0.22, 0.0, 0.0)), tb, ortho=0.075)
                scene.camera = cam
                scene.render.filepath = str(ev / f"{stem}_reticle.png")
                scene.cycles.use_denoising = True
                bpy.ops.render.render(write_still=True)
                bpy.data.objects.remove(cam, do_unlink=True)
            bpy.data.objects.remove(vis, do_unlink=True)
            ob.hide_render = False
            for o in bpy.data.objects:
                if o.type == "MESH" and o.name in saved_hide and o is not ob:
                    o.hide_render = saved_hide[o.name]
        print("MODULE", key, json.dumps({k: entry[k] for k in ("tris", "submeshes", "atlas_size", "dds_bytes", "lma_bytes", "validate_ok", "seconds")}))
        sys.stdout.flush()
    # ---- before-bake evidence is rendered as m4v3_prebake_*.png from the default mesh
    end_hash = sha256(src)
    manifest["source_sha256_after"] = end_hash
    manifest["source_unchanged"] = (end_hash == src_hash)
    manifest["seconds"] = round(time.time() - t0, 1)
    # summary variants->gunsmith map for docs
    manifest["gunsmith_map"] = [{"module": k, "slot": modules[k]["slot"], "variant": modules[k]["variant"],
                                 "gunsmith_code": GUNSMITH.get((modules[k]["slot"], modules[k]["variant"]), (None, None))[0],
                                 "gunsmith_asset": GUNSMITH.get((modules[k]["slot"], modules[k]["variant"]), (None, None))[1],
                                 "socket": VARIANT_SOCKET.get(modules[k]["slot"])} for k in sorted(modules)]
    manifest["socket_overrides"] = {k: [round(c, 4) for c in v] for k, v in SOCKET_OVERRIDE.items()}
    manifest["sockets_source"] = {k: [round(c, 4) for c in v] for k, v in sockets_blend.items()}
    manifest["assembly_checks"] = fit_report
    (out / "m4a1_v3_manifest.json").write_text(json.dumps(manifest, indent=1))
    print("DONE source_unchanged", manifest["source_unchanged"], "seconds", manifest["seconds"])
    if not manifest["source_unchanged"]:
        raise SystemExit("SOURCE FILE CHANGED")


if __name__ == "__main__":
    main()
