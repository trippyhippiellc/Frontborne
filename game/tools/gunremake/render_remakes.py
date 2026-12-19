#!/usr/bin/env python3
"""Renders the six Frontborne weapon remakes with the Dev Console's software renderer.

  py -3 game/tools/gunremake/render_remakes.py [--out DIR] [--previews DIR] [--only ak74]
        [--size 800x600] [--no-sheet]

Reads <out>/<id>/sf_a_g_<id>.lma and <out>/<id>/sf_a_g_<id>_hi.png (written by gen_remakes.py),
turns each LMA byte stream and its atlas PNG into a sfrender.RenderItem, and renders three views
per gun at 800 x 600 (or --size WxH) with game/devconsole/sfrender.py:

  <id>_side.png           right side profile (ejection port side), muzzle to the left
  <id>_three_quarter.png  front-right three-quarter view
  <id>_first_person.png   first-person aim view: the camera sits on the iron-sight line
                          (y = sight_y, z = 0) behind the gun and looks forward along it, so the
                          sight line runs through the exact screen centre
  all_six_sheet.png       3 x 2 contact sheet of the six side views (1200 x 600)

Previews are saved as small indexed-colour PNGs (96 colours) to stay lean in git.  These are
shape-and-texture evidence from a software rasteriser; they are not a capture of the D3D11
renderer or of a live match.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(HERE), str(GAME / "devconsole"), str(GAME / "tools" / "gunmodel")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gunlib as gl  # noqa: E402  (bitmap font + indexed PNG writer)
import sfcore as sfc  # noqa: E402
import sfrender as sr  # noqa: E402
from remake_guns import GUNS, GUNS_BY_ID  # noqa: E402
from remake_lib import MM_PER_UNIT  # noqa: E402

OUT = HERE / "out"
PREVIEWS = GAME / "docs" / "previews" / "remakes"
COLORS = 256
LIGHT = (-0.32, 0.72, 0.60)      # world-space key light, from above the camera side


def _text(rgba, W, H, x, y, text, scale, color):
    cx = x
    for ch in text:
        g = gl.FONT.get(ch, gl.FONT[" "])
        for ry in range(7):
            for rx in range(5):
                if g[ry][rx] == "#":
                    for dy in range(scale):
                        for dx in range(scale):
                            px, py = cx + rx * scale + dx, y + ry * scale + dy
                            if 0 <= px < W and 0 <= py < H:
                                o = (py * W + px) * 4
                                rgba[o], rgba[o + 1], rgba[o + 2] = color
        cx += 6 * scale


def _flip_h(rgba, W, H):
    """Mirror the rendered image left-right.  sfrender's camera basis is left-handed (right =
    up x forward), so the raw frame is a mirror image; flipping gives the normal right-handed
    view: the gun's right side from +Z with the muzzle on the right and decal text readable."""
    out = bytearray(W * H * 4)
    row = W * 4
    for y in range(H):
        r = rgba[y * row:(y + 1) * row]
        o = y * row
        for x in range(W):
            sx = (W - 1 - x) * 4
            out[o + x * 4:o + x * 4 + 4] = r[sx:sx + 4]
    return out


def caption(rgba, W, H, title, sub, accent=(214, 132, 48), title_scale=3, bar=None):
    """Top caption bar: accent tick, title and a small sub line (bitmap font: upper case only)."""
    bar = bar or (46 if sub else 30)
    for py in range(min(bar, H)):
        o = py * W * 4
        for px in range(W):
            a = 205 / 255.0
            rgba[o] = int(rgba[o] * (1 - a) + 10 * a)
            rgba[o + 1] = int(rgba[o + 1] * (1 - a) + 12 * a)
            rgba[o + 2] = int(rgba[o + 2] * (1 - a) + 15 * a)
            o += 4
    for py in range(min(bar, H)):
        o = py * W * 4
        for px in range(5):
            rgba[o + px * 4], rgba[o + px * 4 + 1], rgba[o + px * 4 + 2] = accent
    _text(rgba, W, H, 14, 8 if title_scale == 3 else 6, title.upper(), title_scale, (238, 240, 242))
    if sub:
        _text(rgba, W, H, 14, 34 if title_scale == 3 else 24, sub.upper(), 1, (176, 184, 192))


