#!/usr/bin/env python3
"""Model-aware M4A1 atlas painter.

Reads the actual M4A1 mesh (OBJ or LMA), rasterises its real UV layout, and paints the
diffuse atlas in 3D space so the finish is continuous across UV seams:

  * each face gets its painted material from its part/material name (or an explicit map),
  * fine grain, brushed streaks, scratches and chips are 3D-noise driven, not pixel noise,
  * convex hard edges get worn-metal edge wear and concave edges get dark grime,
  * optional world-space decals (rollmarks, selector text, magazine stamps) are projected
    through the model's UVs from original stencil art,
  * unused gutter pixels are dilated from the island edges (mip-safe).

The engine only samples a diffuse texture (world.hlsl ps_model, t0), so the result is
one opaque DXT1 DDS with full mips plus an authoring PNG. No normal/roughness/metallic
map is written because the renderer cannot bind them.

Usage:
  python bake_model_atlas.py --model path/to/model.lma --out ../assets/m4a1/textures \
      --layer sf_a_g_m4a1_hq [--material-map materials.json] [--decals decals.json]
  python bake_model_atlas.py --model path/to/model.obj --unit-mm 2.33 ...
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
GAME = HERE.parents[1]
DEV = GAME / "devconsole"
if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))

import m4lib as M  # noqa: E402
from m4lib import (BANDS, MATERIALS, MARKINGS, TEX, classify_material, encode_dds_bc1,  # noqa: E402
                   fbm3, mix, save_png, smoothstep, value_noise3)


# ── loaders ────────────────────────────────────────────────────────────────────
def load_obj(path: Path, unit_mm: float, flip_v: bool = True):
    """Minimal OBJ reader returning triangles in the bake-mesh form."""
    verts, uvs = [], []
    objects = [""]
    cur_obj, cur_mat = "", ""
    tris_pos, tris_uv, tris_name, tris_obj = [], [], [], []
    for raw in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        tag = parts[0]
        if tag == "v" and len(parts) >= 4:
            verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif tag == "vt" and len(parts) >= 3:
            u, v = float(parts[1]), float(parts[2])
            uvs.append((u, 1.0 - v if flip_v else v))
        elif tag in ("o", "g"):
            cur_obj = " ".join(parts[1:])
        elif tag == "usemtl":
            cur_mat = " ".join(parts[1:])
        elif tag == "f":
            corners = []
            for tok in parts[1:]:
                bits = tok.split("/")
                vi = int(bits[0])
                vi = vi - 1 if vi > 0 else len(verts) + vi
                if len(bits) > 1 and bits[1]:
                    ti = int(bits[1])
                    ti = ti - 1 if ti > 0 else len(uvs) + ti
                else:
                    ti = -1
                corners.append((vi, ti))
            if len(corners) < 3:
                continue
            for k in range(1, len(corners) - 1):
                tri = [corners[0], corners[k], corners[k + 1]]
                tris_pos.append([tuple(c * unit_mm for c in verts[vi]) for vi, _ in tri])
                if all(ti >= 0 for _, ti in tri):
                    tris_uv.append([uvs[ti] for _, ti in tri])
                else:
                    tris_uv.append([(0.0, 0.0), (0.0, 0.0), (0.0, 0.0)])
                tris_name.append(cur_mat or cur_obj or "unknown")
                tris_obj.append(cur_obj or "unknown")
    return {
        "tris_pos": np.asarray(tris_pos, dtype=np.float32),
        "tris_uv": np.asarray(tris_uv, dtype=np.float32),
        "tris_name": tris_name,
        "tris_obj": tris_obj,
    }


def load_lma(path: Path, unit_mm: float):
    """LMA/FXA via the Dev Console reader (same chunk layout as Shared/SF/Lma.cpp)."""
    import sfcore as sfc
    m = sfc.read_model(path)
    tris_pos, tris_uv, tris_name, tris_obj = [], [], [], []
    nodes = m.get("nodes", [])
    mats = m.get("materials", [])
    for mi, mesh in enumerate(m.get("meshes", [])):
        node_name = ""
        if isinstance(mesh.get("node"), int) and mesh["node"] < len(nodes):
            node_name = nodes[mesh["node"]].get("name", "")
        for si, sub in enumerate(mesh.get("submeshes", [])):
            mat = mats[sub.get("material", 0)] if sub.get("material", 0) < len(mats) else {}
            mname = str(mat.get("name", ""))
            layers = [str(x) for x in mat.get("layers", [])]
            name = " ".join([node_name] + ([mname] if mname else []) + layers).strip() or f"mesh{mi}"
            verts = sub["vertices"]
            idx = sub["indices"]
            for t in range(0, len(idx) - 2, 3):
                tri = [verts[idx[t]], verts[idx[t + 1]], verts[idx[t + 2]]]
                tris_pos.append([tuple(c * unit_mm for c in v["pos"]) for v in tri])
                tris_uv.append([tuple(v.get("uv", (0.0, 0.0))) for v in tri])
                tris_name.append(name)
                tris_obj.append(node_name or mname or f"mesh{mi}")
    return {
        "tris_pos": np.asarray(tris_pos, dtype=np.float32),
        "tris_uv": np.asarray(tris_uv, dtype=np.float32),
        "tris_name": tris_name,
        "tris_obj": tris_obj,
        "source_model": m,
    }


def tri_normals(pos):
    e1 = pos[:, 1] - pos[:, 0]
    e2 = pos[:, 2] - pos[:, 0]
    n = np.cross(e1, e2)
    l = np.linalg.norm(n, axis=1, keepdims=True)
    l[l < 1e-12] = 1.0
    return n / l


def uv_report(tris_uv):
    a = tris_uv[:, 1] - tris_uv[:, 0]
    b = tris_uv[:, 2] - tris_uv[:, 0]
    area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    return {
        "triangles": int(len(tris_uv)),
        "triangles_with_uv_area": int((area > 1e-12).sum()),
        "uv_bounds": [float(tris_uv[..., 0].min()), float(tris_uv[..., 1].min()),
                      float(tris_uv[..., 0].max()), float(tris_uv[..., 1].max())],
    }


# ── UV-space G-buffer ──────────────────────────────────────────────────────────
def rasterize_uv(tris_uv, size=TEX):
    face = np.full((size, size), -1, dtype=np.int32)
    bary = np.zeros((size, size, 3), dtype=np.float32)
    px = tris_uv * float(size) - 0.5  # pixel centres at integer + 0.5 in uv*size
    for ti in range(len(tris_uv)):
        p0, p1, p2 = px[ti, 0], px[ti, 1], px[ti, 2]
        minx = int(max(0, math.floor(min(p0[0], p1[0], p2[0])) - 1))
        maxx = int(min(size - 1, math.ceil(max(p0[0], p1[0], p2[0])) + 1))
        miny = int(max(0, math.floor(min(p0[1], p1[1], p2[1])) - 1))
        maxy = int(min(size - 1, math.ceil(max(p0[1], p1[1], p2[1])) + 1))
        if minx > maxx or miny > maxy:
            continue
        xs = np.arange(minx, maxx + 1, dtype=np.float32)[None, :]
        ys = np.arange(miny, maxy + 1, dtype=np.float32)[:, None]
        den = (p1[1] - p2[1]) * (p0[0] - p2[0]) + (p2[0] - p1[0]) * (p0[1] - p2[1])
        if abs(float(den)) < 1e-9:
            continue
        w0 = ((p1[1] - p2[1]) * (xs - p2[0]) + (p2[0] - p1[0]) * (ys - p2[1])) / den
        w1 = ((p2[1] - p0[1]) * (xs - p2[0]) + (p0[0] - p2[0]) * (ys - p2[1])) / den
        w2 = 1.0 - w0 - w1
        eps = -0.02
        inside = (w0 >= eps) & (w1 >= eps) & (w2 >= eps)
        if not inside.any():
            continue
        sub_face = face[miny:maxy + 1, minx:maxx + 1]
        sub_bary = bary[miny:maxy + 1, minx:maxx + 1]
        inside &= (sub_face == -1)  # first triangle wins at shared island borders
        sub_face[inside] = ti
        yy, xx = np.nonzero(inside)
        sub_bary[yy, xx, 0] = np.clip(w0[0, xx] if w0.shape[0] == 1 else w0[yy, xx], 0.0, 1.0)
        sub_bary[yy, xx, 1] = np.clip(w1[0, xx] if w1.shape[0] == 1 else w1[yy, xx], 0.0, 1.0)
        sub_bary[yy, xx, 2] = np.clip(1.0 - sub_bary[yy, xx, 0] - sub_bary[yy, xx, 1], 0.0, 1.0)
    return face, bary


def gaussian_blur(a, sigma):
    """Separable Gaussian on a 2D float array (reflect padding)."""
    rad = max(1, int(math.ceil(sigma * 3.0)))
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1, dtype=np.float32) / max(sigma, 1e-3)) ** 2)
    k /= k.sum()
    out = np.pad(a, ((0, 0), (rad, rad)), mode="edge")
    out = np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), 1, out)
    out = np.pad(out, ((rad, rad), (0, 0)), mode="edge")
    out = np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), 0, out)
    return out.astype(np.float32)


# ── edge masks (convex wear / concave grime) ───────────────────────────────────
def edge_masks(tris_pos, tris_uv, face_ids, size=TEX):
    """Draw the model's hard edges into UV space: convex edges -> wear, concave -> dirt."""
    n = len(tris_pos)
    normals = tri_normals(tris_pos)
    # weld by rounded position; key includes both endpoints so triangles sharing an edge meet
    lo = tris_pos.reshape(-1, 3).min(axis=0)
    span = float(np.max(tris_pos.reshape(-1, 3).max(axis=0) - lo)) or 1.0
    tol = 1e-4 * span
    q = np.round((tris_pos.reshape(-1, 3) - lo) / tol).astype(np.int64).reshape(n, 3, 3)
    # edge -> list of (tri, local_a, local_b, opposite)
    edges = {}
    for ti in range(n):
        for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            ka = tuple(q[ti, a]); kb = tuple(q[ti, b])
            key = (ka, kb) if ka <= kb else (kb, ka)
            edges.setdefault(key, []).append((ti, a, b, c))
    wear_raw = np.zeros((size, size), dtype=np.float32)
    dirt_raw = np.zeros((size, size), dtype=np.float32)
    px = tris_uv * float(size)

    def draw_edge(pa, pb, target, weight):
        if weight <= 0.01:
            return
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        length = math.hypot(dx, dy)
        if length < 1.0:
            return
        steps = max(2, int(length * 1.6))
        t = np.linspace(0.0, 1.0, steps, dtype=np.float32)[:, None]
        pts = pa[None, :] * (1.0 - t) + pb[None, :] * t
        xi = np.clip(np.floor(pts[:, 0]).astype(np.int32), 0, size - 1)
        yi = np.clip(np.floor(pts[:, 1]).astype(np.int32), 0, size - 1)
        np.maximum.at(target, (yi, xi), weight)

    for key, lst in edges.items():
        if len(lst) == 1:
            ti, a, b, _c = lst[0]
            draw_edge(px[ti, a], px[ti, b], wear_raw, 0.25)
            continue
        if len(lst) < 2:
            continue
        ti0, a0, b0, c0 = lst[0]
        for other in lst[1:]:
            ti1, a1, b1, c1 = other
            if ti1 == ti0:
                continue
            dotn = float(np.clip(np.dot(normals[ti0], normals[ti1]), -1.0, 1.0))
            ang = math.degrees(math.acos(dotn))
            if ang < 28.0:
                continue
            opp = tris_pos[ti1, c1]
            # convex if the neighbour's opposite vertex sits behind face ti0's plane
            convex = float(np.dot(normals[ti0], opp - tris_pos[ti0, a0])) < 0.0
            w = min(1.0, (ang - 25.0) / 55.0)
            # the UV endpoints for edge a0-b0 in triangle ti0
            draw_edge(px[ti0, a0], px[ti0, b0], wear_raw if convex else dirt_raw, 0.35 + 0.65 * w)
            # and the matching edge in the neighbour (it can sit on another UV island)
            draw_edge(px[ti1, a1], px[ti1, b1], wear_raw if convex else dirt_raw, 0.35 + 0.65 * w)
    wear = gaussian_blur(wear_raw, 1.7)
    dirt = gaussian_blur(dirt_raw, 2.4)
    return wear, dirt


