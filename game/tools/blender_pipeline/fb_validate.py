"""Validate a Frontborne LMA file, or a Blender asset before export.

Two modes, one file:

Plain Python (no Blender needed) — LMA file checks:
  python3 fb_validate.py --lma build/sf_a_g_mygun.lma --texture-dir build/ --profile weapon
  python3 fb_validate.py --lma build/clip.lma --profile clip --json report.json

Inside Blender — checks the open .blend scene (normals, UVs, triangle budget, part names,
pivots, texture references) and then optionally the exported LMA:
  blender -b gun.blend --python fb_validate.py -- --profile weapon --max-tris 20000 --json scene_report.json

Exit status is 0 only when there are no errors.  Warnings do not fail the check.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fb_common as fc  # noqa: E402
import fb_lma as fl  # noqa: E402

try:
    import bpy
except ImportError:  # plain Python: LMA checks only
    bpy = None

PIVOTS = ("SF_B_root", "flame", "cartridge")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if (bpy is not None and "--" in sys.argv) else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Validate a Frontborne LMA file or Blender scene")
    ap.add_argument("--lma", default="", help="LMA file to validate (plain Python mode)")
    ap.add_argument("--clip", action="store_true", help="treat the LMA as a motion clip")
    ap.add_argument("--texture-dir", action="append", default=[], help="folder searched for layer textures")
    ap.add_argument("--profile", choices=["weapon", "asset", "clip"], default="weapon")
    ap.add_argument("--max-tris", type=int, default=20000)
    ap.add_argument("--min-tris", type=int, default=0)
    ap.add_argument("--max-parts", type=int, default=32)
    ap.add_argument("--cm-per-unit", type=float, default=None)
    ap.add_argument("--json", default="", help="write the report JSON here")
    ap.add_argument("--quiet", action="store_true")
    return ap.parse_args(argv)


def _print_report(title, rep, quiet=False):
    if not quiet:
        print(f"== {title}: {'OK' if rep['ok'] else 'FAILED'}")
        print("   stats:", json.dumps(rep.get("stats", {})))
        for e in rep.get("errors", []):
            print("   ERROR:", e)
        for w in rep.get("warnings", []):
            print("   warn: ", w)


# ── LMA file check ──────────────────────────────────────────────────────────────
def validate_lma_file(path, profile="weapon", tex_dirs=(), max_tris=20000, min_tris=0,
                      max_parts=32, clip=False):
    errors, warnings, info = [], [], {}
    p = Path(path)
    if not p.is_file():
        return {"ok": False, "errors": [f"no such file: {p}"], "warnings": [], "stats": {}, "info": {}}
    try:
        model = fl.read_lma_file(p)
    except Exception as exc:
        return {"ok": False, "errors": [f"parse failed: {exc}"], "warnings": [], "stats": {}, "info": {}}
    prof = "clip" if clip or (not model.get("nodes") and not model.get("meshes")) else profile
    dirs = [p.parent] + [Path(d) for d in tex_dirs]
    report = fl.validate_model(model, profile=prof, tex_dirs=dirs, max_tris=max_tris,
                               min_tris=min_tris, max_parts=max_parts)
    # The loader only accepts finite floats; our reader already rejects them, keep the check explicit.
    report["info"]["file"] = str(p)
    report["info"]["bytes"] = p.stat().st_size
    report["info"]["header_version"] = list(model.get("header_version", ()))
    return report


# ── Blender scene check ─────────────────────────────────────────────────────────
def validate_blend_scene(cm_per_unit=None, profile="weapon", max_tris=20000, min_tris=0, max_parts=32,
                         texture_dirs=()):
    errors, warnings, info = [], [], {}
    scene = bpy.context.scene
    if cm_per_unit is None:
        cm_per_unit = float(scene.get("fb_cm_per_unit", fc.WEAPON_CM_PER_UNIT) or fc.WEAPON_CM_PER_UNIT)
    metres_per_unit = fc.cm_to_metres(cm_per_unit)
    info["cm_per_unit"] = cm_per_unit
    meshes = [o for o in scene.objects if o.type == "MESH" and str(o.get("fb_export", "1")) != "0"
              and not o.hide_render and not o.hide_get()]
    if not meshes:
        return {"ok": False, "errors": ["scene has no visible mesh objects"], "warnings": [], "stats": {}, "info": info}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    # bind-pose geometry: switch armature modifiers off for the checks
    disabled = []
    for o in meshes:
        for mod in o.modifiers:
            if mod.type == "ARMATURE" and mod.show_viewport:
                mod.show_viewport = False
                disabled.append(mod)
    depsgraph.update()
    total_tris = total_verts = 0
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    part_names = []
    bad_normals = bad_uv = bad_winding = zero_area = nonmanifold_uv = 0
    uv_outside = 0
    parts = []
    mat_refs = {}
    try:
        for o in sorted(meshes, key=lambda x: x.name):
            part_names.append(o.name)
            o_eval = o.evaluated_get(depsgraph)
            me = o_eval.to_mesh()
            try:
                me.calc_loop_triangles()
                M = o_eval.matrix_world.copy()
                if M.determinant() < 0:
                    errors.append(f"{o.name}: negative object scale mirrors the mesh and inverts its normals")
                Mn = M.to_3x3().inverted_safe().transposed()
                uv_layer = me.uv_layers.active.data if me.uv_layers.active else None
                if uv_layer is None:
                    bad_uv += 1
                    errors.append(f"{o.name}: no UV layer")
                try:
                    cn = me.corner_normals
                except Exception:
                    cn = None
                mn = [float("inf")] * 3
                mx = [float("-inf")] * 3
                tris = 0
                for v in me.vertices:
                    wp = M @ v.co
                    for c in range(3):
                        lo[c] = min(lo[c], wp[c])
                        hi[c] = max(hi[c], wp[c])
                        mn[c] = min(mn[c], wp[c])
                        mx[c] = max(mx[c], wp[c])
                for tri in me.loop_triangles:
                    tris += 1
                    vi = [me.loops[li].vertex_index for li in tri.loops]
                    wp = [M @ me.vertices[i].co for i in vi]
                    e1 = wp[1] - wp[0]
                    e2 = wp[2] - wp[0]
                    gn = e1.cross(e2)
                    if gn.length < 1e-12:
                        zero_area += 1
                        continue
                    gn.normalize()
                    for li in tri.loops:
                        if cn is not None:
                            nw = Mn @ cn[li].vector
                        else:
                            nw = Mn @ me.loops[li].normal
                        if nw.length < 1e-6 or not all(math.isfinite(c) for c in nw):
                            bad_normals += 1
                        elif nw.normalized().dot(gn) < -0.05:
                            bad_winding += 1
                        if uv_layer is not None:
                            u = uv_layer[li].uv
                            if not (math.isfinite(u.x) and math.isfinite(u.y)):
                                bad_uv += 1
                            elif u.x < -1e-4 or u.x > 1.0001 or u.y < -1e-4 or u.y > 1.0001:
                                uv_outside += 1
                total_tris += tris
                total_verts += len(me.vertices)
                # material / texture references
                mats = []
                if o.material_slots:
                    for slot in o.material_slots:
                        mat = slot.material
                        mats.append(mat)
                elif me.materials:
                    mats = list(me.materials)
                if not mats:
                    errors.append(f"{o.name}: no material")
                for mat in mats:
                    if mat is None:
                        errors.append(f"{o.name}: empty material slot")
                        continue
                    layer = str(mat.get("fb_layer", "") or "")
                    img_path = None
                    if mat.node_tree is not None:
                        for node in mat.node_tree.nodes:
                            if node.type == "TEX_IMAGE" and node.image is not None:
                                try:
                                    cand = Path(bpy.path.abspath(node.image.filepath))
                                    if cand.is_file():
                                        img_path = cand
                                except Exception:
                                    pass
                                if img_path:
                                    break
                    tex_dirs = [Path(d) for d in texture_dirs]
                    found = fc.resolve_texture(layer, tex_dirs) if layer else None
                    if img_path is None and found is None:
                        errors.append(f"{o.name}: material '{mat.name}' has no texture file"
                                      + (f" for layer '{layer}'" if layer else " and no fb_layer stem"))
                    key = (mat.name, layer, str(img_path or found or ""))
                    entry = mat_refs.setdefault(key, {"uses": 0, "image": None})
                    entry["uses"] += 1
                    if img_path is not None:
                        try:
                            from fb_lma import _image_facts
                            entry["image"] = _image_facts(img_path, errors, warnings, layer or mat.name)
                        except Exception:
                            pass
                parts.append({"object": o.name, "node": str(o.get("fb_node") or o.name), "triangles": tris,
                              "size_cm": [round((mx[c] - mn[c]) / metres_per_unit * cm_per_unit, 2) for c in range(3)]})
            finally:
                o_eval.to_mesh_clear()
    finally:
        for mod in disabled:
            mod.show_viewport = True
        depsgraph.update()

    if total_tris > max_tris:
        errors.append(f"triangle budget exceeded: {total_tris} > {max_tris}")
    elif min_tris and total_tris < min_tris:
        errors.append(f"triangle budget underrun: {total_tris} < {min_tris}")
    if len(meshes) > max_parts:
        warnings.append(f"{len(meshes)} parts; budget is {max_parts}")
    if bad_normals:
        errors.append(f"{bad_normals} corner normals are zero or non-finite")
    if bad_winding:
        errors.append(f"{bad_winding} face corners wind against the face normal (inverted faces or flipped normals)")
    if bad_uv:
        errors.append(f"{bad_uv} UV values are missing or non-finite")
    if zero_area:
        warnings.append(f"{zero_area} zero-area triangles")
    if uv_outside:
        warnings.append(f"{uv_outside} corners have UVs outside 0..1")
    if len(part_names) != len(set(n.lower() for n in part_names)):
        errors.append("duplicate mesh object names")

    # part names
    for nm in part_names:
        for p in fc.valid_node_name(nm):
            errors.append(f"part '{nm}': {p}")

    # pivots / sockets
    pivot_positions = {}
    for name in PIVOTS:
        obj = scene.objects.get(name)
        if obj is None:
            # an armature bone may hold the same name
            for a in scene.objects:
                if a.type == "ARMATURE" and a.data.bones.get(name) is not None:
                    obj = a
                    break
        if obj is None:
            if profile == "weapon":
                errors.append(f"required pivot '{name}' is missing (empty or armature bone)")
            continue
        if obj.type == "ARMATURE":
            p = obj.matrix_world @ obj.data.bones[name].head_local
        else:
            p = obj.matrix_world.translation.copy()
        pivot_positions[name] = [round(float(c), 6) for c in p]
    if profile == "weapon":
        root = pivot_positions.get("SF_B_root")
        if root is not None:
            if abs(root[0]) + abs(root[1]) + abs(root[2]) > 1e-4:
                errors.append(f"SF_B_root must sit at the origin; it is at {root} m")
        flame = pivot_positions.get("flame")
        cart = pivot_positions.get("cartridge")
        if flame is not None:
            # front is +X; geometry bounds in Blender metres
            if hi[0] > 0 and flame[0] < hi[0] - max(metres_per_unit, 0.02 * (hi[0] - lo[0])):
                errors.append(f"flame pivot x={flame[0]:.4f} m is behind the muzzle (front-most geometry x={hi[0]:.4f} m)")
            if flame[0] < (lo[0] + hi[0]) * 0.5:
                errors.append(f"flame pivot x={flame[0]:.4f} m is in the rear half of the mesh")
        if cart is not None and flame is not None:
            if cart[0] >= flame[0]:
                errors.append("cartridge pivot is not behind flame")
            if cart[1] > 1e-6:
                warnings.append(f"cartridge y={cart[1]:.4f} m is on +Y; the weapon's right side is -Y in Blender")
    info["pivots_blender_m"] = pivot_positions
    info["bounds_cm"] = {
        "lo": [round(x / metres_per_unit * cm_per_unit, 2) for x in lo],
        "hi": [round(x / metres_per_unit * cm_per_unit, 2) for x in hi],
        "size": [round((hi[c] - lo[c]) / metres_per_unit * cm_per_unit, 2) for c in range(3)],
    }
    info["parts"] = parts
    info["materials"] = [{"material": k[0], "layer": k[1], "texture": k[2], "uses": v["uses"],
                          "image": v["image"]} for k, v in mat_refs.items()]
    stats = {"parts": len(meshes), "triangles": total_tris, "vertices": total_verts,
             "materials": len(mat_refs), "armatures": len([o for o in scene.objects if o.type == "ARMATURE"])}
    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats, "info": info}


def main():
    args = parse_args()
    reports = {}
    if bpy is not None and not args.lma:
        rep = validate_blend_scene(args.cm_per_unit, args.profile, args.max_tris, args.min_tris,
                                   args.max_parts, args.texture_dir)
        reports["scene"] = rep
        _print_report(f"scene ({Path(bpy.data.filepath).name or 'unsaved'})", rep, args.quiet)
        ok = rep["ok"]
        if args.json:
            fc.write_json(args.json, reports)
        sys.exit(0 if ok else 1)
    rep = validate_lma_file(args.lma, args.profile, args.texture_dir, args.max_tris, args.min_tris,
                            args.max_parts, clip=args.clip)
    _print_report(Path(args.lma).name, rep, args.quiet)
    reports["lma"] = rep
    if args.json:
        fc.write_json(args.json, reports)
    sys.exit(0 if rep["ok"] else 1)


if __name__ == "__main__":
    main()
