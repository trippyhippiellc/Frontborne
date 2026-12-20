"""Studio renderer for the Frontborne weapon remake previews (Python standard library only).

This is a purpose-built software rasteriser, separate from `game/devconsole/sfrender.py`:
it has a right-handed camera, two lights plus a rim light, per-pixel Blinn-Phong specular
highlights (metal/glass shine, polymer/wood stay matte), perspective-correct smooth normals
and 2x supersampling.  It reads the real LMA bytes and the generated 1024 atlas PNG.
"""
from __future__ import annotations

import math
from pathlib import Path

import gunlib as gl
from sfcore import read_model_bytes, png_encode
from sfrender import decode_png

from remake_lib import BAND_SPEC, BANDS, MM_PER_UNIT, vcross

SS_DEFAULT = 2

# camera-space studio lights (camera looks along +Z, +X right, +Y up)
LIGHTS = [
    ((-0.46, 0.66, -0.70), 0.86, (1.00, 0.985, 0.95)),   # warm key, upper-left front
    ((0.72, 0.18, -0.50), 0.30, (0.84, 0.91, 1.00)),     # cool fill, lower-right front
    ((0.15, 0.55, 0.82), 0.24, (0.88, 0.94, 1.00)),      # rim from behind/above
]


def _norm(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


# precompute light vectors, half vectors and diffuse factors
_LDIRS = [_norm(l[0]) for l in LIGHTS]
_HALF = [_norm(_add(d, (0.0, 0.0, -1.0))) for d in _LDIRS]
_LCOL = [l[2] for l in LIGHTS]
_LPOW = [l[1] for l in LIGHTS]


# ── text / captions / compose ───────────────────────────────────────────────────
def text(rgba, W, H, x, y, string, scale, color, shadow=True):
    cx = x
    for ch in string.upper():
        g = gl.FONT.get(ch, gl.FONT[" "])
        for ry in range(7):
            for rx in range(5):
                if g[ry][rx] == "#":
                    for dy in range(scale):
                        for dx in range(scale):
                            px, py = cx + rx * scale + dx, y + ry * scale + dy
                            if shadow and 0 <= px + 1 < W and 0 <= py + 1 < H:
                                o = ((py + 1) * W + px + 1) * 4
                                rgba[o] //= 4; rgba[o + 1] //= 4; rgba[o + 2] //= 4
                            if 0 <= px < W and 0 <= py < H:
                                o = (py * W + px) * 4
                                rgba[o], rgba[o + 1], rgba[o + 2] = color
        cx += 6 * scale
    return cx - x


def text_w(string, scale):
    return len(string) * 6 * scale - scale


def caption(rgba, W, H, title, sub, accent=(214, 132, 48), bar=64, title_scale=3):
    for py in range(min(bar, H)):
        a = 0.84
        o = py * W * 4
        for px in range(W):
            rgba[o] = int(rgba[o] * (1 - a) + 9 * a)
            rgba[o + 1] = int(rgba[o + 1] * (1 - a) + 11 * a)
            rgba[o + 2] = int(rgba[o + 2] * (1 - a) + 15 * a)
            o += 4
    for py in range(min(bar, H)):
        o = py * W * 4
        for px in range(6):
            rgba[o + px * 4], rgba[o + px * 4 + 1], rgba[o + px * 4 + 2] = accent
    ty = max(5, (bar - (7 * title_scale + 16)) // 2)
    text(rgba, W, H, 18, ty, title, title_scale, (238, 241, 244))
    if sub:
        text(rgba, W, H, 18, ty + 7 * title_scale + 9, sub, 1, (176, 185, 194))


def crosshair(rgba, W, H, accent, arm=22, gap=7):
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
    # small centre dot
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            px, py = cx + dx, cy + dy
            if 0 <= px < W and 0 <= py < H:
                o = (py * W + px) * 4
                rgba[o], rgba[o + 1], rgba[o + 2] = (250, 250, 250)


def hstack(images, gap=8, bg=(15, 17, 21)):
    hs = max(im[1] for im in images)
    ws = sum(im[0] for im in images) + gap * (len(images) - 1)
    out = bytearray(bytes((bg[0], bg[1], bg[2], 255)) * (ws * hs))
    x0 = 0
    for (w, h, rgba) in images:
        for y in range(h):
            src = rgba[y * w * 4:(y + 1) * w * 4]
            dst = (y * ws + x0) * 4
            out[dst:dst + w * 4] = src
        x0 += w + gap
    return ws, hs, out


def grid(cells, cols, gap=8, bg=(15, 17, 21)):
    cw, ch = cells[0][0], cells[0][1]
    rows = (len(cells) + cols - 1) // cols
    W = cols * cw + (cols - 1) * gap
    H = rows * ch + (rows - 1) * gap
    out = bytearray(bytes((bg[0], bg[1], bg[2], 255)) * (W * H))
    for i, (w, h, rgba) in enumerate(cells):
        r, c = divmod(i, cols)
        x0, y0 = c * (cw + gap), r * (ch + gap)
        for y in range(h):
            src = rgba[y * w * 4:(y + 1) * w * 4]
            dst = ((y0 + y) * W + x0) * 4
            out[dst:dst + w * 4] = src
    return out, W, H


# ── scene data ──────────────────────────────────────────────────────────────────
class Atlas:
    def __init__(self, path):
        data = Path(path).read_bytes()
        w, h, rgba = decode_png(data)
        self.w, self.h, self.rgba = w, h, rgba
        # specular strength by atlas row (bands are horizontal strips)
        self.spec_rows = [0.2] * h
        for band, (x0, y0, x1, y1, _tile) in BANDS.items():
            sp = BAND_SPEC[band]
            for y in range(max(0, y0), min(h, y1)):
                self.spec_rows[y] = sp


class Scene:
    """Flattened triangles for the rasteriser.

    Each triangle: (pa, pb, pc, uva, uvb, uvc, na, nb, nc, flat, badge)
    badge 0 = textured atlas, badge 1 = flat old-gun colour.
    """

    def __init__(self):
        self.tris = []
        self.lo = [1e9, 1e9, 1e9]
        self.hi = [-1e9, -1e9, -1e9]

    def add_tri(self, pa, pb, pc, uva, uvb, uvc, na, nb, nc, flat=None, tex=False):
        self.tris.append((pa, pb, pc, uva, uvb, uvc, na, nb, nc, flat, tex))
        for p in (pa, pb, pc):
            for k in range(3):
                if p[k] < self.lo[k]:
                    self.lo[k] = p[k]
                if p[k] > self.hi[k]:
                    self.hi[k] = p[k]

    def union(self, other):
        for k in range(3):
            self.lo[k] = min(self.lo[k], other.lo[k])
            self.hi[k] = max(self.hi[k], other.hi[k])


def load_scene(lma_path):
    model = read_model_bytes(Path(lma_path).read_bytes())
    sc = Scene()
    for mesh in model.get("meshes", []):
        for sub in mesh.get("submeshes", []):
            verts = sub.get("vertices", [])
            idx = sub.get("indices", [])
            for k in range(0, len(idx) - 2, 3):
                a, b, c = idx[k], idx[k + 1], idx[k + 2]
                va, vb, vc = verts[a], verts[b], verts[c]
                pa = tuple(c * MM_PER_UNIT for c in va["pos"])
                pb = tuple(c * MM_PER_UNIT for c in vb["pos"])
                pc = tuple(c * MM_PER_UNIT for c in vc["pos"])
                sc.add_tri(pa, pb, pc,
                           tuple(va["uv"]), tuple(vb["uv"]), tuple(vc["uv"]),
                           tuple(va["normal"]), tuple(vb["normal"]), tuple(vc["normal"]), tex=True)
    return sc, model


# ── old shipped-style low-poly stand-in ─────────────────────────────────────────
def _box(scene, center, size, color, rot=(0.0, 0.0, 0.0)):
    hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
    c = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
         (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
    # simple rotation about Z
    cr, sr = math.cos(math.radians(rot[2])), math.sin(math.radians(rot[2]))
    pts = [(center[0] + x * cr - y * sr, center[1] + x * sr + y * cr, center[2] + z) for x, y, z in c]
    quads = [((0, 3, 2, 1), (0, 0, -1)), ((4, 5, 6, 7), (0, 0, 1)), ((0, 1, 5, 4), (0, -1, 0)),
             ((2, 3, 7, 6), (0, 1, 0)), ((0, 4, 7, 3), (-1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0))]
    for (ia, ib, ic, id_), n0 in quads:
        n = (n0[0] * cr - n0[1] * sr, n0[0] * sr + n0[1] * cr, n0[2])
        for tri in ((ia, ib, ic), (ia, ic, id_)):
            sc_p = [pts[i] for i in tri]
            scene.add_tri(sc_p[0], sc_p[1], sc_p[2], (0, 0), (0, 0), (0, 0), n, n, n, flat=color, tex=False)


def old_proxy(gid):
    """The low-poly stand-in shipped in gun_zenith previews (no real data pack here)."""
    sc = Scene()
    steel = (118, 122, 128)
    dark = (64, 68, 74)
    wood = (116, 68, 36)
    poly = (52, 56, 62)
    black = (30, 32, 36)
    if gid == "ak74":
        _box(sc, (-320, -38, 0), (190, 95, 34), wood)
        _box(sc, (-40, 4, 0), (310, 46, 40), steel)
        _box(sc, (-40, 29, 0), (290, 14, 36), steel)
        _box(sc, (235, -4, 0), (180, 48, 44), wood)
        _box(sc, (360, 38, 0), (170, 16, 22), steel)
        _box(sc, (320, 0, 0), (260, 17, 17), dark)
        _box(sc, (487, 0, 0), (46, 25, 25), dark)
        _box(sc, (-92, -84, 0), (38, 100, 30), wood, rot=(0, 0, -12))
        _box(sc, (112, -112, 0), (58, 150, 26), dark, rot=(0, 0, 8))
        _box(sc, (456, 30, 0), (18, 62, 18), steel)
    elif gid == "m4a1":
        _box(sc, (-360, -10, 0), (125, 78, 38), poly)
        _box(sc, (-245, 8, 0), (100, 30, 26), dark)
        _box(sc, (0, 10, 0), (230, 50, 40), steel)
        _box(sc, (250, 2, 0), (210, 48, 42), dark)
        _box(sc, (370, 4, 0), (190, 18, 18), steel)
        _box(sc, (330, 2, 0), (70, 14, 14), steel)
        _box(sc, (409, 0, 0), (30, 26, 24), dark)
        _box(sc, (66, -102, 0), (58, 146, 26), poly, rot=(0, 0, 8))
        _box(sc, (-104, -92, 0), (38, 104, 30), poly, rot=(0, 0, -16))
        _box(sc, (384, 42, 0), (20, 56, 22), steel)
    elif gid == "mp5":
        _box(sc, (-250, 8, 0), (150, 12, 8), steel)
        _box(sc, (-250, -24, 0), (150, 12, 8), steel)
        _box(sc, (-326, 0, 0), (15, 94, 40), dark)
        _box(sc, (-20, 6, 0), (260, 52, 40), steel)
        _box(sc, (200, -4, 0), (165, 48, 48), poly)
        _box(sc, (290, 30, 0), (170, 13, 13), steel)
        _box(sc, (335, 0, 0), (160, 17, 17), dark)
        _box(sc, (330, 44, 0), (24, 44, 20), steel)
        _box(sc, (25, -116, 0), (36, 150, 26), dark, rot=(0, 0, 4))
        _box(sc, (-108, -96, 0), (38, 104, 30), poly, rot=(0, 0, -14))
    elif gid == "awp":
        _box(sc, (-300, -20, 0), (500, 90, 40), poly)
        _box(sc, (-545, -22, 0), (24, 130, 42), black)
        _box(sc, (-5, 0, 0), (310, 42, 40), steel)
        _box(sc, (380, 0, 0), (470, 26, 26), dark)
        _box(sc, (574, 0, 0), (50, 28, 28), steel)
        _box(sc, (30, -72, 0), (96, 62, 46), dark)
        _box(sc, (-138, -94, 0), (40, 104, 32), poly, rot=(0, 0, -12))
        _box(sc, (55, 60, 0), (250, 30, 30), black)
        _box(sc, (180, 60, 0), (40, 44, 44), dark)
        _box(sc, (-70, 60, 0), (40, 40, 40), dark)
        _box(sc, (-64, -28, 34), (12, 12, 62), steel)
    elif gid == "m870":
        _box(sc, (-350, -34, 0), (210, 108, 38), wood)
        _box(sc, (-42, 2, 0), (270, 56, 40), steel)
        _box(sc, (300, 0, 0), (390, 23, 23), dark)
        _box(sc, (300, -30, 0), (350, 22, 22), steel)
        _box(sc, (265, -26, 0), (170, 50, 50), wood)
        _box(sc, (-66, -54, 0), (150, 10, 20), dark)
        _box(sc, (-105, 46, 0), (130, 16, 16), steel)
        _box(sc, (468, 30, 0), (16, 44, 18), steel)
        _box(sc, (485, -32, 0), (24, 28, 28), steel)
    else:  # glock23
        _box(sc, (0, 4, 0), (182, 26, 27), steel)
        _box(sc, (-22, -25, 0), (152, 24, 25), poly)
        _box(sc, (-55, -76, 0), (42, 86, 27), poly, rot=(0, 0, -15))
        _box(sc, (-70, -100, 0), (48, 9, 29), dark, rot=(0, 0, -15))
        _box(sc, (2, -44, 0), (58, 6, 20), poly)
        _box(sc, (30, -37, 0), (6, 24, 20), poly)
        _box(sc, (92, 0, 0), (10, 18, 20), dark)
        _box(sc, (-76, 20, 0), (12, 9, 22), steel)
        _box(sc, (82, 19, 0), (8, 8, 8), steel)
    return sc


# ── camera fitting ──────────────────────────────────────────────────────────────
def basis(eye, target):
    fwd = _norm(_sub(target, eye))
    right = _norm(_cross(fwd, (0.0, 1.0, 0.0)))
    up = _cross(right, fwd)
    return fwd, right, up


def fit_view(lo, hi, direction, W, H, fov=20.0, pad_top=74.0, fill=0.90, top_fill=0.88):
    """Fit lo..hi in the area below the caption bar, camera on centre + direction * D."""
    c = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
    d = _norm(direction)
    fwd = _mul(d, -1.0)
    right = _norm(_cross(fwd, (0.0, 1.0, 0.0)))
    up = _cross(right, fwd)
    # internal resolution is W*SS high; fov is vertical
    f = (H * 0.5) / math.tan(math.radians(fov) * 0.5)
    hw = W * 0.5 * fill
    hh = (H - pad_top) * 0.5 * top_fill
    dist = 1.0
    for sx in (lo[0], hi[0]):
        for sy in (lo[1], hi[1]):
            for sz in (lo[2], hi[2]):
                p = (sx - c[0], sy - c[1], sz - c[2])
                z = _dot(p, d)
                dist = max(dist, abs(_dot(p, right)) * f / hw + z, abs(_dot(p, up)) * f / hh + z)
    # shift the camera/target so the model is centred in the space below the caption
    shift = (pad_top * 0.5) * (dist / f)
    eye = (c[0] + d[0] * dist + up[0] * shift, c[1] + d[1] * dist + up[1] * shift, c[2] + d[2] * dist + up[2] * shift)
    target = (c[0] + up[0] * shift, c[1] + up[1] * shift, c[2] + up[2] * shift)
    return eye, target, fov


# ── rasteriser ──────────────────────────────────────────────────────────────────
def render(scene, atlas, W, H, eye, target, fov=22.0, ss=SS_DEFAULT, pad_top=74.0,
           bg_top=(35, 39, 47), bg_bottom=(13, 15, 19), near=4.0):
    w, h = W * ss, H * ss
    fwd, right, up = basis(eye, target)
    focal = (h * 0.5) / math.tan(math.radians(fov) * 0.5)
    cx, cy = w * 0.5, h * 0.5

    # camera space light data
    ldirs = [_norm((_dot(l[0], right), _dot(l[0], up), _dot(l[0], fwd))) for l in LIGHTS]

    # background studio gradient + soft floor glow
    img = bytearray(w * h * 4)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(bg_top[0] + (bg_bottom[0] - bg_top[0]) * t)
        g = int(bg_top[1] + (bg_bottom[1] - bg_top[1]) * t)
        b = int(bg_top[2] + (bg_bottom[2] - bg_top[2]) * t)
        img[y * w * 4:(y + 1) * w * 4] = bytes((r, g, b, 255)) * w
    zbuf = [1e30] * (w * h)
    tex = atlas
    tw, th, trgba = tex.w, tex.h, tex.rgba
    spec_rows = tex.spec_rows

    # transform vertices per triangle
    # light vectors and half-vectors in camera space
    lights = []
    for i, ld in enumerate(ldirs):
        half = _norm(_add(ld, (0.0, 0.0, -1.0)))
        lights.append((ld, half, _LPOW[i], _LCOL[i]))
    amb = 0.31
    drawn = 0
    for (pa, pb, pc, uva, uvb, uvc, na, nb, nc, flat, is_tex) in scene.tris:
        ca = (_dot(_sub(pa, eye), right), _dot(_sub(pa, eye), up), _dot(_sub(pa, eye), fwd))
        cb = (_dot(_sub(pb, eye), right), _dot(_sub(pb, eye), up), _dot(_sub(pb, eye), fwd))
        cc = (_dot(_sub(pc, eye), right), _dot(_sub(pc, eye), up), _dot(_sub(pc, eye), fwd))
        if ca[2] < near or cb[2] < near or cc[2] < near:
            continue
        # camera-space normals and backface cull
        nca = (_dot(na, right), _dot(na, up), _dot(na, fwd))
        ncb = (_dot(nb, right), _dot(nb, up), _dot(nb, fwd))
        ncc = (_dot(nc, right), _dot(nc, up), _dot(nc, fwd))
        fn = _cross(_sub(cb, ca), _sub(cc, ca))
        # camera basis is (right, up, forward) with determinant -1, so a camera-facing
        # triangle has positive camera-space cross z
        if fn[2] <= 0.0:
            continue
        ax, ay = cx + ca[0] * focal / ca[2], cy - ca[1] * focal / ca[2]
        bx, by = cx + cb[0] * focal / cb[2], cy - cb[1] * focal / cb[2]
        cxs, cys = cx + cc[0] * focal / cc[2], cy - cc[1] * focal / cc[2]
        minx = max(0, int(min(ax, bx, cxs)))
        maxx = min(w - 1, int(max(ax, bx, cxs)) + 1)
        miny = max(0, int(min(ay, by, cys)))
        maxy = min(h - 1, int(max(ay, by, cys)) + 1)
        if minx > maxx or miny > maxy:
            continue
        ia, ib, ic = 1.0 / ca[2], 1.0 / cb[2], 1.0 / cc[2]
        ua, va = uva; ub, vb = uvb; uc, vc = uvc
        ua_i, va_i = ua * ia, va * ia
        ub_i, vb_i = ub * ib, vb * ib
        uc_i, vc_i = uc * ic, vc * ic
        nax, nay, naz = nca[0] * ia, nca[1] * ia, nca[2] * ia
        nbx, nby, nbz = ncb[0] * ib, ncb[1] * ib, ncb[2] * ib
        ncx, ncy, ncz = ncc[0] * ic, ncc[1] * ic, ncc[2] * ic
        ex0, ey0 = cxs - bx, cys - by
        ex1, ey1 = ax - cxs, ay - cys
        ex2, ey2 = bx - ax, by - ay
        area = (ax - bx) * ey0 - (ay - by) * ex0
        if abs(area) < 1e-9:
            continue
        inv_area = 1.0 / area
        sign = 1 if area > 0 else -1
        fr, fg, fb = (flat if flat is not None else (90, 94, 100))
        for py in range(miny, maxy + 1):
            sy = py + 0.5
            w0 = (minx + 0.5 - bx) * ey0 - (sy - by) * ex0
            w1 = (minx + 0.5 - cxs) * ey1 - (sy - cys) * ex1
            w2 = (minx + 0.5 - ax) * ey2 - (sy - ay) * ex2
            row = py * w
            for px in range(minx, maxx + 1):
                if (w0 * sign >= 0 and w1 * sign >= 0 and w2 * sign >= 0):
                    b0 = w0 * inv_area; b1 = w1 * inv_area; b2 = w2 * inv_area
                    invz = b0 * ia + b1 * ib + b2 * ic
                    z = 1.0 / invz
                    pi = row + px
                    if z < zbuf[pi]:
                        zbuf[pi] = z
                        # interpolated camera-space normal
                        nx = (b0 * nax + b1 * nbx + b2 * ncx) * z
                        ny = (b0 * nay + b1 * nby + b2 * ncy) * z
                        nz = (b0 * naz + b1 * nbz + b2 * ncz) * z
                        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                        nx /= ln; ny /= ln; nz /= ln
                        if is_tex:
                            uu = (b0 * ua_i + b1 * ub_i + b2 * uc_i) * z
                            vv = (b0 * va_i + b1 * vb_i + b2 * vc_i) * z
                            uu -= math.floor(uu)
                            vv -= math.floor(vv)
                            tx = int(uu * tw) % tw
                            ty = int(vv * th) % th
                            if ty < 0:
                                ty += th
                            to = (ty * tw + tx) * 4
                            tr = trgba[to]; tg = trgba[to + 1]; tb = trgba[to + 2]
                            sp = spec_rows[ty]
                        else:
                            tr, tg, tb = fr, fg, fb
                            sp = 0.06
                        # three-light studio model
                        lr = amb; lg = amb; lb = amb
                        sr = sg = sb = 0.0
                        for li in range(3):
                            ld, half, pw, col = lights[li]
                            nd = nx * ld[0] + ny * ld[1] + nz * ld[2]
                            if nd > 0.0:
                                lr += pw * col[0] * nd
                                lg += pw * col[1] * nd
                                lb += pw * col[2] * nd
                            nh = nx * half[0] + ny * half[1] + nz * half[2]
                            if nh > 0.0:
                                d2 = nh * nh
                                d4 = d2 * d2
                                d8 = d4 * d4
                                d16 = d8 * d8
                                d32 = d16 * d16
                                s = pw * d32
                                sr += s * col[0]; sg += s * col[1]; sb += s * col[2]
                        # subtle Fresnel-ish rim to separate dark edges from dark background
                        rim = 0.10 * (1.0 - abs(nz))
                        # material specular: metal/glass shine, polymer/wood stay matte
                        spk = sp * 170.0
                        # a little sky reflection on smooth metal
                        env = sp * 26.0 * (0.5 + 0.5 * ny)
                        rr = tr * (lr + rim) + sr * spk + env * 0.55
                        gg = tg * (lg + rim) + sg * spk + env * 0.72
                        bb = tb * (lb + rim) + sb * spk + env
                        o = pi * 4
                        img[o] = 255 if rr > 255 else int(rr)
                        img[o + 1] = 255 if gg > 255 else int(gg)
                        img[o + 2] = 255 if bb > 255 else int(bb)
                w0 += ey0; w1 += ey1; w2 += ey2
        drawn += 1

    if ss > 1:
        img, w, h = downsample(img, w, h, ss)
    # gentle vignette so the gun sits in the frame
    for y in range(h):
        for x in range(w):
            dx = (x - w * 0.5) / (w * 0.5)
            dy = (y - h * 0.5) / (h * 0.5)
            v = 1.0 - 0.16 * min(1.0, (dx * dx + dy * dy) * 0.55)
            o = (y * w + x) * 4
            img[o] = int(img[o] * v); img[o + 1] = int(img[o + 1] * v); img[o + 2] = int(img[o + 2] * v)
    return w, h, img, {"triangles_drawn": drawn}


def downsample(img, w, h, s):
    ow, oh = w // s, h // s
    out = bytearray(ow * oh * 4)
    n = s * s
    for y in range(oh):
        for x in range(ow):
            r = g = b = 0
            base = (y * s) * w * 4 + x * s * 4
            for dy in range(s):
                o = base + dy * w * 4
                for dx in range(s):
                    oo = o + dx * 4
                    r += img[oo]; g += img[oo + 1]; b += img[oo + 2]
            o = (y * ow + x) * 4
            out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n; out[o + 3] = 255
    return out, ow, oh