# ── 3D material painter ────────────────────────────────────────────────────────
def paint_material_3d(name, q, seed=4401):
    """q: (N,3) model coordinates divided by 100 mm (longest axis first: x=length, y=up, z=across)."""
    n = q.shape[0]
    qx, qy, qz = q[:, 0], q[:, 1], q[:, 2]
    # anisotropic lattice: long along the barrel (x), fine across it
    low = fbm3(qx * 1.1, qy * 2.2, qz * 3.0, seed, 4)
    mid = fbm3(qx * 4.0, qy * 8.0, qz * 10.0, seed + 17, 3)
    fine = fbm3(qx * 18.0, qy * 36.0, qz * 40.0, seed + 31, 3)
    streak = value_noise3(qx * 0.9, qy * 27.0, qz * 29.0, seed + 43)
    streak2 = value_noise3(qx * 0.5, qy * 48.0, qz * 52.0, seed + 59)
    micro = value_noise3(qx * 62.0, qy * 110.0, qz * 115.0, seed + 71)

    if name == "anodized":
        base = np.array(MATERIALS["anodized"]["base"], dtype=np.float32)
        wear_col = np.array(MATERIALS["anodized"]["wear"], dtype=np.float32)
        lv = 1.0 + 0.18 * (low - 0.5) + 0.10 * (mid - 0.5) + 0.07 * (fine - 0.5) + 0.04 * (micro - 0.5)
        col = base[None, :] * lv[:, None]
        patina = smoothstep(0.52, 0.82, low)
        col = mix(col, np.array((64, 68, 75), dtype=np.float32), 0.20 * patina)
        sc = np.clip(streak - 0.81, 0.0, 1.0) * 2.3 + np.clip(streak2 - 0.86, 0.0, 1.0) * 2.6
        col = mix(col, wear_col, np.clip(sc * 0.52, 0.0, 0.58))
        chip = smoothstep(0.948, 0.992, micro)
        col = mix(col, np.array((172, 176, 181), dtype=np.float32), 0.62 * chip)
        dirt = smoothstep(0.64, 0.95, fbm3(qx * 7.0, qy * 9.0, qz * 12.0, seed + 83, 3))
        col = mix(col, np.array((25, 27, 30), dtype=np.float32), 0.22 * dirt)
        return col
    if name == "parkerized":
        base = np.array(MATERIALS["parkerized"]["base"], dtype=np.float32)
        lv = 1.0 + 0.18 * (low - 0.5) + 0.12 * (mid - 0.5) + 0.24 * (fine - 0.5) + 0.16 * (micro - 0.5)
        col = base[None, :] * lv[:, None]
        oil = smoothstep(0.48, 0.84, fbm3(qx * 2.0, qy * 4.0, qz * 5.0, seed + 61, 4))
        col = mix(col, np.array((42, 42, 40), dtype=np.float32), 0.32 * oil)
        col = mix(col, np.array((68, 66, 60), dtype=np.float32), 0.20 * (1.0 - oil))
        rubbed = smoothstep(0.56, 0.88, fbm3(qx * 5.0, qy * 9.0, qz * 11.0, seed + 73, 3))
        polish = np.clip(streak - 0.78, 0.0, 1.0) * 2.4
        pol = np.clip(0.42 * rubbed + 0.56 * polish, 0.0, 0.72)
        col = mix(col, np.array((132, 134, 132), dtype=np.float32), 0.62 * pol)
        chip = smoothstep(0.955, 0.992, micro)
        col = mix(col, np.array((160, 161, 158), dtype=np.float32), 0.58 * chip)
        return col
    if name == "polymer":
        base = np.array(MATERIALS["polymer"]["base"], dtype=np.float32)
        pebble = value_noise3(qx * 54.0, qy * 92.0, qz * 96.0, seed + 29) * 0.55 + fine * 0.45
        lv = 1.0 + 0.15 * (low - 0.5) + 0.09 * (mid - 0.5) + 0.24 * (pebble - 0.5) + 0.06 * (micro - 0.5)
        col = base[None, :] * lv[:, None]
        col = mix(col, np.array((43, 42, 39), dtype=np.float32), 0.20 * smoothstep(0.46, 0.86, low))
        rub = smoothstep(0.60, 0.90, fbm3(qx * 4.0, qy * 10.0, qz * 11.0, seed + 53, 3))
        scuff = np.clip(streak - 0.81, 0.0, 1.0) * 2.5
        wear = np.clip(0.24 * rub + 0.58 * scuff, 0.0, 0.52)
        col = mix(col, np.array(MATERIALS["polymer"]["wear"], dtype=np.float32), wear)
        dust = smoothstep(0.68, 0.96, fbm3(qx * 6.0, qy * 9.0, qz * 11.0, seed + 67, 3))
        col = mix(col, np.array((62, 60, 55), dtype=np.float32), 0.14 * dust)
        return col
    if name == "magazine":
        base = np.array(MATERIALS["magazine"]["base"], dtype=np.float32)
        lv = 1.0 + 0.16 * (low - 0.5) + 0.10 * (mid - 0.5) + 0.16 * (fine - 0.5) + 0.12 * (streak - 0.5)
        col = base[None, :] * lv[:, None]
        scuff = smoothstep(0.58, 0.88, fbm3(qx * 5.0, qy * 8.0, qz * 9.0, seed + 41, 3))
        scratch = np.clip(streak - 0.79, 0.0, 1.0) * 2.6 + np.clip(streak2 - 0.86, 0.0, 1.0) * 2.4
        wear = np.clip(0.40 * scuff + 0.58 * scratch, 0.0, 0.78)
        col = mix(col, np.array(MATERIALS["magazine"]["wear"], dtype=np.float32), wear)
        grime = smoothstep(0.62, 0.95, fbm3(qx * 6.0, qy * 9.0, qz * 11.0, seed + 53, 3))
        col = mix(col, np.array((36, 38, 40), dtype=np.float32), 0.26 * grime)
        return col
    if name == "rubber":
        base = np.array(MATERIALS["rubber"]["base"], dtype=np.float32)
        grit = 0.55 * value_noise3(qx * 60.0, qy * 100.0, qz * 104.0, seed + 19) + 0.45 * micro
        lv = 1.0 + 0.16 * (low - 0.5) + 0.38 * (grit - 0.5)
        col = base[None, :] * lv[:, None]
        dust = smoothstep(0.60, 0.94, fbm3(qx * 6.0, qy * 9.0, qz * 11.0, seed + 31, 3))
        col = mix(col, np.array((58, 57, 54), dtype=np.float32), 0.22 * dust)
        return col
    if name == "bare_steel":
        base = np.array(MATERIALS["bare_steel"]["base"], dtype=np.float32)
        lv = 1.0 + 0.12 * (low - 0.5) + 0.24 * (fine - 0.5) + 0.16 * (streak - 0.5)
        col = base[None, :] * lv[:, None]
        grime = smoothstep(0.58, 0.92, fbm3(qx * 6.0, qy * 9.0, qz * 11.0, seed + 29, 3))
        col = mix(col, np.array((54, 55, 56), dtype=np.float32), 0.34 * grime)
        bright = np.clip(streak - 0.70, 0.0, 1.0) * 2.4 + np.clip(streak2 - 0.80, 0.0, 1.0) * 2.0
        col = mix(col, np.array((206, 209, 213), dtype=np.float32), np.clip(bright * 0.68, 0.0, 0.85))
        return col
    # unknown -> anodized
    return paint_material_3d("anodized", q, seed)


