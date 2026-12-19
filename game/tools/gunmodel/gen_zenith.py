#!/usr/bin/env python3
"""Builds the ZENITH AR-9: an original modern carbine sample in the game's own LMA format.

  py -3 game/tools/gunmodel/gen_zenith.py [--out DIR] [--tga] [--old-lma PATH] [--no-images]

Outputs (default DIR = game/devconsole/samples/gun_zenith):
  sf_a_g_zenith.lma   the gun model the game's loader reads (gun mesh only; borrows a
                      template weapon's rig, hands, clips and .sfc through the Dev Console)
  sf_a_g_zenith.png   512x512 generated texture atlas (polymer, steel wear, markings, opaque)
  sf_a_g_zenith.tga   same atlas as uncompressed TGA (only with --tga; the game reads .png too)
  sf_a_g_zenith.obj/.mtl/.glb   open exports (metres, Y up in glTF, MTL/glTF point at the PNG)
  sf_a_g_zenith.png   also shows the generated atlas (opaque)
  preview_side.png, preview_firstperson.png   software-rendered old vs new (indexed PNG)
  manifest.json       tri/vertex counts, bounds and file list

--old-lma renders a real old gun extracted from the game data beside the new one instead
of the built-in low-poly stand-in.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gunlib as gl  # noqa: E402
import render as rr  # noqa: E402
from gunlib import (ATLAS, TEX, MeshBuilder, add_box, add_cyl, add_loft, add_quad_decal,  # noqa: E402
                    to_lma, write_lma_file, write_obj_glb, make_atlas, save_png, save_tga, draw_text)
import sfcore as sfc  # noqa: E402

GUN_ID = "zenith"
DEFAULT_OUT = HERE.parents[1] / "devconsole" / "samples" / "gun_zenith"
MUZZLE_MM = (518.0, 0.0, 0.0)
EJECT_MM = (104.0, 14.0, 24.0)


# ── the original gun ────────────────────────────────────────────────────────────
def build_zenith() -> MeshBuilder:
    mb = MeshBuilder()

    # ── receiver group ───────────────────────────────────────────────────────
    # Bore axis is y = 0, z = 0.  X runs from -352 (butt pad) to +516 (muzzle brake).
    add_box(mb, (60, 6, 0), (300, 58, 44), bevel=4, band="POLY")             # upper receiver
    add_box(mb, (20, -32, 0), (230, 52, 40), bevel=4, band="POLY")           # lower receiver
    add_box(mb, (128, -62, 0), (78, 46, 46), bevel=3, band="POLY")           # magwell
    add_box(mb, (128, -86, 0), (86, 10, 52), bevel=2.5, band="POLY")         # magwell flare
    add_box(mb, (108, 12, 22.2), (62, 20, 1.6), band="DARK")                 # ejection port mouth
    add_box(mb, (108, 12, 23.9), (68, 26, 2.4), bevel=0.9, band="STEEL")     # dust cover
    add_box(mb, (66, 10, 25), (16, 22, 9), bevel=2.5, band="POLY", rot=(0, 22, 0))   # brass deflector
    add_box(mb, (-12, -20, -22.4), (36, 10, 4), bevel=1.5, band="STEEL")     # bolt catch (left)
    add_cyl(mb, (10, 12, 21), (10, 12, 35), 7.5, seg=12, band="STEEL", bevel=1.5)   # forward assist
    add_cyl(mb, (10, 12, 35), (10, 12, 40), 8.5, seg=12, band="DARK", bevel=1.0)
    add_cyl(mb, (-90, 30, 0), (-124, 30, 0), 4.5, seg=10, band="STEEL", bevel=1.0)  # charging handle
    add_box(mb, (-128, 30, 0), (9, 9, 56), bevel=2.5, band="STEEL")          # T-handle bar
    add_box(mb, (-128, 30, -31), (11, 7, 11), bevel=1.5, band="DARK")        # handle latch
    add_cyl(mb, (118, -48, -21), (118, -48, 21), 4.5, seg=10, band="STEEL")  # takedown pin (front)
    add_cyl(mb, (-74, -36, -21), (-74, -36, 21), 4.5, seg=10, band="STEEL")  # takedown pin (rear)
    add_cyl(mb, (62, -38, 20), (62, -38, 27), 8, seg=12, band="STEEL", bevel=1.0)   # mag release
    add_cyl(mb, (62, -38, -27), (62, -38, -20), 8, seg=12, band="STEEL", bevel=1.0)
    add_cyl(mb, (-30, -38, 20), (-30, -38, 24), 6.5, seg=12, band="STEEL", bevel=1.0)  # selector
    add_box(mb, (-17, -38, 25.2), (30, 8, 5), bevel=1.5, band="ACCENT", rot=(0, 0, -14))
    add_cyl(mb, (-30, -38, -20), (-30, -38, -24), 6.5, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (-17, -38, -25.2), (30, 8, 5), bevel=1.5, band="ACCENT", rot=(0, 0, -14))
    add_box(mb, (-12, -70, 0), (8, 26, 9), bevel=2, band="STEEL", rot=(0, 0, 12))    # trigger
    add_box(mb, (-10, -84, 0), (70, 5, 18), bevel=2, band="STEEL")           # trigger guard bottom
    add_box(mb, (21, -70, 0), (5, 26, 18), bevel=2, band="STEEL")            # trigger guard front

    # picatinny rail on the receiver (base + teeth)
    add_box(mb, (60, 37, 0), (296, 8, 22), bevel=1.0, band="STEEL")
    x = -84.0
    while x <= 204.0:
        add_box(mb, (x, 42.5, 0), (6.5, 5, 20), band="STEEL")
        x += 11.3

    # ── handguard with rails ─────────────────────────────────────────────────
    add_box(mb, (320, 6, 0), (200, 52, 46), bevel=10, band="POLY")           # octagonal-ish tube
    add_box(mb, (424, 6, 0), (10, 50, 44), bevel=3, band="STEEL")            # front end cap
    add_box(mb, (320, 37.5, 0), (204, 8, 22), bevel=1.0, band="STEEL")       # top rail base
    x = 228.0
    while x <= 412.0:
        add_box(mb, (x, 43, 0), (6.5, 5, 20), band="STEEL")
        x += 11.3
    for sx in (250, 284, 318, 352, 386):                                     # cooling / mount slots
        add_box(mb, (sx, 4, 23.2), (24, 8, 1.6), band="DARK")
        add_box(mb, (sx, 4, -23.2), (24, 8, 1.6), band="DARK")
        add_box(mb, (sx, -20.2, 0), (24, 1.6, 8), band="DARK")
    add_box(mb, (244, 6, -25.5), (44, 10, 6), bevel=1.0, band="STEEL")       # short side rail (left)
    for sx in (228, 240, 252, 264):
        add_box(mb, (sx, 13, -25.5), (7, 5, 8), band="STEEL")

    # ── barrel, gas block, muzzle brake ──────────────────────────────────────
    add_cyl(mb, (60, 0, 0), (470, 0, 0), 8, seg=16, band="STEEL")            # barrel
    add_cyl(mb, (208, 0, 0), (222, 0, 0), 15, seg=14, band="DARK", bevel=1.5)  # barrel nut
    add_box(mb, (436, -2, 0), (24, 34, 26), bevel=4, band="STEEL")           # gas block
    add_cyl(mb, (452, 0, 0), (504, 0, 0), 13, seg=16, band="STEEL", bevel=2.5)  # brake body
    add_cyl(mb, (502, 0, 0), (516, 0, 0), 11, seg=16, band="DARK", bevel=1.5)   # brake crown
    for sx in (466, 482):
        add_box(mb, (sx, 11.4, 0), (9, 4, 18), band="DARK")                  # top ports
        add_box(mb, (sx, 0, 11.8), (9, 9, 3), band="DARK")                   # side ports
        add_box(mb, (sx, 0, -11.8), (9, 9, 3), band="DARK")

    # ── curved magazine ──────────────────────────────────────────────────────
    import math
    pivot = (128.0 + 360.0, -82.0)
    stations = []
    n_st = 12
    for i in range(n_st):
        s = 195.0 * i / (n_st - 1)
        phi = s / 360.0
        cx = pivot[0] - 360.0 * math.cos(phi)
        cy = pivot[1] - 360.0 * math.sin(phi)
        stations.append((cx, cy, phi - math.pi / 2.0, 31.0, 15.0))
    add_loft(mb, stations, band="POLY", bevel=4.0)
    phi_max = 195.0 / 360.0
    end = stations[-1]
    tang = (math.cos(end[2]), math.sin(end[2]))
    deg = math.degrees(end[2])
    add_box(mb, (end[0] + tang[0] * 3.0, end[1] + tang[1] * 3.0, 0), (11, 68, 35), bevel=3, band="DARK", rot=(0, 0, deg))
    add_box(mb, (128, -79, 0), (10, 72, 37), bevel=2, band="DARK", rot=(0, 0, -90))
    mid = stations[6]
    for dz in (15.6, -15.6):
        add_box(mb, (mid[0], mid[1], dz), (5, 26, 1.6), band="DARK", rot=(0, 0, math.degrees(mid[2])))
    # front spine rib
    rib = stations[5]
    add_box(mb, (rib[0] + math.cos(rib[2]) * 30.5, rib[1] + math.sin(rib[2]) * 30.5, 0), (4, 100, 12),
            bevel=1.5, band="POLY", rot=(0, 0, math.degrees(rib[2])))

    # ── stock ────────────────────────────────────────────────────────────────
    add_cyl(mb, (-90, 8, 0), (-262, 8, 0), 14, seg=14, band="DARK")          # buffer tube
    add_cyl(mb, (-92, 8, 0), (-106, 8, 0), 19, seg=14, band="STEEL", bevel=1.8)   # castle nut
    add_box(mb, (-242, 8, 0), (16, 58, 36), bevel=4, band="POLY")            # stock front collar
    add_box(mb, (-292, -6, 0), (96, 74, 42), bevel=7, band="POLY")           # stock body
    add_box(mb, (-296, 34, 0), (88, 14, 34), bevel=4, band="POLY")           # cheek riser
    add_box(mb, (-346, -8, 0), (12, 86, 44), bevel=5, band="RUBBER")         # butt pad
    add_box(mb, (-240, -44, 0), (42, 10, 14), bevel=2, band="STEEL", rot=(0, 0, -12))  # adjust lever
    add_box(mb, (-322, -45, 0), (20, 4, 4.5), band="DARK")                   # sling loop (top)
    add_box(mb, (-322, -65, 0), (20, 4, 4.5), band="DARK")                   # sling loop (bottom)
    add_box(mb, (-331, -55, 0), (4, 24, 4.5), band="DARK")
    add_box(mb, (-313, -55, 0), (4, 24, 4.5), band="DARK")
    add_cyl(mb, (-262, 8, 18), (-262, 8, 25), 7, seg=12, band="STEEL", bevel=1.0)  # QD socket

    # ── pistol grip ──────────────────────────────────────────────────────────
    add_box(mb, (-46, -104, 0), (44, 118, 34), bevel=7, band="POLY", rot=(0, 0, -16))
    add_box(mb, (-52.5, -112, 0), (28, 84, 37.6), bevel=3, band="RUBBER", rot=(0, 0, -16))
    add_box(mb, (-63.1, -163.6, 0), (48, 10, 36), bevel=3, band="DARK", rot=(0, 0, -16))

    # ── sights (sight line at y = 66) ────────────────────────────────────────
    add_box(mb, (-14, 47, 0), (36, 12, 26), bevel=2, band="STEEL")           # rear base
    add_box(mb, (-14, 66, 9), (12, 26, 6), bevel=1.5, band="STEEL")          # rear ears
    add_box(mb, (-14, 66, -9), (12, 26, 6), bevel=1.5, band="STEEL")
    add_cyl(mb, (-21, 66, 0), (-15, 66, 0), 9, seg=14, band="STEEL", bevel=0.8)   # aperture disc
    add_cyl(mb, (-15.2, 66, 0), (-13.4, 66, 0), 4.2, seg=10, band="DARK")    # aperture hole
    add_cyl(mb, (-14, 52, 14), (-14, 52, 19), 5, seg=10, band="STEEL", bevel=0.8)  # windage knob
    add_box(mb, (406, 47, 0), (26, 12, 24), bevel=2, band="STEEL")           # front base
    add_box(mb, (406, 66, 10), (10, 26, 4), bevel=1.5, band="STEEL")         # front hood sides
    add_box(mb, (406, 66, -10), (10, 26, 4), bevel=1.5, band="STEEL")
    add_box(mb, (406, 79.5, 0), (10, 5, 24), bevel=1.5, band="STEEL")        # hood top
    add_box(mb, (406, 60, 0), (4, 18, 4), bevel=0.8, band="DARK")            # front post

    # ── front sling loop ─────────────────────────────────────────────────────
    add_box(mb, (400, 16, -26.5), (20, 4, 4.5), band="DARK")
    add_box(mb, (400, -4, -26.5), (20, 4, 4.5), band="DARK")
    add_box(mb, (410, 6, -26.5), (4, 24, 4.5), band="DARK")
    add_box(mb, (390, 6, -26.5), (4, 24, 4.5), band="DARK")

    # ── markings (decal quads, +Z side) ──────────────────────────────────────
    # main receiver plate: atlas pixels (0,449)-(176,499) on the right of the upper receiver
    add_quad_decal(mb, (-84, 3, 22.18), (-14, 3, 22.18), (-14, 23, 22.18), (-84, 23, 22.18),
                   ((0, 499), (176, 499), (176, 449), (0, 449)))
    # magazine well calibre mark: atlas pixels (258,450)-(286,461)
    add_quad_decal(mb, (113, -74, 23.18), (131, -74, 23.18), (131, -68.2, 23.18), (113, -68.2, 23.18),
                   ((258, 460), (286, 460), (286, 451), (258, 451)))
    return mb


# ── old low-poly stand-in ───────────────────────────────────────────────────────
def build_old_standin() -> MeshBuilder:
    """A 2002-style flat-shaded gun: boxes, straight magazine, no bevels, flat normals."""
    mb = MeshBuilder()
    g = "POLY"
    add_box(mb, (55, 2, 0), (290, 62, 42), band=g, crease=1.0)
    add_box(mb, (300, 4, 0), (170, 34, 40), band=g, crease=1.0)
    add_box(mb, (60, 38, 0), (200, 10, 14), band="STEEL", crease=1.0)
    add_cyl(mb, (200, 4, 0), (470, 4, 0), 7, seg=8, band="STEEL", crease=1.0)
    add_cyl(mb, (468, 4, 0), (492, 4, 0), 11, seg=8, band="STEEL", crease=1.0)
    add_box(mb, (122, -108, 0), (52, 150, 34), band=g, crease=1.0)
    add_box(mb, (-240, -10, 0), (310, 56, 34), band=g, crease=1.0)
    add_box(mb, (-40, -90, 0), (34, 100, 30), band=g, rot=(0, 0, -12), crease=1.0)
    add_box(mb, (420, 38, 0), (10, 30, 12), band="STEEL", crease=1.0)
    add_box(mb, (-30, 48, 0), (24, 16, 16), band="STEEL", crease=1.0)
    return mb


def make_old_atlas() -> bytes:
    """Flat two-tone atlas so the stand-in reads as an old untextured gun."""
    rgba = bytearray(TEX * TEX * 4)
    for y in range(TEX):
        col = (96, 103, 90) if y < TEX // 2 else (62, 64, 66)
        o = y * TEX * 4
        for x in range(TEX):
            rgba[o] = col[0]
            rgba[o + 1] = col[1]
            rgba[o + 2] = col[2]
            rgba[o + 3] = 255
            o += 4
    return bytes(rgba)


def mb_from_lma(model: dict) -> MeshBuilder:
    """Wrap a loaded LMA (e.g. a real old gun) for the software renderer."""
    mb = MeshBuilder()
    for mesh in model.get("meshes", []):
        for sub in mesh.get("submeshes", []):
            base = len(mb.verts)
            for v in sub["vertices"]:
                mb.verts.append(tuple(c * gl.MM_PER_UNIT for c in v["pos"]))
                mb.normals.append(tuple(v["normal"]))
                mb.uvs.append(tuple(v["uv"]))
            for i in sub["indices"]:
                mb.tris.append(base + i)
    return mb


# ── preview images ──────────────────────────────────────────────────────────────
SIDE_CAM = dict(pos=(84.0, -30.0, 1560.0), target=(78.0, -54.0, 0.0), fov=22.0)
FP_CAM = dict(pos=(-420.0, 152.0, 215.0), target=(150.0, -52.0, 0.0), fov=46.0)


def render_pair(new_mb, new_atlas, old_mb, old_atlas, side, W, H):
    c = SIDE_CAM if side else FP_CAM
    cam = rr.camera(c["pos"], c["target"], c["fov"], W, H)
    p_old = rr.render(old_mb, old_atlas, cam, W, H, ss=2, bg="flat")
    p_new = rr.render(new_mb, new_atlas, cam, W, H, ss=2, bg="flat")
    if side:
        view = "SIDE VIEW"
        rr.label(p_old, W, H, f"OLD LOW-POLY GUN - {old_mb.tri_count()} TRIS",
                 f"{view} - FLAT SHADING - BUILT-IN STAND-IN UNLESS --old-lma WAS USED")
        rr.label(p_new, W, H, f"ZENITH AR-9 - NEW ORIGINAL - {new_mb.tri_count()} TRIS",
                 f"{view} - BEVELED - SMOOTH NORMALS - ATLAS - {len(new_mb.verts)} VERTS")
    else:
        # short captions so the text fits the small first-person panel
        rr.label(p_old, W, H, f"OLD LOW-POLY GUN - {old_mb.tri_count()} TRIS",
                 "FP VIEW - FLAT SHADING - STAND-IN (SEE README)")
        rr.label(p_new, W, H, f"NEW ZENITH AR-9 - {new_mb.tri_count()} TRIS",
                 f"FP VIEW - BEVELED - SMOOTH NORMALS - {len(new_mb.verts)} VERTS")
    return rr.stack([p_old, p_new], W, H, gap=6)


# fixed 8-colour palette for the small first-person preview (median-cut turned the old
# olive stand-in orange when only 8 colours were allowed)
FP_PALETTE = [(23, 27, 33), (38, 43, 50), (62, 68, 74), (98, 104, 110),
              (150, 155, 159), (214, 132, 48), (100, 107, 92), (226, 229, 232)]


def save_png_fixed_palette(path, rgba, width, height, palette):
    """Indexed PNG with a fixed palette (nearest colour), zlib level 9."""
    import struct
    import zlib
    cache = {}
    idx = bytearray(width * height)
    for i in range(width * height):
        o = i * 4
        key = (rgba[o] >> 2, rgba[o + 1] >> 2, rgba[o + 2] >> 2)
        ci = cache.get(key)
        if ci is None:
            r, g, b = rgba[o], rgba[o + 1], rgba[o + 2]
            bd, ci = 1 << 30, 0
            for pi, (pr, pg, pb) in enumerate(palette):
                d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
                if d < bd:
                    bd, ci = d, pi
            cache[key] = ci
        idx[i] = ci
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw += idx[y * width:(y + 1) * width]

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    blob = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
            + chunk(b"PLTE", b"".join(bytes(c) for c in palette))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))
    Path(path).write_bytes(blob)
    return len(blob)


def main(argv):
    out = DEFAULT_OUT
    want_tga = "--tga" in argv
    no_images = "--no-images" in argv
    old_lma = None
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
    if "--old-lma" in argv:
        old_lma = Path(argv[argv.index("--old-lma") + 1])
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    new_mb = build_zenith()
    new_atlas = make_atlas()
    old_mb = build_old_standin()
    old_atlas = make_old_atlas()
    old_src = "built-in low-poly stand-in (2002-style boxes, flat shading)"
    if old_lma is not None:
        old_mb = mb_from_lma(sfc.read_model_bytes(old_lma.read_bytes()))
        old_atlas = new_atlas
        old_src = f"real model {old_lma.name}"

    model = to_lma(new_mb, GUN_ID, MUZZLE_MM, EJECT_MM)
    lma_path = out / f"sf_a_g_{GUN_ID}.lma"
    blob = write_lma_file(model, lma_path)
    back = sfc.read_model_bytes(blob)
    stats = sfc.model_stats(back)
    assert stats["triangles"] == new_mb.tri_count(), "written LMA changed the triangle count"

    tex_name = f"sf_a_g_{GUN_ID}"
    gl.save_texture_png(out / f"{tex_name}.png", new_atlas, TEX, TEX)
    if want_tga:
        save_tga(out / f"{tex_name}.tga", new_atlas, TEX, TEX)
    obj, glb = write_obj_glb(model, out, f"sf_a_g_{GUN_ID}", f"{tex_name}.png")

    lo, hi = new_mb.bounds()
    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "gun": "ZENITH AR-9", "id": GUN_ID, "original": True,
        "format": "LMA (Shared/SF/Lma.cpp), gun mesh only, template rig/hands/clips borrowed on import",
        "nodes": [n["name"] for n in model["nodes"]],
        "muzzle_node_mm": MUZZLE_MM, "eject_node_mm": EJECT_MM,
        "native_units_per_mm": round(1.0 / gl.MM_PER_UNIT, 6),
        "triangles": new_mb.tri_count(), "vertices": len(new_mb.verts),
        "lma": stats,
        "size_mm": [round(hi[0] - lo[0], 1), round(hi[1] - lo[1], 1), round(hi[2] - lo[2], 1)],
        "size_cm_in_game": [round((hi[i] - lo[i]) * gl.GUN_CM_PER_UNIT / gl.MM_PER_UNIT, 1) for i in range(3)],
        "bounds_mm": {"min": [round(x, 1) for x in lo], "max": [round(x, 1) for x in hi]},
        "texture": {"atlas_px": TEX, "bands": {k: list(v[:4]) for k, v in ATLAS.items()}},
        "old_gun": {"source": old_src, "triangles": old_mb.tri_count(), "vertices": len(old_mb.verts)},
        "files": {},
    }
    for p in [lma_path, out / f"{tex_name}.png", obj, out / f"{tex_name}.mtl", glb]:
        manifest["files"][p.name] = p.stat().st_size

    if not no_images:
        # small flat-background indexed PNGs: side 16 colours (median cut), first-person 8
        # fixed colours, so the previews stay small in git
        img, Ht = render_pair(new_mb, new_atlas, old_mb, old_atlas, True, 660, 190)
        gl.save_png_pal(out / "preview_side.png", img, 660, Ht, colors=16)
        manifest["files"]["preview_side.png"] = (out / "preview_side.png").stat().st_size
        img, Ht = render_pair(new_mb, new_atlas, old_mb, old_atlas, False, 460, 150)
        save_png_fixed_palette(out / "preview_firstperson.png", img, 460, Ht, FP_PALETTE)
        manifest["files"]["preview_firstperson.png"] = (out / "preview_firstperson.png").stat().st_size
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")

    print(f"ZENITH AR-9: {new_mb.tri_count()} tris, {len(new_mb.verts)} verts, "
          f"{manifest['size_mm'][0]} x {manifest['size_mm'][1]} x {manifest['size_mm'][2]} mm "
          f"({manifest['size_cm_in_game'][0]} cm long in game)")
    print(f"old gun ({old_src}): {old_mb.tri_count()} tris, {len(old_mb.verts)} verts")
    print(f"LMA: {len(blob)} bytes, {stats['triangles']} tris, nodes {[n['name'] for n in back['nodes']]}")
    for k, v in manifest["files"].items():
        print(f"  {k}: {v} bytes")
    print(f"output: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
