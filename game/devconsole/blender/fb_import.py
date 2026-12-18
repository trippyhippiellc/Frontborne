"""Frontborne: import an exported asset (OBJ + MTL + PNG, or glTF/GLB) into Blender.

Run inside Blender:
  Scripting workspace > Open > fb_import.py > Run Script (Alt+P).
  Then File > Import > Frontborne Asset (.obj/.gltf/.glb).

It reads the sidecar JSON beside the file when there is one and keeps the source
name and export scale on the imported objects (scene["fb_*"]) so fb_export.py can
write the matching sidecar back out.
"""
bl_info = {"name": "Frontborne Asset Import", "blender": (3, 6, 0), "category": "Import-Export"}

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper
from pathlib import Path

try:
    from fb_common import read_sidecar, export_scale_of, fallback_scale_for, VERSION
except ImportError:  # loaded straight from the Text Editor with no module path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fb_common import read_sidecar, export_scale_of, fallback_scale_for, VERSION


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
            else:
                if hasattr(bpy.ops.wm, "obj_import"):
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
    bpy.utils.register_class(FB_OT_import_asset)
    bpy.types.TOPBAR_MT_file_import.append(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu_func)
    bpy.utils.unregister_class(FB_OT_import_asset)


if __name__ == "__main__":
    register()
    # Running the script from the Text Editor registers the operator and opens the picker.
    try:
        bpy.ops.import_scene.fb_asset("INVOKE_DEFAULT")
    except Exception:
        pass