def _vnorm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def fit_view(lo, hi, direction, W, H, fov=22.0, pad_top=52.0, fill=0.92):
    """Camera on the line centre + direction * D (direction points from the gun to the eye),
    fitted to the 8 bounding-box corners so the gun fills the frame below the caption bar."""
    c = ((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5)
    d = _vnorm(direction)
    fwd = (-d[0], -d[1], -d[2])
    right = _vnorm(_cross(fwd, (0.0, 1.0, 0.0)))
    up = _cross(right, fwd)
    f = (H * 0.5) / math.tan(math.radians(fov) * 0.5)
    hw, hh = W * 0.5 * fill, (H - pad_top) * 0.5 * fill
    dist = 1.0
    for sx in (lo[0], hi[0]):
        for sy in (lo[1], hi[1]):
            for sz in (lo[2], hi[2]):
                p = (sx - c[0], sy - c[1], sz - c[2])
                z = _dot(p, d)
                dist = max(dist, abs(_dot(p, right)) * f / hw + z, abs(_dot(p, up)) * f / hh + z)
    shift = pad_top * 0.5 * (dist / f)      # move the view up so the gun sits below the caption
    eye = (c[0] + d[0] * dist + up[0] * shift, c[1] + d[1] * dist + up[1] * shift, c[2] + d[2] * dist + up[2] * shift)
    target = (c[0] + up[0] * shift, c[1] + up[1] * shift, c[2] + up[2] * shift)
    return eye, target, fov


def fit_side(lo, hi, W, H, fov=20.0, margin=1.06, pad_top=52.0):
    """Right side profile: camera on +Z, muzzle to the right after the hand-flip."""
    return fit_view(lo, hi, (0.0, 0.0, 1.0), W, H, fov=fov, pad_top=pad_top, fill=0.94 / margin)


def fit_three_quarter(lo, hi, W, H, fov=22.0, pad_top=52.0):
    """Front-right three-quarter view (camera at +X, +Y, +Z)."""
    return fit_view(lo, hi, (0.50, 0.30, 0.81), W, H, fov=fov, pad_top=pad_top, fill=0.90)


def first_person(lo, hi, sight_y_mm, fov=52.0):
    """Camera on the sight line behind the gun, looking forward along it (sight line centred)."""
    y = sight_y_mm / MM_PER_UNIT
    eye = (lo[0] - 48.0, y, 0.0)
    target = (hi[0], y, 0.0)
    return eye, target, fov


def render_gun(gid, out_dir, previews, size=(800, 600)):
    meta = GUNS_BY_ID[gid]
    W, H = size
    src = Path(out_dir) / gid
    lma = (src / f"sf_a_g_{gid}.lma").read_bytes()
    model = sfc.read_model_bytes(lma)
    stats = sfc.model_stats(model)
    textures = sr.TextureSet([src])
    layer = [l for m in model["materials"] for l in m.get("layers", [])][0]
    tex = textures.find(layer)
    if tex is None:
        raise SystemExit(f"{gid}: atlas {layer}.png not found in {src}")
    item = sr.RenderItem(model, textures)
    lo, hi = item.bounds_lo, item.bounds_hi
    sight_y = meta["sight_y"]
    previews = Path(previews)
    previews.mkdir(parents=True, exist_ok=True)
    accent = tuple(meta["accent"])
    sub_base = f"{stats['triangles']} TRIS - {stats['vertices']} VERTS - {meta['code']} - LMA {len(lma) // 1024} KiB"

    views = [
        ("side", "SIDE VIEW", fit_side(lo, hi, W, H)),
        ("three_quarter", "THREE-QUARTER VIEW", fit_three_quarter(lo, hi, W, H)),
        ("first_person", "FIRST-PERSON",
         first_person(lo, hi, sight_y, fov=56.0 if meta["length_mm"] > 300 else 42.0)),
    ]
    written = {}
    side_small = None
    for key, label, (eye, target, fov) in views:
        w, h, rgba, info = sr.render_scene([item], width=W, height=H, eye=eye, target=target,
                                           fov_deg=fov, light=LIGHT, ambient=0.50, diffuse=0.72,
                                           rim=0.12, supersample=1)
        rgba = _flip_h(rgba, w, h)
        sub = sub_base if key != "first_person" else \
            f"SIGHT LINE AT SCREEN CENTRE (Y {sight_y:.0f} MM) - " + sub_base
        caption(rgba, w, h, f"{meta['name']} - {label}", sub, accent)
        if key == "first_person":
            _crosshair(rgba, w, h, accent)
        path = previews / f"{gid}_{key}.png"
        gl.save_png_pal(path, rgba, w, h, colors=COLORS)
        written[key] = {"file": path.name, "bytes": path.stat().st_size, "eye": [round(c, 2) for c in eye],
                        "target": [round(c, 2) for c in target], "fov": fov, "tris_drawn": info["triangles_drawn"]}
        print(f"  {gid} {key:<14} {w}x{h}  {path.stat().st_size / 1024:.0f} KiB  drawn {info['triangles_drawn']}")
        if key == "side":
            # small clean thumbnail for the contact sheet (own short caption, no clipping)
            tw, th = W // 2, H // 2
            te, tt, tf = fit_side(lo, hi, tw, th)
            _, _, trgba, _ = sr.render_scene([item], width=tw, height=th, eye=te, target=tt, fov_deg=tf,
                                             light=LIGHT, ambient=0.50, diffuse=0.72, rim=0.12, supersample=1)
            trgba = _flip_h(trgba, tw, th)
            caption(trgba, tw, th, f"{meta['name']} - {stats['triangles']} TRIS",
                    f"{meta['code']} - {meta['length_mm']:.0f} MM - {meta['sight_y']:.0f} MM SIGHT LINE", accent,
                    title_scale=2, bar=38)
            side_small = (bytes(trgba), tw, th)
    return written, side_small


def _crosshair(rgba, W, H, accent, arm=18, gap=6):
    """Small centre marker (screen centre = sight line) on the first-person preview only."""
    cx, cy = W // 2, H // 2
    for (x0, y0, x1, y1) in ((cx - arm, cy, cx - gap, cy), (cx + gap, cy, cx + arm, cy),
                             (cx, cy - arm, cx, cy - gap), (cx, cy + gap, cx, cy + arm)):
        n = max(abs(x1 - x0), abs(y1 - y0)) + 1
        for i in range(n):
            px = x0 + (i if x1 >= x0 else -i) if x1 != x0 else x0
            py = y0 + (i if y1 >= y0 else -i) if y1 != y0 else y0
            if 0 <= px < W and 0 <= py < H:
                o = (py * W + px) * 4
                rgba[o], rgba[o + 1], rgba[o + 2] = accent


def contact_sheet(cells, gap=6):
    """3 x 2 grid of (downsampled) side views -> 1200 x 600."""
    cols, rows = 3, 2
    cw, ch = cells[0][1], cells[0][2]
    W = cols * cw + (cols - 1) * gap
    H = rows * ch + (rows - 1) * gap
    out = bytearray(bytes((18, 20, 24, 255)) * (W * H))
    for i, (rgba, w, h) in enumerate(cells):
        r, c = divmod(i, cols)
        x0, y0 = c * (cw + gap), r * (ch + gap)
        for y in range(h):
            src = y * w * 4
            dst = ((y0 + y) * W + x0) * 4
            out[dst:dst + w * 4] = rgba[src:src + w * 4]
    return out, W, H


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT
    previews = Path(argv[argv.index("--previews") + 1]) if "--previews" in argv else PREVIEWS
    size = (800, 600)
    if "--size" in argv:
        w, h = argv[argv.index("--size") + 1].lower().split("x")
        size = (int(w), int(h))
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""
    ids = [s for s in only.split(",") if s] if only else [g["id"] for g in GUNS]
    cells = []
    for gid in ids:
        if gid not in GUNS_BY_ID:
            raise SystemExit(f"unknown gun {gid!r}; choose from {', '.join(GUNS_BY_ID)}")
        print(f"{gid}:")
        _, small = render_gun(gid, out, previews, size)
        if small:
            cells.append(small)
    if "--no-sheet" not in argv and len(ids) == len(GUNS) and size == (800, 600):
        rgba, W, H = contact_sheet(cells)
        path = Path(previews) / "all_six_sheet.png"
        gl.save_png_pal(path, rgba, W, H, colors=128)
        print(f"sheet: {W}x{H} {path.stat().st_size / 1024:.0f} KiB -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
