"""Shared helpers for the Frontborne gun pack (gen_pack.py): class atlases, rail helper,
preview cameras, captions, size-limited RGBA preview PNGs and the contact sheet.

Standard library only. Geometry still comes from gunlib.py (MeshBuilder, add_box, add_cyl,
add_loft, add_quad_decal) and shading from render.py; this file only adds pack-level parts.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

import gunlib as gl
import render as rr
from gunlib import ATLAS, TEX, _vnoise, _h2, draw_text, text_width


# ── atlas ───────────────────────────────────────────────────────────────────────
DEFAULT_SPEC = dict(gl.BAND_SPEC)


def _clamp(v):
    return 0 if v < 0 else (255 if v > 255 else int(v))


def _mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _band_rgb(cfg, band, u, v):
    """Colour (r,g,b) 0..255 for band coordinates (u,v) in [0,1) using the gun's style."""
    if band == "POLY":
        style = cfg.get("style", "polymer")
        if style == "wood":
            g = _vnoise(u * 0.18, v, 48, 13)
            g2 = _vnoise(u * 0.6, v, 96, 29)
            ring = 0.5 + 0.5 * math.sin((u * 7.0 + v * 22.0 + g * 5.0) * math.pi)
            t = min(1.0, max(0.0, 0.30 + 0.45 * ring + 0.35 * (g - 0.5) + 0.18 * (g2 - 0.5)))
            base = _mix(cfg["poly_dark"], cfg["poly"], t)
            return _clamp(base[0]), _clamp(base[1]), _clamp(base[2])
        if style == "camo":
            n1 = _vnoise(u * 0.9, v * 2.2, 5, 61)
            n2 = _vnoise(u * 0.9, v * 2.2, 9, 83)
            n3 = _vnoise(u, v, 40, 17)
            if n1 > 0.60:
                base = cfg["camo_dark"]
            elif n2 > 0.56:
                base = cfg["camo_tan"]
            else:
                base = cfg["poly"]
            m = 0.90 + 0.16 * n3 + 0.08 * (n1 - 0.5)
            return _clamp(base[0] * m), _clamp(base[1] * m), _clamp(base[2] * m)
        n1 = _vnoise(u, v, 6, 11)
        n2 = _vnoise(u, v, 48, 23)
        speck = 1.0 if _h2(int(u * 512) % 512, int(v * 144) % 144, 7) < 0.012 else 0.0
        base = cfg["poly"]
        amt = cfg.get("poly_noise", 1.0)
        lv = 1.0 + (0.24 * (n1 - 0.5) + 0.14 * (n2 - 0.5) + 0.22 * speck) * amt
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
    spec_note = None  # noqa: F841
    if band == "STEEL":
        streak = _vnoise(u * 0.08, v, 72, 31)
        patch = _vnoise(u, v, 5, 47)
        wear = max(0.0, _vnoise(u, v, 9, 59) - 0.66) * 2.4
        base = cfg["steel"]
        lv = 1.0 + 0.12 * (streak - 0.5) + 0.16 * (patch - 0.5) + cfg.get("wear", 0.45) * wear
        # wear patches polish toward a brighter neutral grey
        base = _mix(base, (168, 172, 178), min(0.55, 0.42 * wear * cfg.get("wear", 0.6)))
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
    if band == "DARK":
        n = _vnoise(u, v, 24, 71)
        base = cfg["dark"]
        lv = 1.0 + 0.35 * (n - 0.5)
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
    if band == "RUBBER":
        n = _vnoise(u, v, 96, 83)
        base = cfg["rubber"]
        lv = 1.0 + 0.40 * (n - 0.5)
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
    if band == "ACCENT":
        n = _vnoise(u, v, 12, 97)
        base = cfg["accent"]
        lv = 1.0 + 0.18 * (n - 0.5)
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
    return 30, 33, 38


