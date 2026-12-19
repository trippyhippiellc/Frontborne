#!/usr/bin/env python3
"""Renders the exported M4A1 LMA + atlas with the game's software renderer (devconsole/sfrender).

  py -3 game/tools/m4a1/render_m4a1_engine.py [--out DIR]

This reads the real engine files in game/assets/m4a1/export/ (same bytes the installer packs
into weapon_902.sff) and draws them through game/devconsole/sfrender.py, which uses the game's
LMA reader, texture-stem lookup and UV convention.  It is software rasteriser evidence of the
exported data, not a capture of the D3D11 renderer or of a live match.

Writes side.png, three_quarter.png and first_person.png into game/assets/m4a1/renders/.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(GAME / "devconsole"), str(GAME / "tools" / "gunremake"), str(GAME / "tools" / "gunmodel"), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfcore as sfc  # noqa: E402
import sfrender as sr  # noqa: E402
import render_remakes as rr  # noqa: E402  (image helpers only)

ASSETS = GAME / "assets" / "m4a1"
EXPORT = ASSETS / "export"
LIGHT = (-0.32, 0.72, 0.60)
SIGHT_Y_MM = 66.0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else ASSETS / "renders"
    out.mkdir(parents=True, exist_ok=True)
    lma = (EXPORT / "sf_a_g_m4a1.lma").read_bytes()
    model = sfc.read_model_bytes(lma)
    stats = sfc.model_stats(model)
    layer = [l for m in model["materials"] for l in m.get("layers", [])][0]
    textures = sr.TextureSet([EXPORT])
    if textures.find(layer) is None:
        raise SystemExit(f"atlas {layer}.png not found in {EXPORT}")
    item = sr.RenderItem(model, textures)
    lo, hi = item.bounds_lo, item.bounds_hi
    W, H = 1280, 720
    mm = 2.33
    views = [
        ("side", "ENGINE SIDE VIEW", rr.fit_side(lo, hi, W, H, pad_top=0.0)),
        ("three_quarter", "ENGINE THREE-QUARTER", rr.fit_three_quarter(lo, hi, W, H, pad_top=0.0)),
        ("first_person", "ENGINE FIRST-PERSON (SIGHT LINE)",
         ((lo[0] - 55.0, SIGHT_Y_MM / mm, 0.0), (hi[0], SIGHT_Y_MM / mm, 0.0), 56.0)),
    ]
    for key, label, (eye, target, fov) in views:
        w, h, rgba, info = sr.render_scene([item], width=W, height=H, eye=eye, target=target,
                                           fov_deg=fov, light=LIGHT, ambient=0.50, diffuse=0.72,
                                           rim=0.12, supersample=1)
        rgba = rr._flip_h(rgba, w, h)
        rr.caption(rgba, w, h, f"M4A1 PRODUCTION - {label}",
                   f"{stats['triangles']} TRIS - {stats['vertices']} VERTS - {stats['nodes']} NODES - "
                   f"{stats['meshes']} PART MESHES - ATLAS {layer}.png (SOFTWARE RASTERISER)")
        path = out / f"engine_{key}.png"
        rr.gl.save_png_pal(path, rgba, w, h, colors=256)
        print("FB_M4_ENGINE_RENDER", path, f"{path.stat().st_size // 1024} KiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
