"""Frontborne: export Blender's scene back to the console's format (OBJ + MTL + textures + sidecar).

Run inside Blender:
  Scripting workspace > Open > fb_export.py > Run Script (Alt+P).
  Then File > Export > Frontborne Asset (.obj).

Exports the selected mesh objects (or all meshes when nothing is selected), in
metres, triangulated, with materials and copied texture files beside the OBJ.
Writes <name>.json beside it; when the scene came from fb_import.py the sidecar
keeps the original source key and export scale so the console's Import puts the
mesh back at the game's native size (weapon 0.233 cm/unit, character/prop
0.5 cm/unit).
"""
bl_info = {"name": "Frontborne Asset Export", "blender": (3, 6, 0), "category": "Import-Export"}

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from pathlib import Path

try:
    from fb_common import read_sidecar, write_sidecar, export_scale_of, fallback_scale_for, VERSION
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fb_common import read_sidecar, write_sidecar, export_scale_of, fallback_scale_for, VERSION


class FB_OT_export_asset(bpy.types.Operator, ExportHelper):
    """Export selected meshes as OBJ + MTL + textures + sidecar JSON for the Frontborne Dev Console"""
    bl_idname = "export_scene.fb_asset"
    bl_label = "Frontborne Asset (.obj + sidecar)"
    bl_options = {"REGISTER"}

    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj", options={"HIDDEN"}, maxlen=255)
    use_selection: BoolProperty(name="Selected objects only (or all meshes)", default=True)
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
        prev_hidden = []
        try:
            # Hide/select only what is being exported without changing the user's selection for long.
            for o in context.view_layer.objects:
                prev_hidden.append((o, o.hide_get(), o.select_get()))
                o.select_set(o in meshes and o.visible_get())
            kwargs = dict(filepath=str(path), export_selected_objects=True, export_materials=True,
                          export_triangulated_mesh=self.triangulate, forward_axis="NEGATIVE_Z", up_axis="Y",
                          apply_modifiers=True)
            try:
                # Blender 4.x
                bpy.ops.wm.obj_export(path_mode="COPY", **kwargs)
            except (AttributeError, TypeError):
                bpy.ops.export_scene.obj(filepath=str(path), use_selection=True, use_materials=True,
                                         use_triangles=self.triangulate, axis_forward="-Z", axis_up="Y",
                                         path_mode="COPY", apply_modifiers=True)
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        finally:
            for o, hidden, selected in prev_hidden:
                try:
                    o.select_set(selected)
                except Exception:
                    pass

        # Sidecar: keep what fb_import.py recorded when the scene came from an export.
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
        tex_files = []
        for img in bpy.data.images:
            if img.source == "FILE" and img.filepath:
                p = Path(bpy.path.abspath(img.filepath))
                if p.is_file() and p.parent.resolve() == out_dir.resolve():
                    tex_files.append(p.name)
        side = {
            "format": "frontborne-asset/1", "console": VERSION, "name": name,
            "type": (old or {}).get("type", "weapon"),
            "source": (old or {}).get("source", {"key": "", "file": "blender"}),
            "output": {"obj": path.name, "mtl": path.with_suffix(".mtl").name, "textures": sorted(set(tex_files))},
            "scale": {"export_scale": scale, "game_cm_per_unit": (old or {}).get("scale", {}).get("game_cm_per_unit", 0.5),
                      "obj_units": "metres (native units * export_scale)",
                      "import_note": "divide OBJ coordinates by export_scale to return to native units"},
            "stats": {"objects": len(meshes), "vertices": sum(len(o.data.vertices) for o in meshes),
                      "triangles": sum(len(o.data.loop_triangles) if o.data.loop_triangles else len(o.data.polygons) for o in meshes)},
            "exported_by": f"Blender {bpy.app.version_string} / fb_export.py",
        }
        write_sidecar(path.with_suffix(".json"), side)
        self.report({"INFO"}, f"Frontborne: exported {name} ({len(meshes)} meshes, export scale {scale:g})")
        return {"FINISHED"}


def menu_func(self, context):
    self.layout.operator(FB_OT_export_asset.bl_idname, text="Frontborne Asset (.obj + sidecar)")


def register():
    bpy.utils.register_class(FB_OT_export_asset)
    bpy.types.TOPBAR_MT_file_export.append(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(menu_func)
    bpy.utils.unregister_class(FB_OT_export_asset)


if __name__ == "__main__":
    register()
    try:
        bpy.ops.export_scene.fb_asset("INVOKE_DEFAULT")
    except Exception:
        pass
