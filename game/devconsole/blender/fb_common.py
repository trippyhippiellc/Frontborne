"""Shared helpers for the Frontborne Blender scripts (fb_import.py, fb_export.py).

Put this file, fb_import.py and fb_export.py in one folder (game\\devconsole\\blender\\)
In Blender 4.x: Scripting workspace > Open > fb_import.py (or fb_export.py) > Run Script.
The console folder (game/devconsole) is added to sys.path so the scripts share sfexport.py
with the console when it is beside them.

Python 3.11+ (Blender 4.x built-in) and standard library only: no add-ons needed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VERSION = "10.1"

try:
    HERE = Path(__file__).resolve().parent
except NameError:  # run from a text block with no file path
    HERE = Path.cwd()
CONSOLE_DIR = HERE.parent
if str(CONSOLE_DIR) not in sys.path:
    sys.path.insert(0, str(CONSOLE_DIR))


def read_sidecar(path) -> dict | None:
    """The sidecar JSON written beside an exported asset (same stem), or None."""
    p = Path(path)
    side = p.with_suffix(".json")
    if not side.is_file():
        return None
    try:
        return json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_sidecar(path, side: dict):
    p = Path(path)
    p.write_text(json.dumps(side, indent=1), encoding="utf-8")


def export_scale_of(side: dict | None, fallback: float = 0.00233) -> float:
    """The factor the exported OBJ was scaled by (native units -> metres)."""
    if side:
        try:
            v = float(side.get("scale", {}).get("export_scale", 0))
            if v > 0:
                return v
        except (TypeError, ValueError):
            pass
    return fallback


def fallback_scale_for(side: dict | None) -> float:
    """Weapons use the game's 0.233 cm/unit, everything else 0.5 cm/unit; in metres that is /100."""
    if side:
        try:
            cm = float(side.get("scale", {}).get("game_cm_per_unit", 0.5))
            return cm / 100.0
        except (TypeError, ValueError):
            pass
    return 0.5 / 100.0


def ensure_blender_preset(scene):
    """Metres, unit scale 1.0, Y up, -Z forward: the export preset the sidecar records."""
    try:
        scene.unit_settings.system = "METRIC"
        scene.unit_settings.scale_length = 1.0
    except Exception:
        pass


def register_class_once(cls, menu=None, menu_func=None):
    """Register an operator and append it to a menu; safe to run the script twice."""
    import bpy
    try:
        bpy.utils.unregister_class(cls)
    except Exception:
        pass
    bpy.utils.register_class(cls)
    if menu is not None and menu_func is not None:
        try:
            menu.remove(menu_func)
        except Exception:
            pass
        try:
            menu.append(menu_func)
        except Exception:
            pass


def unregister_class_safe(cls, menu=None, menu_func=None):
    import bpy
    if menu is not None and menu_func is not None:
        try:
            menu.remove(menu_func)
        except Exception:
            pass
    try:
        bpy.utils.unregister_class(cls)
    except Exception:
        pass
