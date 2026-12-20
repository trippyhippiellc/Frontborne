"""Import a Frontborne LMA model into Blender as an editable, rigged asset.

Run inside Blender 4.x (headless):
  blender -b --factory-startup --python fb_import.py -- --lma sf_a_g_ak74.lma --out ak74.blend
  blender -b --factory-startup --python fb_import.py -- --lma gun.lma --out gun.blend --texture-dir art/

What you get:
  * metres, +X = muzzle/forward, +Z = up, +Y = the weapon's left side (-Y right);
    the LMA file frame (+X muzzle, +Y up, +Z shooter's left) is the mirror of
    Blender's frame, so faces are rewound on import and the round trip returns
    the original Blender coordinates; the scene keeps the LMA origin (for a
    shipped/template gun that is the pivot the .sfc view config expects, so a
    replacement gun built over an imported one keeps the first-person placement);
  * one armature "FB_Rig_<name>" with one bone per LMA node (bind-pose head
    positions; bone local axes are Blender's, not the game's);
  * one mesh object per LMA mesh, named after its node (the engine draws the
    node's name as the part name), with an Armature modifier and vertex groups
    from the LMA skin (or one rigid group when the mesh has no skin);
  * one material per LMA material, Principled BSDF + image texture for the first
    layer (the only layer the engine draws), UVs flipped to Blender's v up;
  * custom split normals from the file, so authored hard edges and smooth
    shading survive the round trip.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError:  # pragma: no cover - plain-python import for syntax checks
    bpy = None

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fb_common as fc  # noqa: E402
import fb_lma as fl  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Import an LMA model into Blender")
    ap.add_argument("--lma", required=True, help="LMA file to import")
    ap.add_argument("--out", default="", help="path of the .blend file to save")
    ap.add_argument("--texture-dir", action="append", default=[], help="extra folder to look for textures")
    ap.add_argument("--cm-per-unit", type=float, default=fc.WEAPON_CM_PER_UNIT,
                    help="game cm per native unit (0.233 weapons, 0.5 characters/props)")
    ap.add_argument("--with-empty-nodes", action="store_true",
                    help="also add an empty object per node beside the armature bones")
    return ap.parse_args(argv)


def _clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _build_materials(model, tex_dirs):
    mats = []
    for i, mat_def in enumerate(model.get("materials", [])):
        name = mat_def.get("name") or f"material_{i}"
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat["fb_material_index"] = i
        layer = ""
        layers = mat_def.get("layers", [])
        if layers:
            layer = layers[0]
        mat["fb_layer"] = layer
        mat["fb_layers"] = json.dumps(layers)
        nodes = mat.node_tree.nodes
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.55
            bsdf.inputs["Metallic"].default_value = 0.0
        tex_path = fc.resolve_texture(layer, tex_dirs) if layer else None
        if tex_path is not None:
            try:
                img = bpy.data.images.load(str(tex_path), check_existing=True)
                tex = nodes.new("ShaderNodeTexImage")
                tex.image = img
                tex.name = "Frontborne Diffuse"
                tex.label = f"diffuse: {layer}"
                tex.location = (-420, 120)
                if bsdf is not None:
                    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
                mat["fb_source_texture"] = str(tex_path)
            except Exception as exc:  # keep importing the geometry even if the image is unreadable
                print(f"[fb_import] warning: material '{name}': texture {tex_path}: {exc}")
        mats.append(mat)
    return mats


def _build_armature(name, model, worlds, parents, metres_per_unit):
    arm_data = bpy.data.armatures.new(f"FB_Rig_{name}")
    arm_obj = bpy.data.objects.new(f"FB_Rig_{name}", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        nodes = model.get("nodes", [])
        heads = []
        for i, n in enumerate(nodes):
            w = worlds[i][3]
            heads.append(Vector(fc.to_blender_point((w[0], w[1], w[2]), metres_per_unit)))
        children = {}
        for i, p in enumerate(parents):
            if p >= 0:
                children.setdefault(p, []).append(i)
        made = []
        for i, n in enumerate(nodes):
            eb = arm_data.edit_bones.new(n.get("name") or f"node{i}")
            head = heads[i]
            kid = children.get(i, [])
            if kid:
                tail = heads[kid[0]]
            else:
                tail = head + Vector((0.0, 0.0, 0.03))
            if (tail - head).length < 1e-4:
                tail = head + Vector((0.0, 0.0, 0.03))
            eb.head = head
            eb.tail = tail
            made.append(eb)
        for i, p in enumerate(parents):
            if 0 <= p < len(made) and made[p] is not made[i]:
                made[i].parent = made[p]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def _build_mesh_object(model, mesh_i, mesh_def, arm_obj, mats, worlds, metres_per_unit, source_lma):
    node_i = mesh_def.get("node", 0)
    node_name = model["nodes"][node_i].get("name") if 0 <= node_i < len(model.get("nodes", [])) else f"node{node_i}"
    verts, faces, face_mats, loop_uvs, loop_normals = [], [], [], [], []
    used_mats = []
    skin = mesh_def.get("skin")
    vertex_weight_map = []
    for sub in mesh_def.get("submeshes", []):
        mat_i = sub.get("material", 0)
        while len(mats) <= mat_i:
            mats.append(bpy.data.materials.new(f"material_{len(mats)}"))
        if mat_i not in used_mats:
            used_mats.append(mat_i)
        base = len(verts)
        for v in sub.get("vertices", []):
            p = fc.to_blender_point(v["pos"], metres_per_unit)
            verts.append(p)
            n_b = fc.to_blender_dir(v["normal"])
            l = (n_b[0] ** 2 + n_b[1] ** 2 + n_b[2] ** 2) ** 0.5 or 1.0
            vertex_weight_map.append((n_b[0] / l, n_b[1] / l, n_b[2] / l))
        for t in range(0, len(sub.get("indices", [])) - 2, 3):
            a, b, c = sub["indices"][t:t + 3]
            # The file frame is a mirror of Blender's, so rewind the face.
            faces.append((base + a, base + c, base + b))
            face_mats.append(used_mats.index(mat_i))
            for k in (a, c, b):
                uv = sub["vertices"][k]["uv"]
                loop_uvs.append((float(uv[0]), 1.0 - float(uv[1])))
                loop_normals.append(vertex_weight_map[base + k])
    me = bpy.data.meshes.new(node_name or f"mesh{mesh_i}")
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for li, uv in enumerate(loop_uvs):
        if li < len(uvl.data):
            uvl.data[li].uv = uv
    for mat_i in used_mats:
        me.materials.append(mats[mat_i])
    for poly, fm in zip(me.polygons, face_mats):
        poly.material_index = fm
    # The LMA split vertices already carry their own normals, so per-loop custom normals
    # reproduce the file's shading exactly (hard edges where normals differ).
    try:
        me.normals_split_custom_set(loop_normals)
    except Exception as exc:
        print(f"[fb_import] warning: {node_name}: custom normals not set: {exc}")
    obj = bpy.data.objects.new(node_name or f"mesh{mesh_i}", me)
    bpy.context.scene.collection.objects.link(obj)
    obj["fb_source_lma"] = source_lma
    obj["fb_node"] = node_name or ""
    obj["fb_mesh_index"] = mesh_i
    # Vertex groups: skin weights per original vertex, or one rigid group on the mesh node.
    groups = {}
    if skin:
        for vi, v in enumerate(verts):
            # LMA split vertices keep their "original" id; rebuild the same order per submesh below.
            pass
    # Rebuild per-vertex original ids in the same order the vertices were appended.
    orig_ids = []
    for sub in mesh_def.get("submeshes", []):
        for v in sub.get("vertices", []):
            orig_ids.append(int(v.get("original", 0)))
    if skin:
        for vi, oid in enumerate(orig_ids):
            if oid < 0 or oid >= len(skin):
                continue
            for bone, weight in skin[oid]:
                if bone < 0 or bone >= len(model["nodes"]) or weight <= 0:
                    continue
                bname = model["nodes"][bone].get("name") or f"node{bone}"
                g = groups.get(bname)
                if g is None:
                    g = obj.vertex_groups.get(bname) or obj.vertex_groups.new(name=bname)
                    groups[bname] = g
                g.add([vi], float(weight), "REPLACE")
    else:
        g = obj.vertex_groups.new(name=node_name or "node0")
        g.add(list(range(len(verts))), 1.0, "REPLACE")
    if arm_obj is not None:
        obj.parent = arm_obj
        mod = obj.modifiers.new("FB Armature", "ARMATURE")
        mod.object = arm_obj
    return obj


def _add_node_empties(model, worlds, parents, metres_per_unit):
    out = []
    empties = {}
    for i, n in enumerate(model.get("nodes", [])):
        w = worlds[i][3]
        e = bpy.data.objects.new(n.get("name") or f"node{i}", None)
        e.empty_display_type = "PLAIN_AXES"
        e.empty_display_size = 0.02
        e.location = fc.to_blender_point((w[0], w[1], w[2]), metres_per_unit)
        bpy.context.scene.collection.objects.link(e)
        e["fb_node"] = n.get("name") or f"node{i}"
        empties[i] = e
        out.append(e)
    for i, p in enumerate(parents):
        if 0 <= p < len(empties):
            empties[i].parent = empties[p]
            empties[i].location = Vector(e.location) - Vector(empties[p].location)
    return out


def import_lma(lma_path, out_blend="", texture_dirs=(), cm_per_unit=fc.WEAPON_CM_PER_UNIT,
               with_empty_nodes=False):
    lma_path = Path(lma_path).resolve()
    model = fl.read_lma_file(lma_path)
    if not model.get("nodes") or not model.get("meshes"):
        raise SystemExit(f"fb_import: {lma_path} has no nodes/meshes (is it a motion clip?)")
    metres_per_unit = fc.cm_to_metres(cm_per_unit)
    tex_dirs = [lma_path.parent] + [Path(d) for d in texture_dirs]
    report = fl.validate_model(model, profile="asset" if "SF_B_root" not in str(model["nodes"]) else "weapon",
                               tex_dirs=tex_dirs, max_tris=10_000_000, expect_material=False)
    if not report["ok"]:
        print("[fb_import] warning: source model issues: " + "; ".join(report["errors"][:5]))
    _clear_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    name = lma_path.stem
    scene["fb_asset_name"] = name
    scene["fb_source_lma"] = str(lma_path)
    scene["fb_cm_per_unit"] = float(cm_per_unit)

    worlds, parents = fl.node_world(model)
    mats = _build_materials(model, tex_dirs)
    arm_obj = _build_armature(name, model, worlds, parents, metres_per_unit)
    meshes = [_build_mesh_object(model, i, m, arm_obj, mats, worlds, metres_per_unit, str(lma_path))
              for i, m in enumerate(model.get("meshes", []))]
    if with_empty_nodes:
        _add_node_empties(model, worlds, parents, metres_per_unit)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    if meshes:
        bpy.context.view_layer.objects.active = meshes[0]
    if out_blend:
        out = Path(out_blend).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(out))
        print(f"[fb_import] saved {out}")
    print(f"[fb_import] {name}: {len(meshes)} parts, {len(model['nodes'])} nodes, "
          f"{fl.triangle_count(model)} tris, {len(mats)} materials, cm/unit {cm_per_unit}")
    return {"model": model, "objects": meshes, "armature": arm_obj, "out": out_blend}


def main():
    args = parse_args()
    import_lma(args.lma, args.out, args.texture_dir, args.cm_per_unit, args.with_empty_nodes)


if __name__ == "__main__":
    if bpy is None:
        print("fb_import.py must run inside Blender (blender -b --python fb_import.py -- --lma file.lma --out file.blend)")
        sys.exit(2)
    main()
