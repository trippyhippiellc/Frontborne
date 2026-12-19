"""Frontborne: import an exported asset (OBJ + MTL + PNG, or glTF/GLB) into Blender.

Blender 4.x, no add-ons:
  1. Scripting workspace > Open > game/devconsole/blender/fb_import.py > Run Script (Alt+P).
  2. File > Import > Frontborne Asset (.obj/.gltf/.glb) and pick the exported file.

It reads the sidecar JSON beside the file when there is one and keeps the source
name and export scale on the imported objects and the scene (fb_* properties) so
fb_export.py can write the matching sidecar back out.  When the sidecar carries a
rig and skin (character pieces), the skeleton is rebuilt as a Blender armature and
vertex groups + an Armature modifier are added to the meshes; the armature's bone
positions are the bind-pose positions, its local axes are not the game's.
"""
bl_info = {"name": "Frontborne Asset Import", "blender": (4, 0, 0), "category": "Import-Export"}

import json
import sys
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper

try:
    from fb_common import read_sidecar, export_scale_of, fallback_scale_for, ensure_blender_preset, register_class_once, unregister_class_safe, VERSION
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fb_common import read_sidecar, export_scale_of, fallback_scale_for, ensure_blender_preset, register_class_once, unregister_class_safe, VERSION


def _to_blender(p, scale):
    """Native model units (Y up, -Z forward) -> Blender metres (Z up, -Y forward)."""
    return (float(p[0]) * scale, -float(p[2]) * scale, float(p[1]) * scale)


def _build_armature(side: dict | None, name: str, scale: float):
    """Rebuild the skeleton from the sidecar's "rig" list as a Blender armature.

    Every node of the model becomes one bone at its bind-pose model-space position (head);
    its tail points at the first child when there is one, else a short stub along +Z.
    The bind rotations are not reproduced: this armature is for looking at and re-posing,
    not a lossless copy of the 3ds Max biped's local axes.
    """
    rig = (side or {}).get("rig") or {}
    bones = rig.get("bones") or []
    if not bones:
        return None
    arm = bpy.data.armatures.new(f"FB_Rig_{name}")
    obj = bpy.data.objects.new(f"FB_Rig_{name}", arm)
    bpy.context.scene.collection.objects.link(obj)
    prev_active = bpy.context.view_layer.objects.active
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        children = {}
        for b in bones:
            children.setdefault(b.get("parent", ""), []).append(b)
        made = {}
        for b in bones:
            eb = arm.edit_bones.new(b.get("name") or "node")
            head = _to_blender(b.get("head", (0, 0, 0)), scale)
            kids = children.get(b.get("name", ""), [])
            tail = _to_blender(kids[0].get("head", b.get("head", (0, 0, 0))), scale) if kids else (head[0], head[1], head[2] + 0.04)
            if abs(tail[0] - head[0]) + abs(tail[1] - head[1]) + abs(tail[2] - head[2]) < 1e-5:
                tail = (head[0], head[1], head[2] + 0.04)
            eb.head = head
            eb.tail = tail
            made[eb.name] = eb
        for b in bones:
            eb = made.get(b.get("name") or "node")
            par = made.get(b.get("parent") or "")
            if eb is not None and par is not None and par is not eb:
                eb.parent = par
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    if prev_active is not None:
        bpy.context.view_layer.objects.active = prev_active
    return obj