def make_atlas(cfg):
    """512x512 RGBA atlas with the same band layout as gunlib.make_atlas, but the colours,
    wear and markings follow cfg (one class-appropriate look per gun)."""
    rgba = bytearray(TEX * TEX * 4)
    spec_rgb = dict(DEFAULT_SPEC)
    spec_rgb.update(cfg.get("spec", {}))
    for band, (x0, y0, x1, y1, tile) in ATLAS.items():
        if tile <= 0:
            continue
        sp = int(max(0.0, min(1.0, spec_rgb[band])) * 255)
        for py in range(y0, y1):
            vv = (py - y0) / float(y1 - y0)
            o = (py * TEX + x0) * 4
            for px in range(x0, x1):
                u = (px - x0) / float(x1 - x0)
                r, g, b = _band_rgb(cfg, band, u, vv)
                if band == "STEEL":
                    wear = max(0.0, _vnoise(u, vv, 9, 59) - 0.66) * 2.4
                    spx = int(min(255, spec_rgb[band] * 255 + 26 * wear))
                else:
                    spx = sp
                rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = r, g, b, spx
                o += 4
    # DECAL band: dark plate with subtle grain so text stays readable
    x0, y0, x1, y1, _t = ATLAS["DECAL"]
    for py in range(y0, y1):
        o = (py * TEX + x0) * 4
        n = _vnoise(0.0, (py - y0) / float(y1 - y0), 6, 11)
        r, g, b = int(28 + 8 * n), int(31 + 8 * n), int(36 + 8 * n)
        sp = int(DEFAULT_SPEC["DECAL"] * 255)
        for _px in range(x0, x1):
            rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = r, g, b, sp
            o += 4
    white = (228, 231, 234)
    grey = (168, 175, 182)
    dim = (142, 148, 154)
    acc = cfg.get("accent", (214, 132, 48))
    acc = (min(255, int(acc[0]) + 40), min(255, int(acc[1]) + 40), min(255, int(acc[2]) + 40))
    # main markings plate: atlas pixels x 0..188, y 449..499 (188 x 50)
    draw_text(rgba, 8, 453, cfg["title"], 2, white)
    draw_text(rgba, 8, 474, cfg["maker"], 1, grey)
    draw_text(rgba, 8, 487, cfg["serial"], 1, dim)
    # accent chevron mark at x 196..232, y 452..492
    for i in range(14):
        for t in range(4):
            for px, py in ((198 + i, 462 + i + t), (229 - i, 462 + i + t)):
                if 0 <= px < TEX and 0 <= py < TEX:
                    o = (py * TEX + px) * 4
                    rgba[o], rgba[o + 1], rgba[o + 2] = acc
    # calibre mark: pixels x 256..320, y 452..461
    draw_text(rgba, 256, 452, cfg["calibre"], 1, white)
    return bytes(rgba)