# ── decal projection ───────────────────────────────────────────────────────────
def make_decal_image(box, dark_bg=False):
    """Draw one stencil box from m4lib.MARKINGS onto a transparent RGBA image."""
    from PIL import Image, ImageDraw  # decals are optional and dev-only; the plain bake needs no Pillow
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    white = (216, 214, 200, 255)
    dim = (180, 180, 172, 255)
    warm = (198, 188, 162, 255)
    red = (190, 46, 34, 255)

    def font(name, size):
        return M._font(name, size)

    def tracked(xy, text, f, fill, tracking=0):
        x, y = xy
        for ch in text:
            d.text((x, y), ch, font=f, fill=fill)
            x += f.getlength(ch) + tracking

    # Use the same layout rules as the band markings so the art stays consistent.
    if box == MARKINGS["rollmark"]:
        d.text((6, 2), "M4A1", font=font("Oswald.ttf", 50), fill=white)
        d.text((142, 4), "CAL. 5.56 MM", font=font("Oswald.ttf", 24), fill=white)
        d.text((144, 31), "CARBINE", font=font("ShareTechMono-Regular.ttf", 20), fill=dim)
        tracked((8, 57), "FRONTBORNE ARMORY  FB-M4A1-0042", font("ShareTechMono-Regular.ttf", 20), warm, 1)
        d.line((6, 53, w - 8, 53), fill=(92, 96, 101, 255), width=1)
    elif box == MARKINGS["property"]:
        tracked((6, 4), "PROPERTY OF FRONTBORNE ARMORY", font("Oswald.ttf", 22), white, 1)
        tracked((6, 28), "MOD. M4A1  /  5.56 NATO  /  SER. FB-0042", font("ShareTechMono-Regular.ttf", 19), dim)
        d.line((6, 54, w - 8, 54), fill=(92, 96, 101, 255), width=1)
    elif box == MARKINGS["selector"]:
        f = font("Oswald.ttf", 25)
        d.text((2, 8), "SAFE", font=f, fill=white)
        d.text((204, 8), "SEMI", font=f, fill=white)
        d.text((420, 8), "AUTO", font=f, fill=white)
        d.ellipse((92, 18, 104, 30), fill=white)
        d.ellipse((318, 18, 330, 30), fill=white)
        d.ellipse((528, 18, 540, 30), fill=red)
        d.text((2, 44), "S  /  1  /  F", font=font("ShareTechMono-Regular.ttf", 16), fill=dim)
        d.line((2, 40, w - 10, 40), fill=(92, 96, 101, 255), width=1)
    elif box == MARKINGS["magazine"]:
        d.text((8, 0), "5.56", font=font("Oswald.ttf", 44), fill=white)
        d.text((10, 60), "30 RD  FB-42", font=font("ShareTechMono-Regular.ttf", 19), fill=dim)
        for i in range(4):
            d.rectangle((w - 24, 12 + i * 16, w - 10, 20 + i * 16), fill=(142, 145, 150, 255))
    elif box == MARKINGS["caliber"]:
        d.text((6, 4), "5.56 NATO", font=font("Oswald.ttf", 36), fill=white)
        d.text((8, 40), "1:7 TWIST  MP", font=font("ShareTechMono-Regular.ttf", 17), fill=dim)
    elif box == MARKINGS["maker"]:
        tracked((8, 2), "FRONTBORNE", font("Oswald.ttf", 30), warm, 2)
        d.rectangle((6, 38, 250, 40), fill=warm)
        d.text((8, 45), "ARMORY  /  FIELD SERIES", font=font("ShareTechMono-Regular.ttf", 17), fill=dim)
    elif box == MARKINGS["serial"]:
        d.rectangle((4, 4, w - 6, h - 6), outline=(94, 98, 103, 255), width=2)
        d.text((14, 10), "SER. FB-M4A1-0042", font=font("ShareTechMono-Regular.ttf", 22), fill=white)
    elif box == MARKINGS["selector_red"]:
        d.text((6, 2), "FIRE", font=font("Oswald.ttf", 29), fill=red)
        d.line((6, 38, w - 12, 38), fill=red, width=2)
        d.text((6, 44), "AUTO  /  SEMI", font=font("ShareTechMono-Regular.ttf", 19), fill=dim)
    return np.asarray(img, dtype=np.float32) / 255.0


