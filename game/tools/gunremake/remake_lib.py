"""Shared builder for the Frontborne weapon remakes (game/tools/gunremake).

Standard library only.  Same ideas as game/tools/gunmodel/gunlib.py (bevelled boxes, cylinders,
lofts, crease normals, planar atlas UVs, opaque PNG atlas, LMA output) but made for the remakes:

  * units are millimetres at 2.33 mm per native unit (0.233 cm per unit, same as the shipped
    weapons); X = forward along the barrel, Y = up, Z = right of the shooter; bore axis is y = 0,
    z = 0;
  * geometry is grouped into named parts (body, barrel, magazine, bolt, trigger, stock, grip,
    handguard, sights, rail).  Each part becomes one LMA MESH bound to node 0 (SF_B_root), so a
    part is a separate mesh in the file and the gun stays rigid like the shipped models;
  * the atlas is 1024 x 1024 (polymer, steel, dark, wood, accent, decal bands) with per-gun
    colours, grain, brushed streaks, edge wear and markings, stored as an opaque PNG;
  * LMA output has the same three nodes as the shipped guns: SF_B_root (root, also the engine's
    `grip` socket), `flame` (muzzle) and `cartridge` (ejection port).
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

MM_PER_UNIT = 2.33            # same as gunlib: 0.233 cm per native unit
GUN_CM_PER_UNIT = 0.233
TEX = 1024
BANNER = "FRONTBORNE REMAKE"

# Atlas bands: (x0, y0, x1, y1, tile_mm).  Only DECAL is addressed by exact pixel boxes.
BANDS = {
    "POLY":  (0, 0, 1024, 280, 260.0),
    "STEEL": (0, 280, 1024, 544, 200.0),
    "DARK":  (0, 544, 1024, 720, 160.0),
    "WOOD":  (0, 720, 1024, 880, 280.0),
    "ACCENT": (0, 880, 1024, 944, 80.0),
    "DECAL": (0, 944, 1024, 1024, 0.0),
}
# Marking boxes on the DECAL band: (px0, py0, px1, py1)
DECAL_MAIN = (4, 946, 264, 1022)
DECAL_CAL = (284, 950, 372, 964)
DECAL_TAG = (284, 974, 420, 990)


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
    """Rotate a point about X, then Y, then Z (degrees)."""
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


# ── mesh builder: named parts, crease normals, atlas UVs ────────────────────────
class MeshBuilder:
    """Collects triangles into named parts.  Every part becomes one mesh in the LMA."""

    def __init__(self):
        self.parts: dict[str, dict] = {}
        self.order: list[str] = []
        self.cur: dict | None = None
        self._faces: list = []
        self._crease = 35.0

    # -- parts -------------------------------------------------------------------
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

    # -- faces -------------------------------------------------------------------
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

    # -- counts / bounds ----------------------------------------------------------
    def tri_count(self):
        return sum(len(p["tris"]) // 3 for p in self.parts.values())

    def part_tris(self):
        return {name: len(self.parts[name]["tris"]) // 3 for name in self.order}

    def bounds(self):
        xs, ys, zs = [], [], []
        for name in self.order:
            for v in self.parts[name]["verts"]:
                xs.append(v[0])
                ys.append(v[1])
                zs.append(v[2])
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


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


# ── primitives ──────────────────────────────────────────────────────────────────
def _box_tris(hx, hy, hz, b):
    """Triangles of a box centred at 0 with half-size (hx, hy, hz) and edge bevel b."""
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


def add_box(mb, center, size, bevel=0.0, band="POLY", rot=(0.0, 0.0, 0.0), crease=35.0):
    """Beveled box.  `size` is the full size (mm).  A 44-triangle beveled box when bevel > 0."""
    mb.begin(crease)
    tris = _box_tris(size[0] * 0.5, size[1] * 0.5, size[2] * 0.5, bevel)
    out = [tuple(vadd(rotate(p, *rot), center) for p in t) for t in tris]
    _emit_convex(mb, out, band)
    mb.end()


def _frame(axis):
    a = vnorm(axis)
    ref = (0.0, 1.0, 0.0) if abs(a[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = vnorm(vcross(a, ref))
    return u, vcross(a, u)


def add_cyl(mb, p0, p1, radius, seg=16, band="STEEL", bevel=0.0, crease=38.0, caps=True, radius1=None):
    """Cylinder (optionally tapered) between two points with optional end bevels."""
    mb.begin(crease)
    axis = vsub(p1, p0)
    length = vlen(axis)
    if length < 1e-6:
        mb.end()
        return
    d = vmul(axis, 1.0 / length)
    u, v = _frame(d)
    r1 = radius if radius1 is None else radius1
    b = min(bevel, radius * 0.5, r1 * 0.5, length * 0.25) if bevel > 0 else 0.0
    if b > 0:
        rings = [(0.0, radius - b), (b, radius), (length - b, r1), (length, r1 - b)]
    else:
        rings = [(0.0, radius), (length, r1)]
    cir = []
    for t, r in rings:
        c = vadd(p0, vmul(d, t))
        cir.append([vadd(c, vadd(vmul(u, r * math.cos(2 * math.pi * i / seg)), vmul(v, r * math.sin(2 * math.pi * i / seg))))
                    for i in range(seg)])
    tris = []
    for a in range(len(cir) - 1):
        ra, rb = cir[a], cir[a + 1]
        for i in range(seg):
            j = (i + 1) % seg
            tris += [(ra[i], ra[j], rb[j]), (ra[i], rb[j], rb[i])]
    if caps:
        for ring, at, want in ((cir[0], p0, vmul(d, -1.0)), (cir[-1], p1, d)):
            for i in range(seg):
                j = (i + 1) % seg
                tris.append((at, ring[i], ring[j]))
    _emit_convex(mb, tris, band)
    mb.end()


def _ring(cx, cy, ang, hw, hd, b):
    """8-point chamfered rectangle ring for the loft (path in x/y, width along z)."""
    tx, ty = math.cos(ang), math.sin(ang)
    nx, ny = -ty, tx
    pts = [(-hd + b, -hw), (hd - b, -hw), (hd, -hw + b), (hd, hw - b),
           (hd - b, hw), (-hd + b, hw), (-hd, hw - b), (-hd, -hw + b)]
    return [(cx + nx * n, cy + ny * n, z) for n, z in pts]


def add_loft(mb, stations, band="POLY", bevel=3.0, crease=40.0, caps=True):
    """Sweep a chamfered rectangle along a path in the X-Y plane.

    stations: list of (cx, cy, angle_rad, half_depth, half_width); the ring is half_depth deep
    along the path normal and half_width wide along Z.
    """
    mb.begin(crease)
    hw = stations[0][4]
    b = min(bevel, hw * 0.45, min(s[3] for s in stations) * 0.45)
    rings = [_ring(s[0], s[1], s[2], s[4], s[3], b) for s in stations]
    for a in range(len(rings) - 1):
        ra, rb = rings[a], rings[a + 1]
        ca = (stations[a][0], stations[a][1], 0.0)
        cb = (stations[a + 1][0], stations[a + 1][1], 0.0)
        for i in range(8):
            j = (i + 1) % 8
            p0, p1, p2, p3 = ra[i], ra[j], rb[j], rb[i]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) / 4.0, (p0[1] + p1[1] + p2[1] + p3[1]) / 4.0, 0.0)
            seg = (cb[0] - ca[0], cb[1] - ca[1])
            sl = seg[0] * seg[0] + seg[1] * seg[1]
            t = max(0.0, min(1.0, ((mid[0] - ca[0]) * seg[0] + (mid[1] - ca[1]) * seg[1]) / sl)) if sl > 0 else 0.0
            ref = (ca[0] + seg[0] * t, ca[1] + seg[1] * t, mid[2])
            want = vsub(mid, ref)
            if abs(want[0]) + abs(want[1]) < 1e-9:
                want = (mid[0] - (ca[0] + cb[0]) * 0.5, mid[1] - (ca[1] + cb[1]) * 0.5, 0.0)
            mb.face(p0, p1, p2, band, want=want)
            mb.face(p0, p2, p3, band, want=want)
    if caps:
        for ring, s, sign in ((rings[0], stations[0], -1.0), (rings[-1], stations[-1], 1.0)):
            c = (s[0], s[1], 0.0)
            want = (math.cos(s[2]) * sign, math.sin(s[2]) * sign, 0.0)
            for i in range(1, 7):
                mb.face(c, ring[i], ring[i + 1] if i + 1 < 8 else ring[0], band, want=want)
            mb.face(c, ring[7], ring[0], band, want=want)
    mb.end()


def add_quad_decal(mb, p0, p1, p2, p3, uv_px):
    """Flat decal quad; uv_px = ((x, y), (x, y), (x, y), (x, y)) in atlas pixels."""
    mb.begin(5.0)
    uv = tuple((px / TEX, py / TEX) for px, py in uv_px)
    n = vcross(vsub(p1, p0), vsub(p2, p0))
    mb.face(p0, p1, p2, "DECAL", (uv[0], uv[1], uv[2]), want=vnorm(n))
    mb.face(p0, p2, p3, "DECAL", (uv[0], uv[2], uv[3]), want=vnorm(n))
    mb.end()


def decal(mb, x0, x1, y0, y1, z, rect=DECAL_MAIN, facing=1):
    """Marking plate on a flat side of the gun (rect = atlas pixel box, top-left..bottom-right)."""
    px0, py0, px1, py1 = rect
    if facing > 0:
        pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    else:
        pts = [(x1, y0, z), (x0, y0, z), (x0, y1, z), (x1, y1, z)]
    add_quad_decal(mb, pts[0], pts[1], pts[2], pts[3],
                   ((px0, py1), (px1, py1), (px1, py0), (px0, py0)))


# ── recurring gun details ───────────────────────────────────────────────────────
def add_rail(mb, x0, x1, y, width=21.2, base_h=7.0, tooth_h=5.0, pitch=10.0, tooth_len=5.8,
             band="STEEL", z=0.0, bevel=0.9):
    """Top picatinny rail: base bar centred at (mid, y, z) and beveled teeth on top.
    Returns the y of the top of the teeth."""
    cx = (x0 + x1) * 0.5
    add_box(mb, (cx, y, z), (x1 - x0, base_h, width), bevel=1.2, band=band)
    ty = y + base_h * 0.5 + tooth_h * 0.5 - 0.5
    span = (x1 - x0) - 4.0
    n = int(span // pitch)
    if n < 1:
        return y + base_h * 0.5
    start = x0 + 2.0 + (span - (n - 1) * pitch - tooth_len) * 0.5
    for i in range(n):
        add_box(mb, (start + tooth_len * 0.5 + i * pitch, ty, z), (tooth_len, tooth_h, width - 2.2),
                bevel=bevel, band=band)
    return ty + tooth_h * 0.5


def add_side_rail(mb, x0, x1, z, y, width=21.2, base_h=7.0, tooth_h=5.0, pitch=10.0, tooth_len=5.8,
                  band="STEEL", side=1):
    """Side picatinny rail (normal +-Z) for accessories and optics mounts."""
    cx, cy = (x0 + x1) * 0.5, y
    add_box(mb, (cx, cy, z + side * base_h * 0.25), (x1 - x0, width, base_h), bevel=1.2, band=band)
    tz = z + side * (base_h * 0.25 + base_h * 0.5 + tooth_h * 0.5 - 0.5)
    span = (x1 - x0) - 4.0
    n = int(span // pitch)
    if n < 1:
        return
    start = x0 + 2.0 + (span - (n - 1) * pitch - tooth_len) * 0.5
    for i in range(n):
        add_box(mb, (start + tooth_len * 0.5 + i * pitch, cy, tz), (tooth_len, width - 2.2, tooth_h),
                bevel=0.9, band=band)


def add_screw(mb, p, axis, r=4.0, h=3.0, band="STEEL", seg=10):
    """Small round screw head / pin head: cylinder of radius r and length h along axis."""
    a = vnorm(axis)
    add_cyl(mb, p, vadd(p, vmul(a, h)), r, seg=seg, band=band, bevel=min(0.8, r * 0.3))


def add_disc(mb, p, axis, r, h, band="STEEL", seg=18):
    add_cyl(mb, p, vadd(p, vmul(vnorm(axis), h)), r, seg=seg, band=band, bevel=min(1.2, r * 0.3))


def add_recess(mb, center, size, band="DARK", rot=(0.0, 0.0, 0.0)):
    """Thin dark plate used for slots, vents and ports (no bevel)."""
    add_box(mb, center, size, bevel=0.0, band=band, rot=rot)


# ── texture atlas ───────────────────────────────────────────────────────────────
def _h2(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _vnoise2(u, v, fu, fv, seed):
    """Tileable value noise in [0, 1]; (u, v) in [0, 1) tiled fu x fv times."""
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


def _clamp(v):
    return 0 if v < 0 else (255 if v > 255 else int(v))


def _mix(a, b, t):
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _band_px(cfg, band, u, v):
    """(r, g, b) 0..255 for one atlas pixel in band coordinates (u, v) in [0, 1)."""
    if band == "POLY":
        base = cfg["poly"]
        grain = _vnoise2(u, v, 9, 9, 11)
        fine = _vnoise2(u, v, 150, 150, 23)
        mould = _vnoise2(u, v, 200, 14, 37)
        wear = max(0.0, _vnoise2(u, v, 7, 7, 59) - 0.60) * 2.0
        speck = 12.0 if _h2(int(u * 997), int(v * 293), 7) < 0.012 else 0.0
        lv = 1.0 + 0.20 * (grain - 0.5) + 0.12 * (fine - 0.5) + 0.07 * (mould - 0.5)
        c = (base[0] * lv + speck, base[1] * lv + speck, base[2] * lv + speck)
        c = _mix(c, cfg.get("poly_wear", (126, 130, 136)), min(0.34, 0.26 * wear * cfg.get("wear", 1.0)))
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "STEEL":
        base = cfg["steel"]
        brushed = _vnoise2(u, v, 220, 10, 31)       # fine streaks along the length
        long_ = _vnoise2(u, v, 34, 4, 83)
        patch = _vnoise2(u, v, 6, 6, 47)
        lines = _vnoise2(u, v, 3, 110, 37)          # machined banding across the length
        wear = max(0.0, _vnoise2(u, v, 10, 10, 59) - 0.58) * 2.2
        scratches = 0.0
        if _h2(int(u * 1024) // 3, int(v * 1024), 91) < 0.020:
            scratches = 0.30
        lv = 1.0 + 0.12 * (brushed - 0.5) + 0.10 * (long_ - 0.5) + 0.07 * (lines - 0.5) + 0.10 * (patch - 0.5)
        c = (base[0] * lv, base[1] * lv, base[2] * lv)
        c = _mix(c, cfg.get("steel_wear", (184, 188, 194)), min(0.62, 0.42 * wear * cfg.get("wear", 1.0) + scratches))
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "DARK":
        base = cfg["dark"]
        n1 = _vnoise2(u, v, 30, 30, 71)
        n2 = _vnoise2(u, v, 6, 6, 19)
        lv = 1.0 + 0.40 * (n1 - 0.5) + 0.22 * (n2 - 0.5)
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
    if band == "WOOD":
        wood, wood_dark = cfg.get("wood", (150, 96, 50)), cfg.get("wood_dark", (84, 48, 24))
        warp = _vnoise2(u, v, 5, 3, 13)
        ring = 0.5 + 0.5 * math.sin((v * 6.0 + u * 0.55 + warp * 2.4) * 2.0 * math.pi)
        fine = _vnoise2(u, v, 140, 18, 29)
        pore = 0.25 if _h2(int(u * 1024), int(v * 1024) // 2, 53) < 0.04 else 0.0
        t = 0.22 + 0.46 * ring + 0.34 * (warp - 0.5) + 0.16 * (fine - 0.5) - pore
        c = _mix(wood_dark, wood, max(0.0, min(1.0, t)))
        return _clamp(c[0]), _clamp(c[1]), _clamp(c[2])
    if band == "ACCENT":
        base = cfg["accent"]
        n = _vnoise2(u, v, 14, 14, 97)
        lv = 1.0 + 0.20 * (n - 0.5)
        return _clamp(base[0] * lv), _clamp(base[1] * lv), _clamp(base[2] * lv)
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


def make_atlas(cfg):
    """1024 x 1024 opaque RGBA atlas for one gun: bands + markings from cfg."""
    rgba = bytearray(TEX * TEX * 4)
    for band in ("POLY", "STEEL", "DARK", "WOOD", "ACCENT"):
        x0, y0, x1, y1, _tile = BANDS[band]
        used = band in cfg.get("bands", ("POLY", "STEEL", "DARK", "WOOD", "ACCENT"))
        for py in range(y0, y1):
            v = (py - y0) / float(y1 - y0)
            o = (py * TEX + x0) * 4
            for px in range(x0, x1):
                if used:
                    u = (px - x0) / float(x1 - x0)
                    r, g, b = _band_px(cfg, band, u, v)
                else:
                    # unused band: neutral fill (keeps the PNG opaque and small)
                    r, g, b = 36, 38, 42
                rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = r, g, b, 255
                o += 4
    # DECAL band: dark plate with slight grain, then the markings
    x0, y0, x1, y1, _t = BANDS["DECAL"]
    for py in range(y0, y1):
        v = (py - y0) / float(y1 - y0)
        o = (py * TEX + x0) * 4
        for px in range(x0, x1):
            n = _vnoise2((px - x0) / float(x1 - x0), v, 8, 5, 11)
            k = 0.86 + 0.28 * n
            rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = _clamp(30 * k), _clamp(33 * k), _clamp(38 * k), 255
            o += 4
    white = (230, 233, 236)
    grey = (174, 181, 188)
    dim = (138, 145, 152)
    accent = tuple(cfg.get("accent", (214, 132, 48)))
    hacc = (min(255, accent[0] + 30), min(255, accent[1] + 30), min(255, accent[2] + 30))
    px0, py0, px1, py1 = DECAL_MAIN
    _draw_text(rgba, px0 + 8, py0 + 7, cfg["title"], 2, white)
    _draw_text(rgba, px0 + 8, py0 + 30, cfg["maker"], 1, grey)
    _draw_text(rgba, px0 + 8, py0 + 44, cfg["serial"], 1, dim)
    # accent chevron mark on the right of the main plate
    cx1 = px1 - 40
    for i in range(15):
        for t in range(4):
            for px, py in ((cx1 + i, py0 + 24 + i + t), (cx1 + 30 - i, py0 + 24 + i + t)):
                if px0 <= px < px1 and py0 <= py < py1:
                    o = (py * TEX + px) * 4
                    rgba[o], rgba[o + 1], rgba[o + 2] = hacc
    _draw_text(rgba, DECAL_CAL[0] + 4, DECAL_CAL[1] + 3, cfg["calibre"], 1, white)
    _draw_text(rgba, DECAL_TAG[0] + 4, DECAL_TAG[1] + 3, BANNER, 1, grey)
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