# ── geometry helper: top picatinny rail ─────────────────────────────────────────
def add_rail(mb, x0, x1, y, width=22.0, base_h=7.0, tooth_h=5.0, pitch=11.3, band="STEEL",
             tooth_band=None, tooth_len=6.5, z=0.0):
    """Top rail: a base bar centred at (x_mid, y, z) with evenly spaced teeth on top."""
    cx = (x0 + x1) * 0.5
    gl.add_box(mb, (cx, y, z), (x1 - x0, base_h, width), bevel=1.0, band=band)
    tb = tooth_band or band
    ty = y + base_h * 0.5 + tooth_h * 0.5 - 0.6
    n = int((x1 - x0 - 4.0) // pitch)
    if n < 1:
        return
    span = (x1 - x0 - 4.0)
    start = x0 + 2.0 + (span - (n - 1) * pitch - tooth_len) * 0.5
    for i in range(n):
        gl.add_box(mb, (start + tooth_len * 0.5 + i * pitch, ty, z), (tooth_len, tooth_h, width - 2.0), band=tb)
    return ty + tooth_h * 0.5


# ── preview cameras and panels ──────────────────────────────────────────────────
def fit_side_cam(lo, hi, W, H, fov=23.0, pad_top=52, margin=1.05, elev=-0.045, yaw=0.045):
    cx, cy = (lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5
    half_w = (hi[0] - lo[0]) * 0.5 * margin
    half_h = (hi[1] - lo[1]) * 0.5 * margin + 14.0
    f = (H * 0.5) / math.tan(math.radians(fov) * 0.5)
    dist_w = half_w * f / ((W * 0.5) * 0.94)
    dist_h = half_h * f / (((H - pad_top) * 0.5) * 0.92)
    dist = max(dist_w, dist_h)
    # centre the gun in the area below the caption bar
    drop = pad_top * 0.5 * (dist / f)
    pos = (cx + yaw * dist, cy + elev * dist - drop, dist)
    return rr.camera(pos, (cx, cy - drop, 0.0), fov, W, H)


def fit_fp_cam(lo, hi, W, H, fov=44.0):
    """First-person-like angle: behind and above the stock, looking forward along the gun.
    Small guns (pistol) frame by their height so the camera does not sit inside the slide."""
    L = hi[0] - lo[0]
    sy = hi[1] - lo[1]
    scale = L if L >= 320.0 else sy * 2.5
    cx = (lo[0] + hi[0]) * 0.5
    cy = (lo[1] + hi[1]) * 0.5
    pos = (lo[0] - 0.10 * scale, cy + 0.34 * scale, 0.34 * scale)
    target = (cx + 0.12 * scale, lo[1] + 0.46 * sy, 0.0)
    return rr.camera(pos, target, fov, W, H)


def caption(img, W, H, title, sub="", accent=(214, 132, 48)):
    """Top caption bar: accent tick, large title (scale 3), small sub line (scale 1)."""
    h = 46 if sub else 30
    rr._rect(img, W, H, 0, 0, W, h, (10, 12, 15), 196)
    rr._rect(img, W, H, 0, 0, 5, h, accent)
    rr._text(img, W, H, 14, 8, title, 3, (238, 240, 242))
    if sub:
        rr._text(img, W, H, 14, 34, sub, 1, (172, 180, 188))


def render_panel(mb, atlas, cam, W, H, title, sub="", accent=(214, 132, 48), bg="glow"):
    img = rr.render(mb, atlas, cam, W, H, ss=2, bg=bg)
    caption(img, W, H, title, sub, accent)
    return img


# ── PNG writers that stay under a byte budget ───────────────────────────────────
def _tried_png(path, rgba, W, H, budget=68000):
    """Write `rgba` as PNG.  Full 8-bit RGBA first; only if it is over `budget` bytes,
    round channels (save_png_q 6/5/4 bits) and finally fall back to an indexed palette."""
    path = Path(path)
    gl.save_png(path, rgba, W, H)
    mode = "rgba8"
    if path.stat().st_size > budget:
        for bits in (7, 6, 5, 4):
            gl.save_png_q(path, rgba, W, H, bits=bits)
            mode = f"rgba{bits}bit"
            if path.stat().st_size <= budget:
                break
    if path.stat().st_size > budget:
        for colors in (256, 192, 128, 96, 64):
            gl.save_png_pal(path, rgba, W, H, colors=colors)
            mode = f"pal{colors}"
            if path.stat().st_size <= budget:
                break
    return path.stat().st_size, mode


def save_preview(path, rgba, W, H, budget=68000):
    return _tried_png(path, rgba, W, H, budget)


# ── contact sheet ───────────────────────────────────────────────────────────────
def contact_sheet(cells, cols, cw, ch, gap=6, border=(214, 132, 48)):
    """Lay out RGBA cells (each cw x ch) in a grid; returns (rgba, W, H)."""
    rows = (len(cells) + cols - 1) // cols
    W = cols * cw + (cols - 1) * gap
    H = rows * ch + (rows - 1) * gap
    out = bytearray(bytes((border[0], border[1], border[2], 255)) * (W * H))
    for i, cell in enumerate(cells):
        r, c = divmod(i, cols)
        x0 = c * (cw + gap)
        y0 = r * (ch + gap)
        for y in range(ch):
            src = y * cw * 4
            dst = ((y0 + y) * W + x0) * 4
            out[dst:dst + cw * 4] = cell[src:src + cw * 4]
    return bytes(out), W, H
