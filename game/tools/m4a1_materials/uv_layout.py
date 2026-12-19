#!/usr/bin/env python3
"""UV layout for the M4A1 band atlas (used when a model has no usable UVs).

The atlas in sf_a_g_m4a1_hq.dds is split into tileable material bands (see m4lib.BANDS).
A face is projected per dominant normal axis into the band for its material:

  * side faces    (normal +-Z): u = X / tile_mm, v = Y / band_height_mm
  * top/bottom    (normal +-Y): u = X / tile_mm, v = Z / band_height_mm
  * front/back    (normal +-X): u = Z / tile_mm, v = Y / band_height_mm

u runs along the weapon length (muzzle direction on side/top faces) so the painted
scratches and brushed streaks follow the real barrel axis. Each band wraps in u and v,
so the projected coordinates are taken modulo 1. UV v is top-down, as `Shared/SF/Lma.cpp`
and D3D expect (v = 0 is the top row of the atlas).

The decoder resolves a texture stem in the model's folder with `.dds` before `.png`
(`Materials::index_for` in Shared/SF/Model.cpp), so the DXT1 `.dds` is the runtime map
and the `.png` is only an authoring copy.
"""
from __future__ import annotations

import copy
import math
from pathlib import Path

from m4lib import BANDS, MARKINGS, TEX

# Marking quads: (atlas pixel box, physical size in mm, text baseline direction).
# The boxes match m4lib.MARKINGS. A modeller places a quad on a flat receiver/magazine
# face and maps it to the box: for the right side (+Z) corners are
# (x0,y0),(x1,y0),(x1,y1),(x0,y1) -> (px0,py1),(px1,py1),(px1,py0),(px0,py0);
# for the left side (-Z) reverse x so the text reads left-to-right from outside.
DECAL_QUADS = {
    "rollmark": {"box": MARKINGS["rollmark"], "size_mm": (64.0, 9.0),
                 "note": "right side of upper receiver, behind the ejection port"},
    "property": {"box": MARKINGS["property"], "size_mm": (52.0, 5.3),
                 "note": "left side of magazine well / lower receiver"},
    "selector": {"box": MARKINGS["selector"], "size_mm": (42.0, 6.2),
                 "note": "left side of lower receiver around the selector lever"},
    "magazine": {"box": MARKINGS["magazine"], "size_mm": (28.0, 10.1),
                 "note": "lower side panel of the magazine body"},
    "caliber": {"box": MARKINGS["caliber"], "size_mm": (28.0, 6.0),
                "note": "right side of barrel or front sight base"},
    "maker": {"box": MARKINGS["maker"], "size_mm": (34.0, 5.4),
              "note": "top/side of stock or handguard panel"},
    "serial": {"box": MARKINGS["serial"], "size_mm": (26.0, 3.4),
               "note": "left side of lower receiver, small plate"},
    "selector_red": {"box": MARKINGS["selector_red"], "size_mm": (28.0, 7.0),
                     "note": "right side of lower receiver, near selector"},
}


def band_height_mm(band: str) -> float:
    y0, y1, tile = BANDS[band]
    return (y1 - y0) * tile / float(TEX)


def project_band_uv(point, normal, band: str):
    """Return (u, v) in top-down UV space for a face point in millimetres."""
    y0, y1, tile = BANDS[band]
    if tile <= 0:
        raise ValueError("the markings band is addressed by DECAL_QUADS, not by projection")
    x, y, z = point
    ax, ay, az = abs(normal[0]), abs(normal[1]), abs(normal[2])
    if az >= ax and az >= ay:
        a, b = x, y
    elif ay >= ax:
        a, b = x, z
    else:
        a, b = z, y
    u = (a / tile) % 1.0
    vv = (b / band_height_mm(band)) % 1.0
    u_px = u * TEX
    v_px = y0 + vv * (y1 - y0)
    return (u_px / TEX, v_px / TEX)


def decal_uv(box, corner_index: int):
    """UV for a decal quad corner 0..3 (bottom-left, bottom-right, top-right, top-left)."""
    x0, y0, x1, y1 = box
    return {
        0: (x0 / TEX, y1 / TEX),
        1: (x1 / TEX, y1 / TEX),
        2: (x1 / TEX, y0 / TEX),
        3: (x0 / TEX, y0 / TEX),
    }[corner_index]


def _face_normal(p0, p1, p2):
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / n, ny / n, nz / n)


def retexture_lma(model: dict, band_for_mesh=None) -> dict:
    """Return a copy of an sfcore LMA dict with band-projected UVs.

    `band_for_mesh(mesh_index, mesh, submesh_index)` chooses a band name; by default it
    uses the material name/layer first and falls back to a sane cycle. This helper is
    for previews and for testing a model that arrived without UVs. It does NOT touch any
    geometry or model file on disk.
    """
    out = copy.deepcopy(model)
    mats = out.get("materials", [])
    for mi, mesh in enumerate(out.get("meshes", [])):
        for si, sub in enumerate(mesh.get("submeshes", [])):
            mat = mats[sub.get("material", 0)] if sub.get("material", 0) < len(mats) else {}
            name = " ".join([str(mat.get("name", ""))] + [str(x) for x in mat.get("layers", [])])
            if band_for_mesh is not None:
                band = band_for_mesh(mi, mesh, si)
            else:
                from m4lib import classify_material
                band = classify_material(name, mi)
            verts = sub["vertices"]
            idx = sub["indices"]
            for t in range(0, len(idx) - 2, 3):
                a, b, c = idx[t], idx[t + 1], idx[t + 2]
                pa, pb, pc = verts[a]["pos"], verts[b]["pos"], verts[c]["pos"]
                n = _face_normal(pa, pb, pc)
                verts[a]["uv"] = project_band_uv(pa, n, band)
                verts[b]["uv"] = project_band_uv(pb, n, band)
                verts[c]["uv"] = project_band_uv(pc, n, band)
    return out


def uv_report(model: dict) -> dict:
    """Inspect an sfcore LMA dict's UVs: count usable triangles and UV bounds."""
    total = 0
    usable = 0
    umin = vmin = 1e9
    umax = vmax = -1e9
    degenerate = 0
    for mesh in model.get("meshes", []):
        for sub in mesh.get("submeshes", []):
            idx = sub.get("indices", [])
            verts = sub.get("vertices", [])
            for t in range(0, len(idx) - 2, 3):
                a, b, c = verts[idx[t]], verts[idx[t + 1]], verts[idx[t + 2]]
                total += 1
                ua, va = a.get("uv", (0.0, 0.0))
                ub, vb = b.get("uv", (0.0, 0.0))
                uc, vc = c.get("uv", (0.0, 0.0))
                area = abs((ub - ua) * (vc - va) - (uc - ua) * (vb - va))
                if area > 1e-12:
                    usable += 1
                    umin = min(umin, ua, ub, uc); umax = max(umax, ua, ub, uc)
                    vmin = min(vmin, va, vb, vc); vmax = max(vmax, va, vb, vc)
                else:
                    degenerate += 1
    return {
        "triangles": total, "triangles_with_uv_area": usable, "degenerate_uv_triangles": degenerate,
        "uv_bounds": [round(umin, 4), round(vmin, 4), round(umax, 4), round(vmax, 4)] if usable else None,
        "has_uvs": usable > total * 0.98 if total else False,
    }
