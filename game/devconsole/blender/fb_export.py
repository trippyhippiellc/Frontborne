"""Frontborne: export Blender's scene back to the console's format (OBJ + MTL + textures + sidecar).

Blender 4.x, no add-ons:
  1. Scripting workspace > Open > game/devconsole/blender/fb_export.py > Run Script (Alt+P).
  2. File > Export > Frontborne Asset (.obj + sidecar).

Exports the selected mesh objects (or all meshes when nothing is selected), in
metres, Y up / -Z forward, triangulated, with materials and copied texture files
beside the OBJ. Writes <name>.json beside it; when the scene came from fb_import.py
the sidecar keeps the original source key and export scale so the console's Import
puts the mesh back at the game's native size (weapon 0.233 cm/unit, character/prop
0.5 cm/unit).  When the scene came from fb_import.py the sidecar's skeleton ("rig",
"bones"), skin weights ("skin") and material table are carried through unchanged so
the console's Import can rebuild the skinned LMA.
"""
bl_info = {"name": "Frontborne Asset Export", "blender": (4, 0, 0), "category": "Import-Export"}

import json
import sys
from pathlib import Path

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

try:
    from fb_common import read_sidecar, write_sidecar, export_scale_of, fallback_scale_for, ensure_blender_preset, register_class_once, unregister_class_safe, VERSION
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fb_common import read_sidecar, write_sidecar, export_scale_of, fallback_scale_for, ensure_blender_preset, register_class_once, unregister_class_safe, VERSION


def _image_files(meshes) -> list[Path]:
    """Image files used by the materials of the exported meshes (Blender 4.x node tree)."""
    out: list[Path] = []
    seen = set()

    def add_image(img):
        if not img or img.source != "FILE" or not img.filepath:
            return
        try:
            p = Path(bpy.path.abspath(img.filepath))
        except Exception:
            return
        if p.is_file() and str(p) not in seen:
            seen.add(str(p))
            out.append(p)

    for obj in meshes:
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or not getattr(mat, "node_tree", None):
                continue
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE":
                    add_image(node.image)
    return out


