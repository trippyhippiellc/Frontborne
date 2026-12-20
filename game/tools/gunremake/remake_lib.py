"""Shared builder for the Frontborne weapon remakes (game/tools/gunremake).

Standard library only.  Units are millimetres at 2.33 mm per native unit (0.233 cm per
unit, the same as the shipped weapons).  X points forward along the barrel, Y is up and
Z is right of the shooter.  The bore axis is y = 0, z = 0.

The library builds rounded shapes instead of stacked cuboids:

  * add_loft_x()     rounded-rectangle or oval cross-sections lofted along X (receivers,
                     dust covers, handguards, slides, barrels, butt stocks)
  * add_extrude()    a drawn side-profile polygon extruded across Z with a rounded bevel
                     (stocks, chassis, receivers, trigger guards, slides, patches)
  * add_sweep_xy()   rounded cross-section swept along a curved path in X/Y (pistol grips,
                     curved box magazines, pump fore-ends, bolt handles)
  * add_tube_x()     tapered elliptical tubes along X (barrels, gas tubes, buffer tubes)
  * add_cyl()        arbitrary-axis rounded cylinders (pins, knobs, scope tubes)
  * add_rail()       proper flat-top Picatinny rail with a bevelled base and teeth

Every named part becomes one LMA mesh bound to node 0 (SF_B_root).  The atlas is a
1024 x 1024 opaque PNG with baked material detail (gunmetal, polymer, walnut, rubber,
glass, accent) and readable marking plates.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parents[1] / "devconsole"
GUNMODEL = HERE.parents[1] / "tools" / "gunmodel"
for _p in (str(DEV), str(GUNMODEL)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfcore as sfc  # noqa: E402
import gunlib as _gl  # noqa: E402  (bitmap font + PNG helpers only)

MM_PER_UNIT = 2.33
GUN_CM_PER_UNIT = 0.233
TEX = 1024

# Atlas bands: (x0, y0, x1, y1, tile_mm).  Only DECAL is addressed by exact pixels.
BANDS = {
    "POLY":   (0, 0, 1024, 200, 180.0),
    "STEEL":  (0, 200, 1024, 430, 150.0),
    "DARK":   (0, 430, 1024, 560, 120.0),
    "WOOD":   (0, 560, 1024, 700, 260.0),
    "RUBBER": (0, 700, 1024, 770, 90.0),
    "GLASS":  (0, 770, 1024, 810, 60.0),
    "ACCENT": (0, 810, 1024, 850, 70.0),
    "DECAL":  (0, 850, 1024, 1024, 0.0),
}
BAND_SPEC = {"POLY": 0.22, "STEEL": 0.78, "DARK": 0.36, "WOOD": 0.18, "RUBBER": 0.04,
             "GLASS": 0.95, "ACCENT": 0.55, "DECAL": 0.28}

# Marking boxes on the DECAL band: (px0, py0, px1, py1)
DECAL_MAIN = (8, 860, 432, 1008)
DECAL_CAL = (448, 858, 764, 930)
DECAL_TAG = (448, 950, 1012, 1016)
DECAL_SMALL = (780, 858, 1016, 932)


# ── vector helpers ──────────────────────────────────────────────────────────────
def vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def vmul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def vdot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def vcross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def vlen(a): return math.sqrt(vdot(a, a))


def vnorm(a):
    n = vlen(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-9 else (0.0, 0.0, 0.0)


def rotate(p, rx=0.0, ry=0.0, rz=0.0):
    x, y, z = p
    if rx:
        c, s = math.cos(math.radians(rx)), math.sin(math.radians(rx))
        y, z = y * c - z * s, y * s + z * c
    if ry:
        c, s = math.cos(math.radians(ry)), math.sin(math.radians(ry))
        x, z = x * c + z * s, -x * s + z * c
    if rz:
        c, s = math.cos(math.radians(rz)), math.sin(math.radians(rz))
        x, y = x * c - y * s, x * s + y * c
    return (x, y, z)


def _frac(v):
    return v - math.floor(v)


def _clamp(v):
    return 0 if v < 0 else (255 if v > 255 else int(v))


# ── mesh builder: named parts, crease normals, atlas UVs ────────────────────────
class MeshBuilder:
    """Collect triangles into named parts.  Every part becomes one LMA mesh."""

    def __init__(self):
        self.parts: dict[str, dict] = {}
        self.order: list[str] = []
        self.cur: dict | None = None
        self._faces: list = []
        self._crease = 35.0

    def use(self, name: str):
        if name not in self.parts:
            self.parts[name] = {"verts": [], "normals": [], "uvs": [], "tris": []}
            self.order.append(name)
        self.cur = self.parts[name]

    def begin(self, crease=35.0):
        self._faces = []
        self._crease = float(crease)

    def end(self):
        faces = self._faces
        self._faces = []
        if not faces:
            return
        part = self.cur
        if part is None:
            raise RuntimeError("MeshBuilder: geometry added before use(part)")
        cos_c = math.cos(math.radians(self._crease))
        by_pos: dict = {}
        for fi, f in enumerate(faces):
            for p in f[:3]:
                by_pos.setdefault((round(p[0], 3), round(p[1], 3), round(p[2], 3)), []).append(fi)
        welded: dict = {}
        verts, normals, uvs, tris = part["verts"], part["normals"], part["uvs"], part["tris"]
        for fi, (p0, p1, p2, n, area, u0, u1, u2) in enumerate(faces):
            for p, uv in ((p0, u0), (p1, u1), (p2, u2)):
                sx = sy = sz = 0.0
                for oj in by_pos[(round(p[0], 3), round(p[1], 3), round(p[2], 3))]:
                    on = faces[oj][3]
                    if vdot(n, on) >= cos_c:
                        w = faces[oj][4]
                        sx += on[0] * w
                        sy += on[1] * w
                        sz += on[2] * w
                nn = vnorm((sx, sy, sz)) if (sx or sy or sz) else n
                key = (round(p[0], 3), round(p[1], 3), round(p[2], 3),
                       round(nn[0], 3), round(nn[1], 3), round(nn[2], 3),
                       round(uv[0], 5), round(uv[1], 5))
                vi = welded.get(key)
                if vi is None:
                    vi = len(verts)
                    welded[key] = vi
                    verts.append(p)
                    normals.append(nn)
                    uvs.append(uv)
                tris.append(vi)

    def _proj(self, band, p, n):
        x0, y0, x1, y1, tile = BANDS[band]
        ax, ay, az = abs(n[0]), abs(n[1]), abs(n[2])
        if ax >= ay and ax >= az:
            a, b = p[2], p[1]
        elif ay >= az:
            a, b = p[0], p[2]
        else:
            a, b = p[0], p[1]
        bbox_h = (y1 - y0) * tile / float(x1 - x0)
        u = _frac(a / tile) if tile else 0.0
        v = _frac(b / bbox_h) if bbox_h else 0.0
        return ((x0 + (x1 - x0) * u) / TEX, (y0 + (y1 - y0) * v) / TEX)

    def face(self, p0, p1, p2, band="POLY", uvs=None, want=None):
        n = vcross(vsub(p1, p0), vsub(p2, p0))
        area = vlen(n)
        if area < 1e-7:
            return
        n = vmul(n, 1.0 / area)
        if want is not None and vdot(n, want) < 0.0:
            p1, p2, n = p2, p1, vmul(n, -1.0)
            if uvs is not None:
                uvs = (uvs[0], uvs[2], uvs[1])
        if uvs is None:
            uvs = (self._proj(band, p0, n), self._proj(band, p1, n), self._proj(band, p2, n))
        self._faces.append((p0, p1, p2, n, area * 0.5, uvs[0], uvs[1], uvs[2]))

    def quad(self, p0, p1, p2, p3, band="POLY", uvs=None, want=None):
        if uvs is None:
            self.face(p0, p1, p2, band, None, want)
            self.face(p0, p2, p3, band, None, want)
        else:
            self.face(p0, p1, p2, band, (uvs[0], uvs[1], uvs[2]), want)
            self.face(p0, p2, p3, band, (uvs[0], uvs[2], uvs[3]), want)

    def tri_count(self):
        return sum(len(p["tris"]) // 3 for p in self.parts.values())

    def part_tris(self):
        return {name: len(self.parts[name]["tris"]) // 3 for name in self.order}

    def bounds(self):
        xs, ys, zs = [], [], []
        for name in self.order:
            for v in self.parts[name]["verts"]:
                xs.append(v[0]); ys.append(v[1]); zs.append(v[2])
        if not xs:
            return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def bounds_of(self, name):
        part = self.parts.get(name)
        if not part or not part["verts"]:
            return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        xs = [v[0] for v in part["verts"]]
        ys = [v[1] for v in part["verts"]]
        zs = [v[2] for v in part["verts"]]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


# ── generic helpers ─────────────────────────────────────────────────────────────
def _box_tris(hx, hy, hz, b):
    if b <= 0.0:
        c = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
             (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
        quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (0, 4, 7, 3), (1, 2, 6, 5)]
        return [(c[a], c[b2], c[c2]) for q in quads for a, b2, c2 in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]
    b = min(b, hx, hy, hz)
    tris = []
    for axis, s in ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)):
        if axis == 0:
            x = s * hx
            q = [(x, -hy + b, -hz + b), (x, hy - b, -hz + b), (x, hy - b, hz - b), (x, -hy + b, hz - b)]
        elif axis == 1:
            y = s * hy
            q = [(-hx + b, y, -hz + b), (-hx + b, y, hz - b), (hx - b, y, hz - b), (hx - b, y, -hz + b)]
        else:
            z = s * hz
            q = [(-hx + b, -hy + b, z), (hx - b, -hy + b, z), (hx - b, hy - b, z), (-hx + b, hy - b, z)]
        tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    for sy in (-1, 1):
        for sz in (-1, 1):
            q = [(-hx + b, sy * hy, sz * (hz - b)), (hx - b, sy * hy, sz * (hz - b)),
                 (hx - b, sy * (hy - b), sz * hz), (-hx + b, sy * (hy - b), sz * hz)]
            tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    for sx in (-1, 1):
        for sz in (-1, 1):
            q = [(sx * hx, -hy + b, sz * (hz - b)), (sx * hx, hy - b, sz * (hz - b)),
                 (sx * (hx - b), hy - b, sz * hz), (sx * (hx - b), -hy + b, sz * hz)]
            tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    for sx in (-1, 1):
        for sy in (-1, 1):
            z0, z1 = -hz + b, hz - b
            q = [(sx * hx, sy * (hy - b), z0), (sx * (hx - b), sy * hy, z0),
                 (sx * (hx - b), sy * hy, z1), (sx * hx, sy * (hy - b), z1)]
            tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                tris.append(((sx * hx, sy * (hy - b), sz * (hz - b)),
                             (sx * (hx - b), sy * hy, sz * (hz - b)),
                             (sx * (hx - b), sy * (hy - b), sz * hz)))
    return tris


def _convex_center(tris):
    pts = {}
    for t in tris:
        for p in t:
            pts[(round(p[0], 3), round(p[1], 3), round(p[2], 3))] = p
    n = float(max(1, len(pts)))
    return (sum(p[0] for p in pts.values()) / n, sum(p[1] for p in pts.values()) / n,
            sum(p[2] for p in pts.values()) / n)


def _emit_convex(mb, tris, band):
    c = _convex_center(tris)
    for p0, p1, p2 in tris:
        mid = ((p0[0] + p1[0] + p2[0]) / 3.0, (p0[1] + p1[1] + p2[1]) / 3.0, (p0[2] + p1[2] + p2[2]) / 3.0)
        mb.face(p0, p1, p2, band, want=vsub(mid, c))


def add_box(mb, center, size, bevel=0.0, band="POLY", rot=(0.0, 0.0, 0.0), crease=35.0):
    """Bevelled box, used for small controls, rail teeth and pads."""
    mb.begin(crease)
    tris = _box_tris(size[0] * 0.5, size[1] * 0.5, size[2] * 0.5, bevel)
    out = [tuple(vadd(rotate(p, *rot), center) for p in t) for t in tris]
    _emit_convex(mb, out, band)
    mb.end()


# ── rounded cross-section contours ──────────────────────────────────────────────
def _rounded_rect(hy, hz, r, nc=5, cy=0.0, cz=0.0):
    """Closed contour of a rounded rectangle in (a, b).  a = 'height', b = 'width'."""
    r = max(0.4, min(r, hy, hz))
    out = []
    corners = [(cy - hy + r, cz + hz - r, -90.0),
               (cy + hy - r, cz + hz - r, 0.0),
               (cy + hy - r, cz - hz + r, 90.0),
               (cy - hy + r, cz - hz + r, 180.0)]
    for ca, cb, a0 in corners:
        for i in range(nc):
            a = math.radians(a0 + 90.0 * i / (nc - 1))
            out.append((ca + r * math.sin(a), cb + r * math.cos(a)))
    return out


def _inset_polygon(pts, d):
    """Move a CCW 2D polygon inward by d (average of adjacent edge normals)."""
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        e0 = (p1[0] - p0[0], p1[1] - p0[1])
        e1 = (p2[0] - p1[0], p2[1] - p1[1])
        l0 = math.hypot(*e0) or 1.0
        l1 = math.hypot(*e1) or 1.0
        n0 = (e0[1] / l0, -e0[0] / l0)
        n1 = (e1[1] / l1, -e1[0] / l1)
        nx, ny = n0[0] + n1[0], n0[1] + n1[1]
        ln = math.hypot(nx, ny) or 1.0
        nx, ny = nx / ln, ny / ln
        out.append((p1[0] - nx * d, p1[1] - ny * d))
    return out


def _poly_area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                     for i in range(len(pts)))


def _triangulate(pts):
    """Ear clipping for a simple polygon; returns index triples."""
    n = len(pts)
    if n < 3:
        return []
    idx = list(range(n))
    if _poly_area(pts) < 0:
        idx.reverse()
    tris = []
    guard = 0
    while len(idx) > 3 and guard < n * n + 20:
        guard += 1
        found = False
        for k in range(len(idx)):
            ia, ib, ic = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            ax, ay = pts[ia]; bx, by = pts[ib]; cx, cy = pts[ic]
            cross = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            if cross <= 1e-9:
                continue
            inside = False
            for j in idx:
                if j in (ia, ib, ic):
                    continue
                px, py = pts[j]
                d1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                d2 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
                d3 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
                if d1 >= -1e-9 and d2 >= -1e-9 and d3 >= -1e-9:
                    inside = True
                    break
            if inside:
                continue
            tris.append((ia, ib, ic))
            idx.pop(k)
            found = True
            break
        if not found:
            break
    if len(idx) == 3:
        tris.append((idx[0], idx[1], idx[2]))
    elif len(idx) > 3:
        # fall back to a fan; only hit by self-intersecting input
        tris += [(idx[0], idx[i], idx[i + 1]) for i in range(1, len(idx) - 1)]
    return tris


# ── main rounded primitives ─────────────────────────────────────────────────────
def _st6(s):
    if len(s) == 5:
        x, cy, hy, hz, r = s
        return (x, cy, 0.0, hy, hz, r)
    return s


def add_loft_x(mb, stations, band="POLY", nc=5, crease=38.0, caps=True):
    """Loft rounded-rectangle cross-sections along X.

    stations: (x, cy, cz, half_height, half_width, corner_radius); (x, cy, hy, hz, r)
    with cz = 0 is accepted too.  Use nc=3..5; crease controls how round the corners read.
    """
    st = [_st6(s) for s in stations]
    if len(st) < 2:
        return
    mb.begin(crease)
    rings = []
    for x, cy, cz, hy, hz, r in st:
        cont = _rounded_rect(max(0.3, hy), max(0.3, hz), max(0.3, r), nc=nc, cy=cy, cz=cz)
        rings.append([(x, a, b) for a, b in cont])
    n = len(rings[0])
    for k in range(len(rings) - 1):
        ra, rb = rings[k], rings[k + 1]
        ca, cb = st[k], st[k + 1]
        cx = (ca[0] + cb[0]) * 0.5
        cy = (ca[1] + cb[1]) * 0.5
        cz = (ca[2] + cb[2]) * 0.5
        for i in range(n):
            j = (i + 1) % n
            p0, p1, p2, p3 = ra[i], ra[j], rb[j], rb[i]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                   (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                   (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25)
            want = (0.0, mid[1] - cy, mid[2] - cz)
            mb.face(p0, p1, p2, band, want=want)
            mb.face(p0, p2, p3, band, want=want)
    if caps:
        for ring, s, sign in ((rings[0], st[0], -1.0), (rings[-1], st[-1], 1.0)):
            c = (s[0], s[1], s[2])
            for i in range(n):
                j = (i + 1) % n
                mb.face(c, ring[i], ring[j], band, want=(sign, 0.0, 0.0))
    mb.end()


def add_tube_x(mb, stations, band="STEEL", seg=20, crease=70.0, caps=True):
    """Tapered elliptical tube along X.  stations: (x, cy, cz, ry, rz)."""
    if len(stations) < 2:
        return
    mb.begin(crease)
    rings = []
    for x, cy, cz, ry, rz in stations:
        ring = []
        for i in range(seg):
            a = 2.0 * math.pi * i / seg
            ring.append((x, cy + ry * math.cos(a), cz + rz * math.sin(a)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        ra, rb = rings[k], rings[k + 1]
        sa, sb = stations[k], stations[k + 1]
        cy = (sa[1] + sb[1]) * 0.5
        cz = (sa[2] + sb[2]) * 0.5
        for i in range(seg):
            j = (i + 1) % seg
            p0, p1, p2, p3 = ra[i], ra[j], rb[j], rb[i]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                   (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                   (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25)
            want = (0.0, mid[1] - cy, mid[2] - cz)
            mb.face(p0, p1, p2, band, want=want)
            mb.face(p0, p2, p3, band, want=want)
    if caps:
        for ring, s, sign in ((rings[0], stations[0], -1.0), (rings[-1], stations[-1], 1.0)):
            c = (s[0], s[1], s[2])
            for i in range(seg):
                j = (i + 1) % seg
                mb.face(c, ring[i], ring[j], band, want=(sign, 0.0, 0.0))
    mb.end()


def add_sweep_xy(mb, stations, band="POLY", nc=3, crease=42.0, caps=True):
    """Sweep a rounded cross-section along a path in X/Y.

    stations: (cx, cy, angle_rad, half_depth_along_normal, half_width_along_z, corner_r)
    or the same with a 7th value cz.  angle_rad is the path tangent angle (0 = +X).
    """
    if len(stations) < 2:
        return
    mb.begin(crease)
    rings = []
    data = []
    for s in stations:
        cx, cy, ang, hd, hw, r = s[:6]
        cz = s[6] if len(s) > 6 else 0.0
        cont = _rounded_rect(max(0.3, hd), max(0.3, hw), max(0.3, r), nc=nc)
        tx, ty = math.cos(ang), math.sin(ang)
        nx, ny = -ty, tx
        rings.append([(cx + nx * n0, cy + ny * n0, cz + z0) for n0, z0 in cont])
        data.append((cx, cy, cz, tx, ty))
    n = len(rings[0])
    for k in range(len(rings) - 1):
        ra, rb = rings[k], rings[k + 1]
        ca, cb = data[k], data[k + 1]
        cxy = ((ca[0] + cb[0]) * 0.5, (ca[1] + cb[1]) * 0.5, (ca[2] + cb[2]) * 0.5)
        for i in range(n):
            j = (i + 1) % n
            p0, p1, p2, p3 = ra[i], ra[j], rb[j], rb[i]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                   (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                   (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25)
            want = (mid[0] - cxy[0], mid[1] - cxy[1], mid[2] - cxy[2])
            mb.face(p0, p1, p2, band, want=want)
            mb.face(p0, p2, p3, band, want=want)
    if caps:
        for ring, d, sign in ((rings[0], data[0], -1.0), (rings[-1], data[-1], 1.0)):
            c = (d[0], d[1], d[2])
            want = (d[3] * sign, d[4] * sign, 0.0)
            for i in range(n):
                j = (i + 1) % n
                mb.face(c, ring[i], ring[j], band, want=want)
    mb.end()


def add_loft(mb, stations, band="POLY", bevel=3.0, crease=40.0, caps=True):
    """Compatibility wrapper: old-style stations (cx, cy, ang, half_depth, half_width)."""
    st = [(s[0], s[1], s[2], s[3], s[4], max(1.5, min(s[3], s[4]) * 0.35)) for s in stations]
    add_sweep_xy(mb, st, band=band, nc=3, crease=crease, caps=caps)


def add_extrude(mb, pts, zc, half_w, bevel=3.0, band="POLY", crease=34.0):
    """Extrude a 2D side profile in (x, y) across Z with a rounded bevel.

    The side outline stays exactly as drawn; the two outer cap faces are inset by the
    bevel, so the silhouette has a soft rolled edge instead of a knife edge.
    """
    if len(pts) < 3:
        return
    pts = list(pts)
    if _poly_area(pts) < 0:
        pts.reverse()
    mb.begin(crease)
    hw = max(0.2, half_w)
    b = max(0.0, min(bevel, hw * 0.45))
    if b > 0.05:
        outer = _inset_polygon(pts, b)
        layers = [(-hw, outer), (-(hw - b), pts), (hw - b, pts), (hw, outer)]
    else:
        layers = [(-hw, pts), (hw, pts)]
    n = len(pts)
    # edge normals (outward) for the original polygon
    en = []
    for i in range(n):
        p0, p1 = pts[i], pts[(i + 1) % n]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        l = math.hypot(dx, dy) or 1.0
        en.append((dy / l, -dx / l))
    for k in range(len(layers) - 1):
        za, pa = layers[k]
        zb, pb = layers[k + 1]
        if b > 0.05:
            if k == 0:
                want_z = -1.0
            elif k == len(layers) - 2:
                want_z = 1.0
            else:
                want_z = 0.0
        else:
            want_z = 0.0
        for i in range(n):
            j = (i + 1) % n
            p0 = (pa[i][0], pa[i][1], zc + za)
            p1 = (pa[j][0], pa[j][1], zc + za)
            p2 = (pb[j][0], pb[j][1], zc + zb)
            p3 = (pb[i][0], pb[i][1], zc + zb)
            nx_, ny_ = en[i]
            mb.face(p0, p1, p2, band, want=(nx_, ny_, want_z))
            mb.face(p0, p2, p3, band, want=(nx_, ny_, want_z))
    tri = _triangulate(pts)
    for (za, pa), sign in ((layers[0], -1.0), (layers[-1], 1.0)):
        for ia, ib, ic in tri:
            a = (pa[ia][0], pa[ia][1], zc + za)
            b_ = (pa[ib][0], pa[ib][1], zc + za)
            c = (pa[ic][0], pa[ic][1], zc + za)
            mb.face(a, b_, c, band, want=(0.0, 0.0, sign))
    mb.end()


def _frame(axis):
    a = vnorm(axis)
    ref = (0.0, 1.0, 0.0) if abs(a[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = vnorm(vcross(a, ref))
    return u, vcross(a, u)


def add_cyl(mb, p0, p1, radius, seg=16, band="STEEL", bevel=0.0, crease=70.0, caps=True, radius1=None):
    """Rounded cylinder (optionally tapered) between two points."""
    mb.begin(crease)
    axis = vsub(p1, p0)
    length = vlen(axis)
    if length < 1e-6:
        mb.end()
        return
    d = vmul(axis, 1.0 / length)
    u, v = _frame(d)
    r1 = radius if radius1 is None else radius1
    b = min(bevel, radius * 0.45, r1 * 0.45, length * 0.25) if bevel > 0 else 0.0
    if b > 0:
        rings = [(0.0, radius - b), (b, radius), (length - b, r1), (length, r1 - b)]
    else:
        rings = [(0.0, radius), (length, r1)]
    cir = []
    for t, r in rings:
        c = vadd(p0, vmul(d, t))
        cir.append([vadd(c, vadd(vmul(u, r * math.cos(2 * math.pi * i / seg)),
                                  vmul(v, r * math.sin(2 * math.pi * i / seg)))) for i in range(seg)])
    for a in range(len(cir) - 1):
        ra, rb = cir[a], cir[a + 1]
        ca = vadd(p0, vmul(d, rings[a][0]))
        cb = vadd(p0, vmul(d, rings[a + 1][0]))
        cm = vmul(vadd(ca, cb), 0.5)
        for i in range(seg):
            j = (i + 1) % seg
            p_0, p_1, p_2, p_3 = ra[i], ra[j], rb[j], rb[i]
            mid = ((p_0[0] + p_1[0] + p_2[0] + p_3[0]) * 0.25,
                   (p_0[1] + p_1[1] + p_2[1] + p_3[1]) * 0.25,
                   (p_0[2] + p_1[2] + p_2[2] + p_3[2]) * 0.25)
            want = vsub(mid, cm)
            mb.face(p_0, p_1, p_2, band, want=want)
            mb.face(p_0, p_2, p_3, band, want=want)
    if caps:
        for ring, at, want in ((cir[0], vadd(p0, vmul(d, rings[0][0])), vmul(d, -1.0)),
                               (cir[-1], vadd(p0, vmul(d, rings[-1][0])), d)):
            for i in range(seg):
                j = (i + 1) % seg
                mb.face(at, ring[i], ring[j], band, want=want)
    mb.end()


def add_ellipsoid(mb, center, rx, ry, rz, band="STEEL", seg=16, rings=8, crease=75.0):
    """Smooth ellipsoid, built as a tube along X with a sine radius profile."""
    st = []
    for i in range(rings + 1):
        a = -math.pi * 0.5 + math.pi * i / rings
        rr = max(0.05, math.cos(a))
        st.append((center[0] + rx * math.sin(a), center[1], center[2], ry * rr, rz * rr))
    add_tube_x(mb, st, band=band, seg=seg, crease=crease)


def add_loft_z(mb, stations, band="POLY", nc=4, crease=38.0, caps=True):
    """Loft rounded rectangles along Z.  stations: (z, cx, cy, half_x, half_y, r)."""
    if len(stations) < 2:
        return
    # reuse add_loft_x on (z, cx, cy) then rotate axes: simpler direct implementation
    mb.begin(crease)
    rings = []
    for z, cx, cy, hx, hy, r in stations:
        cont = _rounded_rect(max(0.3, hy), max(0.3, hx), max(0.3, r), nc=nc)
        rings.append([(cx + b, cy + a, z) for a, b in cont])
    n = len(rings[0])
    for k in range(len(rings) - 1):
        ra, rb = rings[k], rings[k + 1]
        ca, cb = stations[k], stations[k + 1]
        cx = (ca[1] + cb[1]) * 0.5
        cy = (ca[2] + cb[2]) * 0.5
        for i in range(n):
            j = (i + 1) % n
            p0, p1, p2, p3 = ra[i], ra[j], rb[j], rb[i]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                   (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                   (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25)
            want = (mid[0] - cx, mid[1] - cy, 0.0)
            mb.face(p0, p1, p2, band, want=want)
            mb.face(p0, p2, p3, band, want=want)
    if caps:
        for ring, s, sign in ((rings[0], stations[0], -1.0), (rings[-1], stations[-1], 1.0)):
            c = (s[1], s[2], s[0])
            for i in range(n):
                j = (i + 1) % n
                mb.face(c, ring[i], ring[j], band, want=(0.0, 0.0, sign))
    mb.end()


# ── recurring gun details ───────────────────────────────────────────────────────
def add_rail(mb, x0, x1, y, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8,
             band="STEEL", z=0.0, bevel=1.1):
    """Flat-top Picatinny rail.  y is the centre of the base bar; returns tooth-top y."""
    cx = (x0 + x1) * 0.5
    # base bar with a narrow top and wider bottom (real rail cross-section)
    add_loft_x(mb, [(x0, y, z, base_h * 0.5, width * 0.5, 1.4),
                    (x0 + 2.0, y, z, base_h * 0.5 + 0.7, width * 0.5 - 1.2, 1.6),
                    (x1 - 2.0, y, z, base_h * 0.5 + 0.7, width * 0.5 - 1.2, 1.6),
                    (x1, y, z, base_h * 0.5, width * 0.5, 1.4)], band=band, nc=3, crease=32.0)
    ty = y + base_h * 0.5 + tooth_h * 0.5 - 0.8
    span = (x1 - x0) - 4.0
    n = int(span // pitch)
    if n < 1:
        return y + base_h * 0.5
    start = x0 + 2.0 + (span - (n - 1) * pitch - tooth_len) * 0.5
    for i in range(n):
        tx = start + tooth_len * 0.5 + i * pitch
        # beveled tooth with a slightly wider foot
        add_loft_x(mb, [(tx - tooth_len * 0.5, ty, z, tooth_h * 0.5 - 0.9, width * 0.5 - 2.6, 0.9),
                        (tx - tooth_len * 0.5 + 0.9, ty, z, tooth_h * 0.5, width * 0.5 - 1.4, 1.0),
                        (tx + tooth_len * 0.5 - 0.9, ty, z, tooth_h * 0.5, width * 0.5 - 1.4, 1.0),
                        (tx + tooth_len * 0.5, ty, z, tooth_h * 0.5 - 0.9, width * 0.5 - 2.6, 0.9)],
                 band=band, nc=2, crease=28.0)
    return ty + tooth_h * 0.5


def add_side_rail(mb, x0, x1, z, y, width=21.2, base_h=6.0, tooth_h=4.6, pitch=9.5, tooth_len=5.4,
                  band="STEEL", side=1):
    """Side Picatinny rail (normal +-Z)."""
    cx = (x0 + x1) * 0.5
    add_box(mb, (cx, y, z + side * base_h * 0.3), (x1 - x0, width, base_h), bevel=1.2, band=band, crease=30.0)
    tz = z + side * (base_h * 0.3 + base_h * 0.5 + tooth_h * 0.5 - 0.6)
    span = (x1 - x0) - 4.0
    n = int(span // pitch)
    if n < 1:
        return
    start = x0 + 2.0 + (span - (n - 1) * pitch - tooth_len) * 0.5
    for i in range(n):
        add_box(mb, (start + tooth_len * 0.5 + i * pitch, y, tz), (tooth_len, width - 2.2, tooth_h),
                bevel=1.0, band=band, crease=26.0)


def add_screw(mb, p, axis, r=4.0, h=3.0, band="STEEL", seg=10):
    a = vnorm(axis)
    add_cyl(mb, p, vadd(p, vmul(a, h)), r, seg=seg, band=band, bevel=min(0.8, r * 0.3))


def add_disc(mb, p, axis, r, h, band="STEEL", seg=18):
    add_cyl(mb, p, vadd(p, vmul(vnorm(axis), h)), r, seg=seg, band=band, bevel=min(1.2, r * 0.3))


def add_recess(mb, center, size, band="DARK", rot=(0.0, 0.0, 0.0)):
    add_box(mb, center, size, bevel=0.0, band=band, rot=rot, crease=20.0)


def add_quad_decal(mb, p0, p1, p2, p3, uv_px):
    mb.begin(5.0)
    uv = tuple((px / TEX, py / TEX) for px, py in uv_px)
    n = vcross(vsub(p1, p0), vsub(p2, p0))
    mb.face(p0, p1, p2, "DECAL", (uv[0], uv[1], uv[2]), want=vnorm(n))
    mb.face(p0, p2, p3, "DECAL", (uv[0], uv[2], uv[3]), want=vnorm(n))
    mb.end()


def decal(mb, x0, x1, y0, y1, z, rect=DECAL_MAIN, facing=1):
    """Marking plate on a flat side of the gun at depth z."""
    px0, py0, px1, py1 = rect
    if facing > 0:
        pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    else:
        pts = [(x1, y0, z), (x0, y0, z), (x0, y1, z), (x1, y1, z)]
    add_quad_decal(mb, pts[0], pts[1], pts[2], pts[3],
                   ((px0, py1), (px1, py1), (px1, py0), (px0, py0)))


def add_flat_decal(mb, x, y, z, w, h, rect=DECAL_CAL):
    """Horizontal decal on a top face (normal +Y)."""
    decal(mb, x - w * 0.5, x + w * 0.5, y - h * 0.5, y + h * 0.5, z, rect=rect, facing=1)


def add_torus(mb, center, axis, R, r, band="DARK", seg=20, tube_seg=8, arc=360.0, start=0.0):
    """Torus or partial arc, used for sling loops and sight hoods."""
    ax = vnorm(axis)
    u, v = _frame(ax)
    mb.begin(70.0)
    n_major = seg
    full = abs(arc - 360.0) < 1e-6
    steps = n_major if full else n_major
    rings = []
    for i in range(steps + (0 if full else 1)):
        a = math.radians(start + arc * i / steps)
        radial = vadd(vmul(u, math.cos(a)), vmul(v, math.sin(a)))
        c = vadd(center, vmul(radial, R))
        ring = []
        for k in range(tube_seg):
            b = 2.0 * math.pi * k / tube_seg
            p = vadd(c, vadd(vmul(radial, r * math.cos(b)), vmul(ax, r * math.sin(b))))
            ring.append(p)
        rings.append(ring)
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(tube_seg):
            j = (k + 1) % tube_seg
            p0, p1, p2, p3 = ra[k], ra[j], rb[j], rb[k]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
                   (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
                   (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25)
            # outward from the tube centre at that angle
            ac = (p0[0] + p1[0] + p2[0] + p3[0]) * 0.25
            # project centre: nearest point on the major circle
            d = vsub(mid, center)
            pa = vdot(d, u) * u[0] + vdot(d, v) * v[0]
            pb = vdot(d, u) * u[1] + vdot(d, v) * v[1]
            pc = vdot(d, u) * u[2] + vdot(d, v) * v[2]
            ln = math.hypot(pa, pb, pc) or 1.0
            rp = vadd(center, (pa / ln * R, pb / ln * R, pc / ln * R))
            mb.face(p0, p1, p2, band, want=vsub(mid, rp))
            mb.face(p0, p2, p3, band, want=vsub(mid, rp))
    mb.end()


# ── texture atlas ───────────────────────────────────────────────────────────────
def _h2(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _vnoise2(u, v, fu, fv, seed):
    x, y = u * fu, v * fv
    ix, iy = int(math.floor(x)), int(math.floor(y))
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    ix %= fu
    iy %= fv
    i2, j2 = (ix + 1) % fu, (iy + 1) % fv
    v00, v10 = _h2(ix, iy, seed), _h2(i2, iy, seed)
    v01, v11 = _h2(ix, j2, seed), _h2(i2, j2, seed)
    return (v00 * (1 - fx) + v10 * fx) * (1 - fy) + (v01 * (1 - fx) + v11 * fx) * fy


def _mix(a, b, t):
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _scale(c, k):
    return (c[0] * k, c[1] * k, c[2] * k)


def _band_px(cfg, band, u, v, px, py):
    """(r, g, b) 0..255 for one atlas pixel in band coordinates (u, v) in [0, 1)."""
    wear = cfg.get("wear", 1.0)
    if band == "POLY":
        base = cfg.get("poly", (54, 56, 62))
        coarse = _vnoise2(u, v, 5, 4, 11)
        mid = _vnoise2(u, v, 19, 19, 23)
        fine = _vnoise2(u, v, 160, 160, 37)
        mould = _vnoise2(u, v, 230, 8, 47)
        # stipple: small dots plus a six-sided mould texture
        dot = 1.0 if _h2(px // 2, py // 2, 7) < (0.20 if cfg.get("stipple") else 0.07) else 0.0
        lv = 1.0 + 0.30 * (coarse - 0.5) + 0.14 * (mid - 0.5) + 0.10 * (fine - 0.5) + 0.06 * (mould - 0.5)
        c = _scale(base, lv)
        c = _mix(c, _scale(base, 0.62), 0.25 * max(0.0, 0.46 - coarse))          # dust/grime in low areas
        c = _mix(c, cfg.get("poly_wear", (132, 137, 145)),
                 0.30 * wear * max(0.0, _vnoise2(u, v, 8, 8, 59) - 0.62) * 2.2)
        c = (c[0] + dot * 9.0, c[1] + dot * 10.0, c[2] + dot * 12.0)
        # fine scratches
        if _h2(px // 9, py, 91) < 0.005:
            c = _mix(c, (170, 174, 180), 0.18 * wear)
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "STEEL":
        base = cfg.get("steel", (78, 83, 92))
        coarse = _vnoise2(u, v, 4, 4, 13)
        patch = _vnoise2(u, v, 9, 9, 47)
        brushed = _vnoise2(u, v, 7, 190, 31)
        long_ = _vnoise2(u, v, 3, 36, 83)
        lines = _vnoise2(u, v, 3, 130, 37)
        wear_big = max(0.0, _vnoise2(u, v, 11, 11, 59) - 0.56) * 2.3
        lv = 1.0 + 0.22 * (coarse - 0.5) + 0.10 * (patch - 0.5) + 0.14 * (brushed - 0.5) \
             + 0.12 * (long_ - 0.5) + 0.08 * (lines - 0.5)
        c = _scale(base, lv)
        # colour temperature drift across a gunmetal surface
        c = (c[0] + 7.0 * (coarse - 0.5), c[1] + 2.0 * (coarse - 0.5), c[2] - 6.0 * (coarse - 0.5))
        c = _mix(c, _scale(base, 0.52), 0.32 * max(0.0, 0.44 - patch))           # grime in recesses
        c = _mix(c, cfg.get("steel_wear", (188, 192, 199)), min(0.72, 0.46 * wear_big * wear))
        if _h2(px // 4, py, 91) < 0.006:
            c = _mix(c, (210, 212, 216), 0.30 * wear)                            # sparse scratches
        if _h2(px // 2, py // 2, 97) < 0.003:
            c = _mix(c, (225, 226, 228), 0.42 * wear)                            # hot edge glints
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "DARK":
        base = cfg.get("dark", (24, 27, 32))
        n1 = _vnoise2(u, v, 28, 28, 71)
        n2 = _vnoise2(u, v, 6, 6, 19)
        n3 = _vnoise2(u, v, 120, 120, 41)
        lv = 1.0 + 0.42 * (n1 - 0.5) + 0.24 * (n2 - 0.5) + 0.14 * (n3 - 0.5)
        c = _scale(base, lv)
        c = _mix(c, (104, 110, 120), 0.20 * wear * max(0.0, _vnoise2(u, v, 12, 12, 61) - 0.60) * 2.2)
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "WOOD":
        wood, wood_dark = cfg.get("wood", (150, 96, 50)), cfg.get("wood_dark", (76, 42, 22))
        warp = _vnoise2(u, v, 5, 3, 13)
        warp2 = _vnoise2(u, v, 11, 7, 43)
        ring = 0.5 + 0.5 * math.sin((v * 13.0 + u * 0.22 + warp * 0.55 + warp2 * 0.14) * 2.0 * math.pi)
        ring2 = 0.5 + 0.5 * math.sin((v * 35.0 + u * 0.45 + warp * 0.38) * 2.0 * math.pi)
        fine = _vnoise2(u, v, 160, 22, 29)
        pore = 0.30 if _h2(px, py // 2, 53) < 0.055 else 0.0
        t = 0.16 + 0.42 * ring + 0.14 * ring2 + 0.30 * (warp - 0.5) + 0.18 * (fine - 0.5) - pore
        c = _mix(wood_dark, wood, max(0.0, min(1.0, t)))
        # a warm highlight streak and darker oiled patches
        c = _mix(c, (198, 138, 76), 0.18 * max(0.0, ring2 - 0.72) * 2.0)
        c = _mix(c, _scale(wood_dark, 0.72), 0.22 * max(0.0, warp2 - 0.58) * 2.0)
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "RUBBER":
        base = cfg.get("rubber", (27, 28, 31))
        n1 = _vnoise2(u, v, 120, 120, 83)
        n2 = _vnoise2(u, v, 12, 12, 39)
        dot = 1.0 if _h2(px // 2, py // 2, 87) < 0.34 else 0.0
        lv = 1.0 + 0.30 * (n1 - 0.5) + 0.20 * (n2 - 0.5) + 0.22 * dot
        c = _scale(base, lv)
        c = _mix(c, (82, 84, 88), 0.16 * wear * max(0.0, n2 - 0.62) * 2.0)
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "GLASS":
        base = cfg.get("glass", (26, 58, 82))
        grad = _vnoise2(u, v, 3, 2, 17)
        streak = 0.5 + 0.5 * math.sin((u * 3.0 + v * 2.0 + grad * 0.8) * 2.0 * math.pi)
        glint = max(0.0, streak - 0.74) * 3.0
        c = _mix(base, (18, 26, 40), 0.45 + 0.25 * grad)
        c = _mix(c, (170, 220, 245), min(0.85, 0.55 * glint))
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "ACCENT":
        base = cfg.get("accent", (214, 132, 48))
        n = _vnoise2(u, v, 14, 14, 97)
        n2 = _vnoise2(u, v, 80, 80, 21)
        lv = 1.0 + 0.25 * (n - 0.5) + 0.12 * (n2 - 0.5)
        c = _scale(base, lv)
        c = _mix(c, (245, 190, 120), 0.18 * len([1]) * max(0.0, n - 0.64))
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    return 30, 33, 38


def _draw_text(rgba, x, y, text, scale, color, W=TEX, H=TEX):
    font = _gl.FONT
    cx = x
    for ch in text:
        g = font.get(ch, font[" "])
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
    return cx - x


def _text_w(text, scale):
    return len(text) * 6 * scale - scale


def make_atlas(cfg):
    """1024 x 1024 opaque RGBA atlas for one gun: material bands + marking plates."""
    rgba = bytearray(TEX * TEX * 4)
    used_bands = set(cfg.get("bands", ("POLY", "STEEL", "DARK", "WOOD", "RUBBER", "GLASS", "ACCENT")))
    for band in ("POLY", "STEEL", "DARK", "WOOD", "RUBBER", "GLASS", "ACCENT"):
        x0, y0, x1, y1, _tile = BANDS[band]
        used = band in used_bands
        for py in range(y0, y1):
            v = (py - y0) / float(y1 - y0)
            o = (py * TEX + x0) * 4
            for px in range(x0, x1):
                if used:
                    u = (px - x0) / float(x1 - x0)
                    r, g, b = _band_px(cfg, band, u, v, px, py)
                else:
                    n = _vnoise2((px - x0) / 1024.0, v, 8, 4, 11)
                    r, g, b = _clamp(38 * (0.9 + 0.2 * n)), _clamp(41 * (0.9 + 0.2 * n)), _clamp(46 * (0.9 + 0.2 * n))
                rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = r, g, b, 255
                o += 4
    # DECAL band: dark engraved plate with baked scratches and readable markings
    x0, y0, x1, y1, _t = BANDS["DECAL"]
    for py in range(y0, y1):
        v = (py - y0) / float(y1 - y0)
        o = (py * TEX + x0) * 4
        for px in range(x0, x1):
            u = (px - x0) / float(x1 - x0)
            n = _vnoise2(u, v, 8, 5, 11)
            n2 = _vnoise2(u, v, 42, 26, 29)
            k = 0.82 + 0.30 * n + 0.10 * (n2 - 0.5)
            r, g, b = _clamp(28 * k), _clamp(31 * k), _clamp(36 * k)
            if _h2(px // 3 + 11, py, 71) < 0.008:
                r, g, b = _clamp(r + 34), _clamp(g + 36), _clamp(b + 40)
            rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = r, g, b, 255
            o += 4
    white = (236, 238, 241)
    grey = (176, 183, 190)
    dim = (132, 140, 148)
    accent = tuple(cfg.get("accent", (214, 132, 48)))
    hacc = (min(255, accent[0] + 28), min(255, accent[1] + 28), min(255, accent[2] + 28))
    # main plate: big title, maker line, serial, calibre, warning line, chevron
    px0, py0, px1, py1 = DECAL_MAIN
    title = cfg["title"]
    ts = 4 if _text_w(title, 4) <= (px1 - px0 - 20) else 3
    _draw_text(rgba, px0 + 10, py0 + 10, title, ts, white)
    _draw_text(rgba, px0 + 10, py0 + 10 + 7 * ts + 8, cfg.get("maker", ""), 2, grey)
    _draw_text(rgba, px0 + 10, py0 + 10 + 7 * ts + 32, cfg.get("serial", ""), 2, dim)
    _draw_text(rgba, px0 + 10, py1 - 20, cfg.get("warning", "FRONTBORNE ARMORY - READ MANUAL"), 1, dim)
    # accent chevron mark on the right of the main plate
    cx1 = px1 - 42
    for i in range(17):
        for t in range(4):
            for px, py in ((cx1 + i, py0 + 22 + i + t), (cx1 + 34 - i, py0 + 22 + i + t)):
                if px0 <= px < px1 and py0 <= py < py1:
                    o = (py * TEX + px) * 4
                    rgba[o], rgba[o + 1], rgba[o + 2] = hacc
    # calibre plate: large calibre text and a small model line
    px0, py0, px1, py1 = DECAL_CAL
    cal = cfg["calibre"]
    cs = 4 if _text_w(cal, 4) <= (px1 - px0 - 12) else 3
    _draw_text(rgba, px0 + 8, py0 + 8, cal, cs, white)
    _draw_text(rgba, px0 + 8, py1 - 20, cfg.get("cal_line", "CAL. " + cal), 1, grey)
    # tag band: remake banner and origin
    px0, py0, px1, py1 = DECAL_TAG
    _draw_text(rgba, px0 + 8, py0 + 8, cfg.get("tag", "FRONTBORNE REMAKE"), 2, grey)
    _draw_text(rgba, px0 + 8, py0 + 29, cfg.get("tag2", "MODEL %s  SERIAL %s" % (cfg.get("title", ""), cfg.get("serial", ""))), 1, dim)
    # small selector / fire-mode plate
    px0, py0, px1, py1 = DECAL_SMALL
    _draw_text(rgba, px0 + 8, py0 + 7, cfg.get("selector", "S  1  A"), 2, white)
    _draw_text(rgba, px0 + 8, py0 + 28, cfg.get("selector2", "SAFE  SEMI  AUTO"), 1, grey)
    for i, col in enumerate((accent, hacc, accent)):
        o = ((py0 + 53) * TEX + px0 + 8 + i * 22) * 4
        for dy in range(4):
            for dx in range(16):
                oo = o + (dy * TEX + dx) * 4
                rgba[oo], rgba[oo + 1], rgba[oo + 2] = col
    # calibre / fire-mode marks into other boxes
    _draw_text(rgba, DECAL_SMALL[0] + 8, DECAL_SMALL[3] - 12, cfg.get("proof", "PROOF  TESTED"), 1, dim)
    return bytes(rgba)


def save_texture_png(path, atlas):
    Path(path).write_bytes(sfc.png_encode(TEX, TEX, atlas))


# ── LMA output ──────────────────────────────────────────────────────────────────
def to_lma(mb, gun_id, muzzle_mm, eject_mm, layer=None, material="EMFX Default"):
    """Build the LMA dict: 3 nodes, 1 material + layer, one mesh per named part (node 0)."""
    s = 1.0 / MM_PER_UNIT
    layer = layer or f"sf_a_g_{gun_id}_hi"
    nodes = [
        {"name": "SF_B_root", "parent": "", "pos": (0.0, 0.0, 0.0), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)},
        {"name": "flame", "parent": "SF_B_root", "pos": tuple(c * s for c in muzzle_mm), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)},
        {"name": "cartridge", "parent": "SF_B_root", "pos": tuple(c * s for c in eject_mm), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)},
    ]
    meshes = []
    for name in mb.order:
        part = mb.parts[name]
        if not part["tris"]:
            continue
        verts = [{"original": i, "pos": tuple(c * s for c in pos), "normal": nrm, "uv": uv}
                 for i, (pos, nrm, uv) in enumerate(zip(part["verts"], part["normals"], part["uvs"]))]
        meshes.append({"node": 0, "original_vertices": len(verts),
                       "submeshes": [{"material": 0, "vertices": verts, "indices": list(part["tris"])}]})
    return {
        "kind": "LMA", "nodes": nodes,
        "materials": [{"name": material, "layers": [layer]}],
        "meshes": meshes, "motion": [],
    }


def write_lma_file(m, path):
    blob = sfc.write_lma(m)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(blob)
    return blob
