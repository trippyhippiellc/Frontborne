"""Export a Blender asset to the Frontborne LMA weapon format.

Run inside Blender 4.x (headless):
  blender -b gun.blend --python fb_export.py -- --out build/ --id mygun
  blender -b gun.blend --python fb_export.py -- --out build/ --id mygun --texture-stem sf_a_g_mygun

Output in --out:
  <name>.lma          the game model (LMA: nodes, materials + layers, meshes, skin)
  <stem>.(png|ext)    the texture(s), copied/renamed to the layer stem (unless --no-pack-texture)
  manifest.json       asset facts for validation and integration (parts, sockets, materials)

Rules implemented (see README.md for the source references):
  * metres -> native units: 1 unit = cm_per_unit / 100 m (0.233 cm = 2.33 mm for weapons).
  * Blender (+X muzzle, +Z up, +Y shooter's left / -Y right) -> file (+X muzzle, +Y up,
    +Z shooter's left / -Z right).  The file frame has the opposite handedness, so the
    mapping is a mirror and every triangle's index order is reversed to keep faces outward.
  * objects named SF_B_root / flame / cartridge / Camera01 / SF_* (and armature bones) become
    LMA nodes at their world positions; every other mesh object becomes a named part node
    (child of SF_B_root) so the engine mesh name is "gun:<part>"; a mesh whose object name
    equals a node name binds to that node.
  * if an armature drives a mesh, the armature's bones are the nodes and vertex groups become
    the LMA SKIN chunk (4 heaviest weights, normalised).  Rigid meshes get no skin.
  * one LMA mesh per Blender mesh object; submeshes per material; vertices are split by
    position/normal/UV exactly like the engine's format expects.
  * materials: one LMA material per Blender material, first image texture = the layer stem
    (the only layer the engine draws).  --texture-stem forces one shared atlas stem.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

try:
    import bpy
except ImportError:  # pragma: no cover
    bpy = None

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fb_common as fc  # noqa: E402
import fb_lma as fl  # noqa: E402

SOCKET_NAMES = ("SF_B_root", "flame", "cartridge", "Camera01")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Export a Blender scene to a Frontborne LMA model")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--id", default="", help="short asset id (default: scene fb_asset_name or blend name)")
    ap.add_argument("--name", default="", help="LMA file stem (default: sf_a_g_<id>)")
    ap.add_argument("--cm-per-unit", type=float, default=None, help="game cm per native unit (default: 0.233 or scene value)")
    ap.add_argument("--profile", choices=["weapon", "asset"], default="weapon", help="validation profile")
    ap.add_argument("--max-tris", type=int, default=20000)
    ap.add_argument("--min-tris", type=int, default=0)
    ap.add_argument("--max-parts", type=int, default=32)
    ap.add_argument("--texture-stem", default="", help="force one texture layer stem for every material")
    ap.add_argument("--material-name", default="", help="force the LMA material name (shipped guns use EMFX Default)")
    ap.add_argument("--pack-texture", dest="pack_texture", action="store_true", default=True)
    ap.add_argument("--no-pack-texture", dest="pack_texture", action="store_false")
    ap.add_argument("--no-validate", action="store_true")
    ap.add_argument("--include-hidden", action="store_true", help="also export objects hidden from render")
    ap.add_argument("--manifest", default="", help="manifest path (default: <out>/manifest.json)")
    return ap.parse_args(argv)


# ── Scene reading helpers ───────────────────────────────────────────────────────
def _material_image(mat):
    """First image texture node of a material (node tree), with its bytes source info."""
    if mat is None or not getattr(mat, "node_tree", None):
        return None, None
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            img = node.image
            path = None
            try:
                if img.filepath:
                    p = Path(bpy.path.abspath(img.filepath))
                    if p.is_file():
                        path = p
            except Exception:
                path = None
            return img, path
    return None, None


def _texture_stem_for(mat, override):
    if override:
        return override
    if mat is not None:
        layer = mat.get("fb_layer")
        if layer:
            return str(layer)
        img, path = _material_image(mat)
        if path is not None:
            return path.stem
        if img is not None and img.name:
            return Path(img.name).stem
        if mat.name:
            return "".join(c if (c.isalnum() or c in "_-.") else "_" for c in mat.name)
    return ""


def _load_image_bytes(img, path):
    """Bytes of the image file and its suffix, or None."""
    if path is not None and Path(path).is_file():
        return Path(path).read_bytes(), Path(path).suffix.lower()
    try:
        if img is not None and img.packed_file is not None:
            data = bytes(img.packed_file.data)
            suffix = Path(img.filepath_raw or img.name or "tex.png").suffix.lower() or ".png"
            return data, suffix
    except Exception:
        pass
    return None, None


def _save_image_as_png_bytes(img):
    """Re-encode an image to PNG bytes with Blender's image API (for packed/generated textures)."""
    import tempfile
    if img is None:
        return None
    try:
        tmp = Path(tempfile.mkdtemp()) / "fb_tex.png"
        old_fmt = img.file_format
        img.file_format = "PNG"
        img.save_render(str(tmp))
        img.file_format = old_fmt
        data = tmp.read_bytes()
        tmp.unlink(missing_ok=True)
        return data
    except Exception:
        try:
            img.filepath_raw = str(Path(tempfile.mkdtemp()) / "fb_tex.png")
            img.file_format = "PNG"
            img.save()
            return Path(img.filepath_raw).read_bytes()
        except Exception:
            return None