def apply_decals(rgb, g_pos, g_nrm, g_mat, decals, seed=4401):
    """Project list of decals: {name/box, origin, u_axis, v_axis, normal, size_scale?}.

    origin: 3D point at the bottom-left corner of the text (as seen from outside);
    u_axis/v_axis: 3D vectors spanning the decal (lengths in mm). The decal is seen from
    the +normal side; texels with the same material and matching normal are blended.
    """
    if not decals:
        return rgb
    valid = g_mat >= 0
    pos = g_pos
    for dec in decals:
        box = MARKINGS[dec["box"]] if "box" in dec else tuple(dec["rect"])
        art = make_decal_image(box)
        dh, dw = art.shape[:2]
        o = np.array(dec["origin"], dtype=np.float32)
        ua = np.array(dec["u_axis"], dtype=np.float32)
        va = np.array(dec["v_axis"], dtype=np.float32)
        n = np.array(dec["normal"], dtype=np.float32)
        n /= (np.linalg.norm(n) or 1.0)
        ua_len = float(np.linalg.norm(ua)); va_len = float(np.linalg.norm(va))
        if ua_len < 1e-6 or va_len < 1e-6:
            continue
        ud = ua / ua_len; vd = va / va_len
        rel = pos - o[None, None, :]
        u_c = np.einsum("ijk,k->ij", rel, ud) / ua_len
        v_c = np.einsum("ijk,k->ij", rel, vd) / va_len
        nd = np.einsum("ijk,k->ij", g_nrm, n)
        mats = dec.get("materials")
        mask = valid & (u_c >= 0.0) & (u_c <= 1.0) & (v_c >= 0.0) & (v_c <= 1.0) & (nd > 0.55)
        if mats:
            from m4lib import classify_material
            mm = np.zeros_like(mask)
            for mid, mname in enumerate(g_mat_names(g_mat)):
                if mname in mats:
                    mm |= valid & (g_mat == mid)
            mask &= mm
        yy, xx = np.nonzero(mask)
        if len(yy) == 0:
            continue
        tx = np.clip((u_c[yy, xx] * (dw - 1)).astype(np.int32), 0, dw - 1)
        ty = np.clip(((1.0 - v_c[yy, xx]) * (dh - 1)).astype(np.int32), 0, dh - 1)
        a = art[ty, tx, 3] * float(dec.get("opacity", 0.92))
        # distress the paint with world-space noise so the stamp looks worn, not pasted
        p = pos[yy, xx] / 100.0
        noise = value_noise3(p[:, 0] * 5.4, p[:, 1] * 21.0, p[:, 2] * 23.0, seed + 131)
        a = a * np.clip(0.62 + 0.75 * noise, 0.0, 1.0)
        a = a[:, None]
        rgb[yy, xx] = rgb[yy, xx] * (1.0 - a) + art[ty, tx, :3] * 255.0 * a
    return rgb