def _bind_vertices(obj, pts, tol: float) -> int:
    """Give one imported mesh object vertex groups from bind positions (Blender metres)."""
    me = obj.data
    if not pts:
        return 0
    cell = max(tol, 1e-3) * 2.0
    grid = {}
    for i, (p, _w) in enumerate(pts):
        key = (int(p[0] // cell), int(p[1] // cell), int(p[2] // cell))
        grid.setdefault(key, []).append(i)
    groups = {}
    assigned = 0
    for v in me.vertices:
        co = v.co
        kx, ky, kz = int(co.x // cell), int(co.y // cell), int(co.z // cell)
        best, best_d = None, None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for i in grid.get((kx + dx, ky + dy, kz + dz), ()):
                        q = pts[i][0]
                        d = (co.x - q[0]) ** 2 + (co.y - q[1]) ** 2 + (co.z - q[2]) ** 2
                        if best_d is None or d < best_d:
                            best, best_d = i, d
        if best is None or best_d is None or best_d > tol * tol:
            continue
        for bone, weight, bname in pts[best][1]:
            if not bname or weight <= 0.0:
                continue
            g = groups.get(bname)
            if g is None:
                g = obj.vertex_groups.get(bname) or obj.vertex_groups.new(name=bname)
                groups[bname] = g
            g.add([v.index], float(weight), "REPLACE")
        assigned += 1
    return assigned


def _apply_skin(meshes, side: dict | None, armature, scale: float) -> int:
    """Assign the sidecar's skin weights to the imported meshes and attach the armature."""
    entries = (side or {}).get("skin") or []
    pts = []
    for entry in entries:
        for bind, weights in zip(entry.get("bind") or [], entry.get("weights") or []):
            if bind is None:
                continue
            pts.append((_to_blender(bind, scale), weights))
    if not pts:
        return 0
    tol = max(0.004, 0.6 * scale)          # ~0.6 native units, a fraction of a vertex weld gap
    total = 0
    for obj in meshes:
        total += _bind_vertices(obj, pts, tol)
        if armature is not None:
            obj.parent = armature
            mod = obj.modifiers.get("FB Armature") or obj.modifiers.new("FB Armature", "ARMATURE")
            mod.object = armature
    return total



class FB_OT_import_asset(bpy.types.Operator, ImportHelper):
    """Import a Frontborne Console export (OBJ/MTL/PNG or glTF/GLB) with its sidecar"""
    bl_idname = "import_scene.fb_asset"
    bl_label = "Frontborne Asset (.obj/.gltf/.glb)"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj;*.gltf;*.glb", options={"HIDDEN"}, maxlen=255)

    def execute(self, context):
        path = Path(self.filepath)
        if not path.is_file():
            self.report({"ERROR"}, f"No such file: {path}")
            return {"CANCELLED"}
        side = read_sidecar(path)
        before = set(bpy.data.objects)
        ext = path.suffix.lower()
        try:
            if ext in (".gltf", ".glb"):
                bpy.ops.import_scene.gltf(filepath=str(path))
            elif hasattr(bpy.ops.wm, "obj_import"):
                # Blender 3.6+/4.x OBJ importer (the old import_scene.obj was removed in 4.0).
                bpy.ops.wm.obj_import(filepath=str(path), forward_axis="NEGATIVE_Z", up_axis="Y")
            else:
                bpy.ops.import_scene.obj(filepath=str(path), axis_forward="-Z", axis_up="Y")
        except Exception as exc:
            self.report({"ERROR"}, f"Import failed: {exc}")
            return {"CANCELLED"}
        new = [o for o in bpy.data.objects if o not in before]
        name = (side or {}).get("name") or path.stem
        scale = export_scale_of(side, fallback_scale_for(side))
        for obj in new:
            obj["fb_source_key"] = str(((side or {}).get("source") or {}).get("key", ""))
            obj["fb_export_scale"] = scale
            obj["fb_asset_name"] = name
        scene = context.scene
        ensure_blender_preset(scene)
        scene["fb_asset_name"] = name
        scene["fb_source_key"] = str(((side or {}).get("source") or {}).get("key", ""))
        scene["fb_export_scale"] = scale
        scene["fb_export_scale_explicit"] = side is not None
        # Keep the whole sidecar so fb_export.py can write the skeleton, skin weights and
        # materials back out after an edit (the console's Import needs them to rebuild the LMA).
        try:
            scene["fb_sidecar_path"] = str(path.with_suffix(".json"))
            scene["fb_sidecar_json"] = json.dumps(side) if side else ""
            scene["fb_sidecar_kind"] = str((side or {}).get("type", "character"))
        except Exception:
            pass
        rig_note = ""
        mesh_objs = [o for o in new if getattr(o, "type", "") == "MESH"]
        armature = None
        try:
            armature = _build_armature(side, name, scale)
            if armature is not None:
                new.append(armature)
                rig_note = f", armature {len(armature.data.bones)} bones"
                if side and side.get("skin"):
                    skinned = _apply_skin(mesh_objs, side, armature, scale)
                    rig_note += f", {skinned} vertices weighted"
        except Exception as exc:
            rig_note = f" (rig skipped: {exc})"
        if new:
            for o in context.selected_objects:
                o.select_set(False)
            for o in new:
                o.select_set(True)
            context.view_layer.objects.active = new[0]
        self.report({"INFO"}, f"Frontborne: imported {name} ({len(new)} objects, export scale {scale:g}{rig_note})")
        return {"FINISHED"}


def menu_func(self, context):
    self.layout.operator(FB_OT_import_asset.bl_idname, text="Frontborne Asset (.obj/.gltf/.glb)")


def register():
    register_class_once(FB_OT_import_asset, bpy.types.TOPBAR_MT_file_import, menu_func)


def unregister():
    unregister_class_safe(FB_OT_import_asset, bpy.types.TOPBAR_MT_file_import, menu_func)


if __name__ == "__main__":
    register()
    # Running the script from the Text Editor registers the operator and opens the picker.
    try:
        bpy.ops.import_scene.fb_asset("INVOKE_DEFAULT")
    except Exception:
        pass