class FB_OT_export_asset(bpy.types.Operator, ExportHelper):
    """Export selected meshes as OBJ + MTL + textures + sidecar JSON for the Frontborne Dev Console"""
    bl_idname = "export_scene.fb_asset"
    bl_label = "Frontborne Asset (.obj + sidecar)"
    bl_options = {"REGISTER"}

    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj", options={"HIDDEN"}, maxlen=255)
    use_selection: BoolProperty(name="Selected objects only (else all meshes)", default=True)
    triangulate: BoolProperty(name="Triangulate", default=True)

    def execute(self, context):
        path = Path(self.filepath)
        if path.suffix.lower() != ".obj":
            path = path.with_suffix(".obj")
        out_dir = path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        scene = context.scene
        meshes = [o for o in context.selected_objects if o.type == "MESH"] if self.use_selection else [o for o in scene.objects if o.type == "MESH"]
        if not meshes:
            meshes = [o for o in scene.objects if o.type == "MESH"]
        if not meshes:
            self.report({"ERROR"}, "No mesh objects to export")
            return {"CANCELLED"}
        name = path.stem
        ensure_blender_preset(scene)
        prev_sel = [(o, o.select_get()) for o in context.view_layer.objects]
        visible = set()
        try:
            for o in context.view_layer.objects:
                try:
                    ok = o in meshes and o.visible_get()
                except Exception:
                    ok = o in meshes
                if ok:
                    visible.add(o)
                o.select_set(ok)
            try:
                # Blender 4.x OBJ exporter.
                bpy.ops.wm.obj_export(filepath=str(path), export_selected_objects=True, export_materials=True,
                                      export_triangulated_mesh=self.triangulate, forward_axis="NEGATIVE_Z", up_axis="Y",
                                      path_mode="COPY", apply_modifiers=True, export_uv=True, export_normals=True)
            except (AttributeError, TypeError):
                # Blender 3.6 fallback (the operator no longer exists in 4.x).
                bpy.ops.export_scene.obj(filepath=str(path), use_selection=True, use_materials=True,
                                         use_triangles=self.triangulate, axis_forward="-Z", axis_up="Y",
                                         path_mode="COPY", apply_modifiers=True, use_uvs=True, use_normals=True)
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        finally:
            for o, selected in prev_sel:
                try:
                    o.select_set(selected)
                except Exception:
                    pass

        # Sidecar: keep what fb_import.py recorded when the scene came from an export.  The
        # imported sidecar is stored on the scene (the export usually goes to another folder),
        # so the rig, skin weights and materials travel through an edit untouched.
        old = None
        saved_json = scene.get("fb_sidecar_json", "")
        if saved_json:
            try:
                old = json.loads(saved_json)
            except (TypeError, ValueError):
                old = None
        if old is None:
            old = read_sidecar(path)
        explicit = bool(scene.get("fb_export_scale_explicit", False))
        base_scale = fallback_scale_for(old)
        scene_scale = float(scene.get("fb_export_scale", 0) or 0)
        if scene_scale > 0 and explicit:
            scale = scene_scale
        elif old:
            scale = export_scale_of(old, base_scale)
        else:
            # A fresh scene: the console divides by its template's scale; record the matching one.
            scale = base_scale
        img_files = _image_files(meshes)
        tex_files = sorted({p.name for p in img_files})
        side = {
            "format": "frontborne-asset/1", "console": VERSION, "name": name,
            "type": (old or {}).get("type", "weapon"),
            "source": (old or {}).get("source", {"key": "", "file": "blender"}),
            "output": {"obj": path.name, "mtl": path.with_suffix(".mtl").name, "textures": tex_files},
            "scale": {"export_scale": scale, "game_cm_per_unit": (old or {}).get("scale", {}).get("game_cm_per_unit", 0.5),
                      "obj_units": "metres (native units * export_scale)",
                      "import_note": "divide OBJ coordinates by export_scale to return to native units"},
            "blender": {"preset": "frontborne", "unit_system": "METRIC", "unit_scale": 1.0, "obj_units": "metres",
                        "up_axis": "Y", "forward_axis": "-Z", "triangulate": bool(self.triangulate)},
            "stats": {"objects": len(meshes), "vertices": sum(len(o.data.vertices) for o in meshes),
                      "triangles": sum(len(o.data.polygons) for o in meshes)},
            "exported_by": f"Blender {bpy.app.version_string} / fb_export.py {VERSION}",
        }
        # Carry the skeleton, skin weights, material table and rig through from the import so
        # the console's character/prop Import can rebuild a skinned LMA from the edited OBJ.
        for keep in ("skin", "bones", "rig", "materials", "magic"):
            if old and keep in old:
                side[keep] = old[keep]
        if old and (old.get("type") in ("character", "weapon")):
            side["type"] = old["type"]
        armatures = [o for o in scene.objects if getattr(o, "type", "") == "ARMATURE"]
        side["blender"]["armatures"] = len(armatures)
        side["blender"]["vertex_groups"] = sum(len(o.vertex_groups) for o in meshes)
        if armatures:
            side["blender"]["armature_bones"] = sum(len(a.data.bones) for a in armatures)
        write_sidecar(path.with_suffix(".json"), side)
        self.report({"INFO"}, f"Frontborne: exported {name} ({len(meshes)} meshes, export scale {scale:g})")
        return {"FINISHED"}


def menu_func(self, context):
    self.layout.operator(FB_OT_export_asset.bl_idname, text="Frontborne Asset (.obj + sidecar)")


def register():
    register_class_once(FB_OT_export_asset, bpy.types.TOPBAR_MT_file_export, menu_func)


def unregister():
    unregister_class_safe(FB_OT_export_asset, bpy.types.TOPBAR_MT_file_export, menu_func)


if __name__ == "__main__":
    register()
    try:
        bpy.ops.export_scene.fb_asset("INVOKE_DEFAULT")
    except Exception:
        pass
