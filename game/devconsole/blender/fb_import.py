"""Frontborne: import an exported asset (OBJ + MTL + PNG, or glTF/GLB) into Blender.

Blender 4.x, no add-ons:
  1. Scripting workspace > Open > game/devconsole/blender/fb_import.py > Run Script (Alt+P).
  2. File > Import > Frontborne Asset (.obj/.gltf/.glb) and pick the exported file.

It reads the sidecar JSON beside the file when there is one and keeps the source
name and export scale on the imported objects and the scene (fb_* properties) so
fb_export.py can write the matching sidecar back out.
"""
bl_info = {"name": "Frontborne Asset Import", "blender": (4, 0, 0), "category": "Import-Export"}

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
        if new:
            for o in context.selected_objects:
                o.select_set(False)
            for o in new:
                o.select_set(True)
            context.view_layer.objects.active = new[0]
        self.report({"INFO"}, f"Frontborne: imported {name} ({len(new)} objects, export scale {scale:g})")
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