_GMAT_NAMES = []


def g_mat_names(g_mat):
    return _GMAT_NAMES


def bake(tris, mat_for_name, size=TEX, decals=None, seed=4401, log=print):
    """Paint a UV-aligned albedo atlas. `tris` is the dict from load_obj/load_lma."""
    global _GMAT_NAMES
    pos = tris["tris_pos"]
    uv = tris["tris_uv"]
    names = tris["tris_name"]
    rep = uv_report(uv)
    log(f"uv: {rep}")
    if rep["triangles_with_uv_area"] < rep["triangles"] * 0.98:
        raise SystemExit("model has no usable UVs; use the band atlas + uv_layout.py, or ask the geometry owner for UVs")
    centers = pos.mean(axis=1)
    lo = pos.reshape(-1, 3).min(axis=0)
    hi = pos.reshape(-1, 3).max(axis=0)
    ext = hi - lo
    axis_len = int(np.argmax(ext))
    # q coordinates: longest axis first (the barrel), units of 100 mm, centred
    c = (lo + hi) * 0.5
    order = [axis_len] + [a for a in range(3) if a != axis_len]
    scale_q = 100.0 / max(1.0, float(ext[axis_len]) / 8.41)  # 841 mm -> q spans 8.41
    q_tri = ((centers - c)[:, order]) * scale_q / 100.0

    # unique painted materials across triangles
    tri_mat_names = [mat_for_name(names[i], tris.get("tris_obj", [""] * len(names))[i], i) for i in range(len(names))]
    unique_mats = []
    for nm in tri_mat_names:
        if nm not in unique_mats:
            unique_mats.append(nm)
    _GMAT_NAMES = unique_mats
    tri_mat_id = np.array([unique_mats.index(nm) for nm in tri_mat_names], dtype=np.int32)
    log("materials:", {m: int((tri_mat_id == i).sum()) for i, m in enumerate(unique_mats)})

    face, bary = rasterize_uv(uv, size)
    valid = face >= 0
    log(f"rasterized UV coverage: {valid.mean() * 100:.1f}%")
    g_pos = np.zeros((size, size, 3), dtype=np.float32)
    g_nrm = np.zeros((size, size, 3), dtype=np.float32)
    g_mat = np.full((size, size), -1, dtype=np.int32)
    yy, xx = np.nonzero(valid)
    fi = face[yy, xx]
    b = bary[yy, xx]
    g_pos[yy, xx] = (pos[fi, 0] * b[:, 0:1] + pos[fi, 1] * b[:, 1:2] + pos[fi, 2] * b[:, 2:3])
    tn = tri_normals(pos)
    g_nrm[yy, xx] = tn[fi]
    g_mat[yy, xx] = tri_mat_id[fi]

    # edge masks
    wear_raw, dirt_raw = edge_masks(pos, uv, face, size)
    wear_m = wear_raw[yy, xx]
    dirt_m = dirt_raw[yy, xx]
    p = g_pos[yy, xx]
    q = ((p - c)[:, order]) * scale_q / 100.0
    pu = q[:, 0]
    # chipped, noisy edge wear and uneven grime
    breakup = fbm3(q[:, 0] * 4.0, q[:, 1] * 22.0, q[:, 2] * 24.0, seed + 211, 3)
    edge_wear = np.clip(wear_m * (1.35 + 2.0 * (breakup - 0.5)), 0.0, 1.0)
    edge_dirt = np.clip(dirt_m * (1.15 + 0.7 * (breakup - 0.5)), 0.0, 1.0)

    out = np.zeros((len(yy), 3), dtype=np.float32)
    wear_gain = {"anodized": 0.86, "parkerized": 0.66, "polymer": 0.58, "magazine": 0.84, "rubber": 0.34, "bare_steel": 0.42}
    dirt_gain = {"anodized": 0.62, "parkerized": 0.72, "polymer": 0.55, "magazine": 0.58, "rubber": 0.66, "bare_steel": 0.62}
    wear_target = {
        "anodized": (188, 192, 198), "parkerized": (156, 159, 160), "polymer": (96, 96, 92),
        "magazine": (198, 201, 205), "rubber": (72, 72, 69), "bare_steel": (224, 227, 231),
    }
    for mid, mname in enumerate(unique_mats):
        sel = tri_mat_id[fi] == mid
        if not sel.any():
            continue
        base = paint_material_3d(mname, q[sel], seed)
        # soot/grime in concave edges and undercuts
        dg = dirt_gain.get(mname, 0.6) * edge_dirt[sel]
        base = mix(base, np.array((25, 22, 19), dtype=np.float32), dg * 0.72)
        # worn paint / bare aluminium on convex hard edges
        wg = wear_gain.get(mname, 0.7) * edge_wear[sel] * (0.62 + 0.55 * breakup[sel])
        wg = np.clip(wg, 0.0, 0.92)
        base = mix(base, np.array(wear_target.get(mname, (180, 184, 190)), dtype=np.float32), wg)
        out[sel] = base

    atlas = np.zeros((size, size, 3), dtype=np.float32)
    atlas[yy, xx] = out
    if decals:
        full_pos = np.zeros((size, size, 3), dtype=np.float32)
        full_nrm = np.zeros((size, size, 3), dtype=np.float32)
        full_pos[yy, xx] = p
        full_nrm[yy, xx] = g_nrm[yy, xx]
        atlas = apply_decals(atlas, full_pos, full_nrm, g_mat, decals, seed)
    atlas = np.clip(atlas, 0, 255)

    # dilate painted islands into the gutter so mip filtering never pulls in black
    filled = valid.copy()
    rgb = atlas
    for _ in range(24):
        if filled.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros((size, size), dtype=np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh_rgb = np.roll(rgb, (dy, dx), axis=(0, 1))
            sh_f = np.roll(filled, (dy, dx), axis=(0, 1))
            acc += sh_rgb * sh_f[..., None]
            cnt += sh_f
        new = (~filled) & (cnt > 0)
        if not new.any():
            break
        rgb[new] = acc[new] / cnt[new][:, None]
        filled |= new
    # remaining empty area: neutral dark fill (never sampled by the mesh)
    rgb[~filled] = (22, 24, 27)
    return np.clip(rgb + 0.5, 0, 255).astype(np.uint8), {"materials": unique_mats, "uv": rep,
                                                          "coverage": float(valid.mean())}


def default_mat_for_name(name, obj, idx, explicit=None):
    if explicit:
        low = (name + " " + obj).lower()
        for key, val in explicit.items():
            if key.lower() in low:
                return val
    return classify_material((name + " " + obj).strip(), idx)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bake a UV-aligned M4A1 diffuse atlas from the real mesh.")
    ap.add_argument("--model", required=True, help=".obj or .lma/.fxa model")
    ap.add_argument("--out", default=str(GAME / "assets" / "m4a1" / "textures"))
    ap.add_argument("--layer", default="sf_a_g_m4a1_hq")
    ap.add_argument("--size", type=int, default=TEX)
    ap.add_argument("--unit-mm", type=float, default=2.33, help="model unit in millimetres (LMA weapons 2.33)")
    ap.add_argument("--material-map", help="JSON {substring: painted material name}")
    ap.add_argument("--decals", help="JSON list of decal projections")
    ap.add_argument("--seed", type=int, default=4401)
    args = ap.parse_args(argv)
    model_path = Path(args.model)
    explicit = json.loads(Path(args.material_map).read_text()) if args.material_map else None
    decals = json.loads(Path(args.decals).read_text()) if args.decals else None
    if model_path.suffix.lower() == ".obj":
        tris = load_obj(model_path, args.unit_mm)
    else:
        tris = load_lma(model_path, args.unit_mm)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    fn = lambda name, obj, idx: default_mat_for_name(name, obj, idx, explicit)
    rgb, info = bake(tris, fn, size=args.size, decals=decals, seed=args.seed)
    png = out / f"{args.layer}.png"
    dds = out / f"{args.layer}.dds"
    save_png(png, rgb)
    blob, nlev, lens = encode_dds_bc1(rgb)
    dds.write_bytes(blob)
    manifest = {
        "generator": "game/tools/m4a1_materials/bake_model_atlas.py",
        "source_model": str(model_path),
        "atlas_px": [args.size, args.size],
        "runtime_format": "DDS DXT1/BC1 opaque, full mip chain",
        "atlas_file": dds.name, "source_png": png.name,
        "mip_levels": nlev, "gpu_bytes": M.dds_memory_bytes(lens), "file_bytes": len(blob),
        "png_bytes": png.stat().st_size,
        "materials": info["materials"], "uv": info["uv"], "uv_coverage": round(info["coverage"], 4),
        "decals": [d.get("box", d.get("rect")) for d in (decals or [])],
        "engine_texture_support": {"diffuse_albedo": True, "normal_map": False, "roughness_map": False, "metallic_map": False},
    }
    (out / "m4a1_materials.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {png} ({png.stat().st_size} bytes)")
    print(f"wrote {dds} ({dds.stat().st_size} bytes, {nlev} mips, GPU {M.dds_memory_bytes(lens)} bytes)")


if __name__ == "__main__":
    main()
