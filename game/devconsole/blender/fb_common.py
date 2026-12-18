"""Shared helpers for the Frontborne Blender scripts (fb_import.py, fb_export.py).

Put this file, fb_import.py and fb_export.py in Blender's script folder or just run
the two scripts from Blender's Text Editor (Scripting workspace > Open > Run Script).
The console folder (game/devconsole) is added to sys.path so the scripts share
sfexport.py with the console.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VERSION = "10.0"
HERE = Path(__file__).resolve().parent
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