def _world_bbox(meshes):
    from mathutils import Vector
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for o in meshes:
        M = o.matrix_world
        for v in o.data.vertices:
            p = M @ v.co
            for c in range(3):
                lo[c] = min(lo[c], p[c])
                hi[c] = max(hi[c], p[c])
    return lo, hi


def _node_name_for_object(obj, node_names_lower):
    want = obj.get("fb_node")
    if want:
        return str(want)
    return obj.name


# ── Export core ─────────────────────────────────────────────────────────────────
def export_scene(args):
    scene = bpy.context.scene
    cm_per_unit = args.cm_per_unit
    if cm_per_unit is None:
        cm_per_unit = float(scene.get("fb_cm_per_unit", fc.WEAPON_CM_PER_UNIT) or fc.WEAPON_CM_PER_UNIT)
    metres_per_unit = fc.cm_to_metres(cm_per_unit)
    asset_id = args.id or str(scene.get("fb_asset_name") or Path(bpy.data.filepath).stem or "asset")
    name = args.name or f"sf_a_g_{asset_id}"
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    mesh_objs = [o for o in scene.objects if o.type == "MESH"]
    if not args.include_hidden:
        mesh_objs = [o for o in mesh_objs if not o.hide_render and not o.hide_get()]
    mesh_objs = [o for o in mesh_objs if str(o.get("fb_export", "1")) != "0"]
    if not mesh_objs:
        raise SystemExit("fb_export: no mesh objects to export")
    arm_objs = [o for o in scene.objects if o.type == "ARMATURE"]
    used_arm = None
    for o in mesh_objs:
        for mod in o.modifiers:
            if mod.type == "ARMATURE" and mod.object is not None:
                used_arm = mod.object
                break
        if used_arm is not None:
            break
    if used_arm is None and arm_objs:
        used_arm = arm_objs[0]

    # ── Nodes ──────────────────────────────────────────────────────────────────
    nodes = []          # dicts in file frame, local positions
    node_index = {}     # lower name -> index
    world_positions = {}  # lower name -> (bx, by, bz) world metres

    def add_node(nm, parent_lower, world_b, local_b=None):
        low = nm.lower()
        if low in node_index:
            return node_index[low]
        if local_b is None:
            if parent_lower and parent_lower in world_positions:
                pw = world_positions[parent_lower]
                local_b = (world_b[0] - pw[0], world_b[1] - pw[1], world_b[2] - pw[2])
            else:
                local_b = world_b
        parent_name = ""
        if parent_lower and parent_lower in node_index:
            parent_name = nodes[node_index[parent_lower]]["name"]
        nodes.append({"name": nm, "parent": parent_name,
                      "pos": fc.to_file_point(local_b, metres_per_unit),
                      "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)})
        idx = len(nodes) - 1
        node_index[low] = idx
        world_positions[low] = tuple(world_b)
        return idx

    # Armature bones (parents first).
    bone_names = []
    if used_arm is not None:
        arm_world = used_arm.matrix_world

        def visit(bone):
            bone_names.append(bone)
            for ch in bone.children:
                visit(ch)

        for b in used_arm.data.bones:
            if b.parent is None:
                visit(b)

    # Rig/socket empties.
    empty_nodes = []
    for o in scene.objects:
        if o.type != "EMPTY":
            continue
        nm = o.name
        is_socket = nm in SOCKET_NAMES or nm.startswith("SF_") or bool(o.get("fb_node"))
        if is_socket:
            empty_nodes.append(o)

    # Mesh part nodes (objects not driven by the armature).
    skinned_objs = set()
    if used_arm is not None:
        arm_bone_lower = {b.name.lower() for b in used_arm.data.bones}
        for o in mesh_objs:
            if any(m.type == "ARMATURE" and m.object == used_arm for m in o.modifiers):
                skinned_objs.add(o)

    def ensure_root():
        if "sf_b_root" in node_index:
            return
        # Make any existing parentless node a child of a new root at the origin.
        add_node("SF_B_root", "", (0.0, 0.0, 0.0))
        for n in nodes:
            if not n["parent"] and n["name"] != "SF_B_root":
                n["parent"] = "SF_B_root"

    # Sockets first so SF_B_root exists before children.
    socket_lowers = []
    for o in empty_nodes:
        nm = SOCKET_NAMES[0] if o.name.lower() == "sf_b_root" else o.name
        par = None
        if o.parent is not None and o.parent.type == "EMPTY" and o.parent.name in [e.name for e in empty_nodes]:
            par = o.parent.name
        elif o.parent is not None and o.parent.type == "ARMATURE":
            par = "SF_B_root"
        socket_lowers.append((o, nm, par))
    # Ensure SF_B_root / root armature bone first.
    if used_arm is not None:
        for b in bone_names:
            if b.parent is None and b.name.lower() == "sf_b_root":
                w = arm_world @ b.head_local
                add_node(b.name, "", (w.x, w.y, w.z), (w.x, w.y, w.z))
    for o, nm, par in socket_lowers:
        if nm.lower() == "sf_b_root":
            w = o.matrix_world.translation
            add_node("SF_B_root", "", (w.x, w.y, w.z), (w.x, w.y, w.z))
    ensure_root()
    for o, nm, par in socket_lowers:
        if nm.lower() == "sf_b_root":
            continue
        w = o.matrix_world.translation
        parent_low = "sf_b_root"
        if par:
            pn = par.lower()
            if pn in node_index:
                parent_low = pn
        add_node(nm, parent_low, (w.x, w.y, w.z))
    # Armature bones.
    if used_arm is not None:
        arm_world = used_arm.matrix_world
        for b in bone_names:
            if b.name.lower() in node_index:
                continue
            w = arm_world @ b.head_local
            pl = b.parent.name.lower() if b.parent is not None else "sf_b_root"
            if pl not in node_index:
                pl = "sf_b_root"
            add_node(b.name, pl, (w.x, w.y, w.z))
    # Part nodes for rigid meshes.
    part_node_of_obj = {}
    for o in mesh_objs:
        if o in skinned_objs:
            continue
        nm = _node_name_for_object(o, node_index)
        if nm.lower() in node_index:
            part_node_of_obj[o] = node_index[nm.lower()]
            continue
        w = o.matrix_world.translation
        idx = add_node(nm, "sf_b_root", (w.x, w.y, w.z), (0.0, 0.0, 0.0))
        part_node_of_obj[o] = idx

    # ── Materials and textures ─────────────────────────────────────────────────
    materials = []
    mat_index_by_key = {}
    tex_sources = {}     # stem -> (img, path)
    mat_plan = {}        # material pointer/name -> (index, stem)

    def material_entry(mat):
        key = mat.name if mat is not None else "__none__"
        if key in mat_plan:
            return mat_plan[key]
        stem = _texture_stem_for(mat, args.texture_stem)
        if args.material_name:
            mname = args.material_name
        elif not materials:
            # Shipped guns carry one material named "EMFX Default" with the texture in its layer.
            mname = "EMFX Default"
        else:
            mname = mat.name if mat is not None and mat.name else f"material_{len(materials)}"
        mk = (mname, stem)
        if mk in mat_index_by_key:
            idx = mat_index_by_key[mk]
        else:
            materials.append({"name": mname, "layers": [stem] if stem else []})
            idx = len(materials) - 1
            mat_index_by_key[mk] = idx
        mat_plan[key] = (idx, stem)
        img, path = _material_image(mat)
        if stem and stem not in tex_sources and (img is not None or path is not None):
            tex_sources[stem] = (img, path)
        return mat_plan[key]

    # ── Evaluated geometry (bind pose: armature modifiers off) ─────────────────
    disabled = []
    for o in mesh_objs:
        for mod in o.modifiers:
            if mod.type == "ARMATURE" and mod.show_viewport:
                mod.show_viewport = False
                disabled.append(mod)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    meshes = []
    parts_manifest = []
    warnings = []
    try:
        for o in sorted(mesh_objs, key=lambda x: x.name):
            o_eval = o.evaluated_get(depsgraph)
            me = o_eval.to_mesh()
            try:
                me.calc_loop_triangles()
                M = o_eval.matrix_world.copy()
                Mn = M.to_3x3().inverted_safe().transposed()
                uv_layer = me.uv_layers.active.data if me.uv_layers.active else None
                corner_normals = None
                try:
                    corner_normals = me.corner_normals
                except Exception:
                    corner_normals = None
                # material per polygon slot
                slot_mats = [s.material for s in o.material_slots] if o.material_slots else list(me.materials)
                # node for this mesh
                if o in skinned_objs:
                    node_i = node_index.get(str(o.get("fb_node") or "").lower(), -1)
                    if node_i < 0:
                        # skinned mesh node: use the mesh object's own name as a node if present, else root
                        node_i = node_index.get((o.get("fb_node") or o.name).lower(), node_index.get("sf_b_root", 0))
                else:
                    node_i = part_node_of_obj.get(o, node_index.get("sf_b_root", 0))
                # submeshes by material index
                sub_by_mat = {}
                vertex_cache = {}   # (material index, vertex index) -> [(local vertex, normal, u, v)]
                has_skin = o in skinned_objs and used_arm is not None
                skin = None
                orig_count = 0
                if has_skin:
                    arm_bone_lower = {n["name"].lower(): i for i, n in enumerate(nodes)}
                    vg_names = {g.index: g.name for g in o.vertex_groups}
                    if len(me.vertices) != len(o.data.vertices):
                        raise SystemExit(f"fb_export: {o.name}: modifiers change the vertex count ({len(me.vertices)} vs "
                                         f"{len(o.data.vertices)}); keep topology-changing modifiers off skinned meshes")
                    orig_count = len(me.vertices)
                    skin = []
                    for v in o.data.vertices:
                        infl = []
                        for ge in v.groups:
                            nm = vg_names.get(ge.group, "")
                            bi = arm_bone_lower.get(nm.lower())
                            if bi is not None and ge.weight > 1e-6:
                                infl.append((bi, float(ge.weight)))
                        infl.sort(key=lambda x: -x[1])
                        infl = infl[:4]
                        total = sum(w for _, w in infl)
                        if total <= 0:
                            infl = [(node_i, 1.0)]
                        else:
                            infl = [(b, w / total) for b, w in infl]
                        skin.append(infl)
                tri_count = 0
                for tri in me.loop_triangles:
                    poly = me.polygons[tri.polygon_index]
                    slot = poly.material_index
                    mat = slot_mats[slot] if slot < len(slot_mats) else (me.materials[slot] if slot < len(me.materials) else None)
                    mat_i, stem = material_entry(mat)
                    sub = sub_by_mat.get(mat_i)
                    if sub is None:
                        sub = {"material": mat_i, "vertices": [], "indices": []}
                        sub_by_mat[mat_i] = sub
                    idx_three = []
                    for li in tri.loops:
                        loop = me.loops[li]
                        vi = loop.vertex_index
                        co = M @ me.vertices[vi].co
                        pos = fc.to_file_point((co.x, co.y, co.z), metres_per_unit)
                        if corner_normals is not None:
                            nb = corner_normals[li].vector
                        else:
                            nb = loop.normal
                        nw = Mn @ nb
                        if nw.length < 1e-9:
                            nw = nb.copy()
                        nw.normalize()
                        nf = fc.to_file_dir((nw.x, nw.y, nw.z))
                        if uv_layer is not None:
                            uv = uv_layer[li].uv
                            u, v = float(uv.x), 1.0 - float(uv.y)
                        else:
                            u, v = 0.0, 0.0
                        # Split a Blender vertex only when normal or UV really differs.  A tolerance
                        # comparison (not a rounded key) keeps one authored vertex together even when
                        # Blender's quantised custom normals drift by a fraction of a degree on a
                        # re-imported file.
                        bucket = vertex_cache.setdefault((mat_i, vi), [])
                        local = None
                        for (li_idx, on, ou, ov) in bucket:
                            if (nf[0] * on[0] + nf[1] * on[1] + nf[2] * on[2]) >= 0.999 \
                                    and abs(u - ou) <= 2e-3 and abs(v - ov) <= 2e-3:
                                local = li_idx
                                break
                        if local is None:
                            local = len(sub["vertices"])
                            bucket.append((local, nf, u, v))
                            sub["vertices"].append({"original": vi if has_skin else 0,
                                                    "pos": pos, "normal": nf, "uv": (u, v)})
                        idx_three.append(local)
                    # The file frame is a mirror of Blender's, so rewind the face to keep it outward.
                    sub["indices"] += (idx_three[2], idx_three[1], idx_three[0])
                    tri_count += 1
                if not sub_by_mat:
                    warnings.append(f"{o.name}: no triangles")
                    continue
                subs = [sub_by_mat[k] for k in sorted(sub_by_mat)]
                if not has_skin:
                    orig = 0
                    for sub in subs:
                        for v in sub["vertices"]:
                            v["original"] = orig
                            orig += 1
                    orig_count = max(1, orig)
                else:
                    # original ids are Blender vertex indices (0..orig_count-1)
                    bad = [v["original"] for sub in subs for v in sub["vertices"] if v["original"] >= orig_count]
                    if bad:
                        raise SystemExit(f"fb_export: {o.name}: skinned vertex index {max(bad)} outside {orig_count}")
                mesh_def = {"node": node_i, "original_vertices": orig_count, "uv_sets": 1,
                            "submeshes": subs, "skin": skin if has_skin else None}
                meshes.append(mesh_def)
                parts_manifest.append({
                    "object": o.name, "node": nodes[node_i]["name"],
                    "triangles": tri_count,
                    "vertices": sum(len(s["vertices"]) for s in subs),
                    "materials": [s["material"] for s in subs],
                    "skinned": bool(has_skin),
                })
            finally:
                o_eval.to_mesh_clear()
    finally:
        for mod in disabled:
            mod.show_viewport = True
        depsgraph.update()

    model = {"kind": "LMA", "nodes": nodes, "materials": materials, "meshes": meshes, "motion": []}

    # ── Texture files into --out ────────────────────────────────────────────────
    tex_written = []
    if args.pack_texture:
        stubs = set()
        for stem, (img, path) in tex_sources.items():
            for p in out_dir.iterdir():
                if p.is_file() and p.stem.lower() == stem.lower():
                    stubs.add(p)
            data, suffix = _load_image_bytes(img, path)
            if data is None and img is not None:
                data = _save_image_as_png_bytes(img)
                suffix = ".png"
            if data is None:
                warnings.append(f"texture '{stem}': image has no readable file or pixels to pack")
                continue
            if suffix not in fc.TEXTURE_EXTS or suffix == ".dds":
                png = _save_image_as_png_bytes(img)
                if png is not None:
                    data, suffix = png, ".png"
                elif suffix not in fc.TEXTURE_EXTS:
                    suffix = ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else suffix
            target = out_dir / (stem + suffix)
            target.write_bytes(data)
            tex_written.append({"stem": stem, "file": target.name, "bytes": len(data), "source": str(path) if path else "(packed image)"})

    # ── Validate ────────────────────────────────────────────────────────────────
    tex_dirs = [out_dir] + [Path(p).parent for _, (_, p) in tex_sources.items() if p is not None]
    report = fl.validate_model(model, profile=args.profile, tex_dirs=tex_dirs, max_tris=args.max_tris,
                               min_tris=args.min_tris, max_parts=args.max_parts,
                               expect_material=not args.texture_stem == "__none__")
    for w in warnings:
        report["warnings"].append(w)
    if not args.no_validate and not report["ok"]:
        print("[fb_export] validation FAILED:")
        for e in report["errors"]:
            print("  ERROR:", e)
        for w in report["warnings"]:
            print("  warn: ", w)
        raise SystemExit(1)

    # ── Write LMA + manifest ────────────────────────────────────────────────────
    lma_bytes = fl.write_lma(model)
    lma_path = out_dir / f"{name}.lma"
    lma_path.write_bytes(lma_bytes)
    # Read back with our own parser: proves the bytes agree with the model we validated.
    back = fl.read_lma(lma_bytes)
    if fl.triangle_count(back) != fl.triangle_count(model):
        raise SystemExit("fb_export: LMA read-back triangle count mismatch")
    manifest = {
        "format": "frontborne-blender-pipeline/1",
        "names": {"id": asset_id, "lma": lma_path.name, "asset": name},
        "source": {"blend": bpy.data.filepath, "exporter": f"Blender {bpy.app.version_string} / fb_export.py {fc.VERSION}"},
        "scale": {"cm_per_unit": cm_per_unit, "mm_per_unit": cm_per_unit * 10.0,
                  "blender_frame": "+X muzzle, +Z up, +Y weapon left (-Y right) (metres)",
                  "file_frame": "+X muzzle, +Y up, +Z weapon left (-Z right) (native units)"},
        "mapping": "file = (b.x/s, b.z/s, b.y/s), s = cm_per_unit/100 (a mirror; triangle winding reversed)",
        "material_layer": (materials[0]["layers"][0] if materials and materials[0].get("layers") else ""),
        "materials": materials,
        "textures": tex_written,
        "nodes": [{"name": n["name"], "parent": n["parent"],
                   "file_pos": [round(c, 4) for c in n["pos"]],
                   "world_file_pos": [round(c, 4) for c in _node_world_file(nodes, n["name"])],
                   "cm": [round(c * cm_per_unit, 3) for c in _node_world_file(nodes, n["name"])]}
                  for n in nodes],
        "parts": parts_manifest,
        "stats": report["stats"],
        "validation": {"ok": report["ok"], "errors": report["errors"], "warnings": report["warnings"]},
        "lma": {"file": lma_path.name, "bytes": len(lma_bytes), "sha256": hashlib.sha256(lma_bytes).hexdigest()},
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    manifest_path = Path(args.manifest).resolve() if args.manifest else out_dir / "manifest.json"
    fc.write_json(manifest_path, manifest)
    print(f"[fb_export] wrote {lma_path} ({len(lma_bytes)} bytes)")
    print(f"[fb_export] stats: {json.dumps(report['stats'])}; errors {len(report['errors'])}, warnings {len(report['warnings'])}")
    for w in report["warnings"]:
        print("  warn: ", w)
    return manifest


def _node_world_file(nodes, name):
    model = {"nodes": nodes}
    worlds, _ = fl.node_world(model)
    i = fl.find_node(model, name)
    if i < 0:
        return (0.0, 0.0, 0.0)
    w = worlds[i][3]
    return (w[0], w[1], w[2])


def main():
    args = parse_args()
    export_scene(args)


if __name__ == "__main__":
    if bpy is None:
        print("fb_export.py must run inside Blender (blender -b asset.blend --python fb_export.py -- --out DIR --id name)")
        sys.exit(2)
    main()
