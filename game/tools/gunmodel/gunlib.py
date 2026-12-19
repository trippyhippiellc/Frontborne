"""Frontborne gun model sample: mesh builder, LMA/OBJ/GLB output and a generated texture atlas.

Standard library only.  The LMA writer, PNG encoder and OBJ/glTF exporters come from the
Dev Console (game/devconsole) so the sample writes the same bytes the game's loader reads.

Units: every position in this module is in millimetres (X = forward along the barrel,
Y = up, Z = right of the shooter).  `to_native` divides by 2.33: the game draws weapon
models at 0.233 cm per native unit, so 1 unit is 2.33 mm and a 890 mm gun is ~382 units.
"""
from __future__ import annotations

import math
import struct
import zlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEVCONSOLE = HERE.parents[1] / "devconsole"  # game/devconsole
if str(DEVCONSOLE) not in sys.path:
    sys.path.insert(0, str(DEVCONSOLE))
import sfcore as sfc  # noqa: E402
import sfgeo as sfg  # noqa: E402

MM_PER_UNIT = 2.33          # weapon: 0.233 cm per native unit
GUN_CM_PER_UNIT = 0.233
TEX = 512                   # texture atlas is TEX x TEX pixels

# Atlas bands: (x0, y0, x1, y1, tile_mm).  Only DECAL (tile 0) is addressed by exact pixel boxes.
ATLAS = {
    "POLY": (0, 0, 512, 144, 140.0),
    "STEEL": (0, 144, 512, 272, 110.0),
    "DARK": (0, 272, 512, 368, 90.0),
    "RUBBER": (0, 368, 512, 416, 80.0),
    "ACCENT": (0, 416, 512, 448, 40.0),
    "DECAL": (0, 448, 512, 512, 0.0),
}
# Specular strength per band, baked into the atlas alpha channel (the renderer reads it).
BAND_SPEC = {"POLY": 0.10, "STEEL": 0.85, "DARK": 0.20, "RUBBER": 0.03, "ACCENT": 0.45, "DECAL": 0.08}


# ── small vector helpers (tuples) ───────────────────────────────────────────────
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


# ── mesh builder ────────────────────────────────────────────────────────────────
class MeshBuilder:
    """Collects triangle faces in parts, bakes crease-angle normals and clean atlas UVs."""

    def __init__(self):
        self.verts = []     # welded positions, mm
        self.normals = []
        self.uvs = []
        self.tris = []      # welded indices
        self._faces = []    # faces of the current part
        self._crease = 35.0
        self._at = None

    # -- parts -----------------------------------------------------------------
    def begin(self, crease=35.0):
        self._faces = []
        self._crease = float(crease)

    def end(self):
        faces = self._faces
        self._faces = []
        if not faces:
            return
        cos_c = math.cos(math.radians(self._crease))
        by_pos = {}
        for fi, f in enumerate(faces):
            for p in f[:3]:
                by_pos.setdefault((round(p[0], 3), round(p[1], 3), round(p[2], 3)), []).append(fi)
        welded = {}
        for fi, (p0, p1, p2, n, area, u0, u1, u2) in enumerate(faces):
            for p, uv in ((p0, u0), (p1, u1), (p2, u2)):
                sx = sy = sz = 0.0
                for oj in by_pos[(round(p[0], 3), round(p[1], 3), round(p[2], 3))]:
                    on = faces[oj][3]
                    if vdot(n, on) >= cos_c:
                        sx += on[0] * faces[oj][4]
                        sy += on[1] * faces[oj][4]
                        sz += on[2] * faces[oj][4]
                nn = vnorm((sx, sy, sz)) if (sx or sy or sz) else n
                key = (round(p[0], 3), round(p[1], 3), round(p[2], 3),
                       round(nn[0], 3), round(nn[1], 3), round(nn[2], 3),
                       round(uv[0], 5), round(uv[1], 5))
                vi = welded.get(key)
                if vi is None:
                    vi = len(self.verts)
                    welded[key] = vi
                    self.verts.append(p)
                    self.normals.append(nn)
                    self.uvs.append(uv)
                self.tris.append(vi)

    # -- faces -----------------------------------------------------------------
    def _proj(self, band, p, n):
        x0, y0, x1, y1, tile = ATLAS[band]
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
        px = x0 + (x1 - x0) * u
        py = y0 + (y1 - y0) * v
        return (px / TEX, py / TEX)

    def face(self, p0, p1, p2, band="POLY", uvs=None, want=None):
        """Add one triangle.  `want` is a direction the face should look toward (winding fix)."""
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
        return len(self.tris) // 3

    def bounds(self):
        xs = [v[0] for v in self.verts]
        ys = [v[1] for v in self.verts]
        zs = [v[2] for v in self.verts]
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
    """Emit a closed convex shape; winding is fixed against the shape's centroid."""
    c = _convex_center(tris)
    for p0, p1, p2 in tris:
        mid = ((p0[0] + p1[0] + p2[0]) / 3.0, (p0[1] + p1[1] + p2[1]) / 3.0, (p0[2] + p1[2] + p2[2]) / 3.0)
        mb.face(p0, p1, p2, band, want=vsub(mid, c))


# ── primitives ──────────────────────────────────────────────────────────────────
def _box_tris(sx, sy, sz, b):
    """Triangles of a box centred at 0 with half-size (sx, sy, sz) and edge bevel b."""
    hx, hy, hz = sx, sy, sz
    if b <= 0.0:
        c = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
             (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
        quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (0, 4, 7, 3), (1, 2, 6, 5)]
        return [(c[a], c[b2], c[c2]) for q in quads for a, b2, c2 in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]
    b = min(b, hx, hy, hz)
    tris = []
    # 6 inset faces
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
    # 12 edge chamfers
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
    # 8 corner triangles
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                tris.append(((sx * hx, sy * (hy - b), sz * (hz - b)),
                             (sx * (hx - b), sy * hy, sz * (hz - b)),
                             (sx * (hx - b), sy * (hy - b), sz * hz)))
    return tris


def add_box(mb, center, size, bevel=0.0, band="POLY", rot=(0.0, 0.0, 0.0), crease=35.0):
    """Beveled box.  `size` is the full size (mm).  `rot` = (rx, ry, rz) degrees about the centre."""
    mb.begin(crease)
    tris = _box_tris(size[0] * 0.5, size[1] * 0.5, size[2] * 0.5, bevel)
    out = []
    for t in tris:
        out.append(tuple(vadd(rotate(p, *rot), center) for p in t))
    _emit_convex(mb, out, band)
    mb.end()


def _frame(axis):
    """Two unit vectors perpendicular to `axis`."""
    a = vnorm(axis)
    ref = (0.0, 1.0, 0.0) if abs(a[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = vnorm(vcross(a, ref))
    return u, vcross(a, u)


def add_cyl(mb, p0, p1, radius, seg=16, band="STEEL", bevel=0.0, crease=38.0, caps=True, radius1=None):
    """Cylinder (optionally tapered) between two points, round cross-section, optional end bevel."""
    mb.begin(crease)
    axis = vsub(p1, p0)
    length = vlen(axis)
    if length < 1e-6:
        mb.end()
        return
    d = vmul(axis, 1.0 / length)
    u, v = _frame(d)
    r1 = radius if radius1 is None else radius1
    b = min(bevel, radius * 0.5, length * 0.25) if bevel > 0 else 0.0
    rings = []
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
    """8-point chamfered rectangle ring: tangent along (cos ang, sin ang), normal (-sin, cos)."""
    tx, ty = math.cos(ang), math.sin(ang)
    nx, ny = -ty, tx
    # local (n = across the depth, z = across the width): 8 corners counter-clockwise in (n, z)
    pts = [(-hd + b, -hw), (hd - b, -hw), (hd, -hw + b), (hd, hw - b),
           (hd - b, hw), (-hd + b, hw), (-hd, hw - b), (-hd, -hw + b)]
    return [(cx + nx * n, cy + ny * n, z) for n, z in pts]


def add_loft(mb, stations, band="POLY", bevel=3.0, crease=40.0, caps=True):
    """Sweep a chamfered rectangle along a curved path.

    stations: list of (cx, cy, angle, half_width_z, half_depth, ...) -> use dict-free tuples
    (cx, cy, angle_rad, half_depth, half_width).  Outside is fixed per quad against the local
    centreline so the curved magazine winds correctly.
    """
    mb.begin(crease)
    hw = stations[0][4]
    b = min(bevel, hw * 0.45, min(s[3] for s in stations) * 0.45)
    rings = [_ring(s[0], s[1], s[2], s[4], s[3], b) for s in stations]
    tris = []
    for a in range(len(rings) - 1):
        ra, rb = rings[a], rings[a + 1]
        ca = (stations[a][0], stations[a][1], 0.0)
        cb = (stations[a + 1][0], stations[a + 1][1], 0.0)
        for i in range(8):
            j = (i + 1) % 8
            quad = [(ra[i], ra[j], rb[j], rb[i])]
            p0, p1, p2, p3 = quad[0]
            mid = ((p0[0] + p1[0] + p2[0] + p3[0]) / 4.0, (p0[1] + p1[1] + p2[1] + p3[1]) / 4.0, 0.0)
            # reference point on the centreline: project mid onto the segment ca..cb
            seg = (cb[0] - ca[0], cb[1] - ca[1])
            sl = seg[0] * seg[0] + seg[1] * seg[1]
            t = max(0.0, min(1.0, ((mid[0] - ca[0]) * seg[0] + (mid[1] - ca[1]) * seg[1]) / sl)) if sl > 0 else 0.0
            ref = (ca[0] + seg[0] * t, ca[1] + seg[1] * t, mid[2])
            want = vsub(mid, ref)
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
    """Flat decal quad facing along its own normal; uv_px = ((x,y),(x,y),(x,y),(x,y)) atlas pixels."""
    mb.begin(5.0)
    uv = tuple((px / TEX, py / TEX) for px, py in uv_px)
    n = vcross(vsub(p1, p0), vsub(p2, p0))
    mb.face(p0, p1, p2, "DECAL", (uv[0], uv[1], uv[2]), want=vnorm(n))
    mb.face(p0, p2, p3, "DECAL", (uv[0], uv[2], uv[3]), want=vnorm(n))
    mb.end()


# ── texture atlas ───────────────────────────────────────────────────────────────
def _g(*rows):
    assert len(rows) == 7 and all(len(r) == 5 for r in rows), rows
    return rows


FONT = {
    "A": _g(".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": _g("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": _g(".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": _g("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": _g("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": _g("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": _g(".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": _g("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": _g("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": _g("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": _g("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": _g("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": _g("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": _g("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": _g(".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": _g("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": _g(".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": _g("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": _g(".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": _g("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": _g("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": _g("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": _g("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "X": _g("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": _g("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": _g("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": _g(".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": _g("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": _g(".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": _g("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": _g("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": _g("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": _g(".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": _g("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": _g(".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": _g(".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    "-": _g(".....", ".....", ".....", "#####", ".....", ".....", "....."),
    ".": _g(".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    "x": _g(".....", ".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#"),
    "/": _g("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "#": _g(".#.#.", ".#.#.", "#####", ".#.#.", "#####", ".#.#.", ".#.#."),
    " ": _g(".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def _glyph(ch):
    return FONT.get(ch, FONT[" "])


def draw_text(rgba, x, y, text, scale, color, size=TEX):
    """Blit 5x7 bitmap text into an RGBA bytearray; returns the pixel width used."""
    cx = x
    for ch in text:
        g = _glyph(ch)
        for ry in range(7):
            for rx in range(5):
                if g[ry][rx] == "#":
                    for dy in range(scale):
                        for dx in range(scale):
                            px, py = cx + rx * scale + dx, y + ry * scale + dy
                            if 0 <= px < size and 0 <= py < size:
                                o = (py * size + px) * 4
                                rgba[o:o + 3] = bytes(color)
        cx += 6 * scale
    return cx - x


def text_width(text, scale):
    return len(text) * 6 * scale - scale


def _h2(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _vnoise(u, v, freq, seed, period=48):
    """Tileable value noise in [0,1]; (u,v) tile coordinates in [0,1)."""
    x, y = u * freq, v * freq
    ix, iy = int(math.floor(x)), int(math.floor(y))
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    def g(a, b):
        return _h2(a % freq, b % freq, seed)
    v00, v10 = g(ix, iy), g(ix + 1, iy)
    v01, v11 = g(ix, iy + 1), g(ix + 1, iy + 1)
    return (v00 * (1 - fx) + v10 * fx) * (1 - fy) + (v01 * (1 - fx) + v11 * fx) * fy


def _band_color(band, u, v):
    """Colour (r,g,b) 0..255 and spec 0..1 for tile coordinates (u,v) in a band."""
    spec = BAND_SPEC[band]
    if band == "POLY":
        n1 = _vnoise(u, v, 6, 11)
        n2 = _vnoise(u, v, 48, 23)
        speck = 1.0 if _h2(int(u * 512) % 512, int(v * 144) % 144, 7) < 0.012 else 0.0
        base = 49 + 10 * n1 + 6 * n2 + 14 * speck
        return (int(base), int(base + 4), int(base + 9)), spec
    if band == "STEEL":
        streak = _vnoise(u * 0.08, v, 72, 31)
        patch = _vnoise(u, v, 5, 47)
        wear = max(0.0, _vnoise(u, v, 9, 59) - 0.66) * 2.4
        base = 66 + 8 * streak + 10 * patch + 34 * wear
        return (int(base), int(base + 5), int(base + 11)), min(1.0, spec + 0.10 * wear)
    if band == "DARK":
        n = _vnoise(u, v, 24, 71)
        base = 19 + 7 * n
        return (int(base), int(base + 2), int(base + 4)), spec
    if band == "RUBBER":
        n = _vnoise(u, v, 96, 83)
        base = 26 + 10 * n
        return (int(base), int(base + 2), int(base + 3)), spec
    if band == "ACCENT":
        n = _vnoise(u, v, 12, 97)
        return (int(186 + 10 * n), int(98 + 8 * n), int(30 + 5 * n)), spec
    n = _vnoise(u, v, 6, 11)
    return (int(49 + 8 * n), int(53 + 8 * n), int(58 + 8 * n)), BAND_SPEC["POLY"]


def make_atlas():
    """Build the 512x512 RGBA texture atlas: polymer, steel wear, dark, rubber, accent, decals."""
    rgba = bytearray(TEX * TEX * 4)
    rows = [(band, v) for band, (x0, y0, x1, y1, tile) in ATLAS.items() for v in range(y0, y1)]
    for band, py in rows:
        x0, y0, x1, y1, tile = ATLAS[band]
        for px in range(x0, x1):
            if tile > 0:
                u = ((px - x0) / float(x1 - x0))
                vv = ((py - y0) / float(y1 - y0))
                r, g, b = _band_color(band, u, vv)[0]
                sp = int(BAND_SPEC[band] * 255)
            else:
                r, g, b = _band_color("DECAL", 0.0, 0.0)[0]
                sp = int(BAND_SPEC["DECAL"] * 255)
            o = (py * TEX + px) * 4
            rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3] = r, g, b, sp
    white = (226, 229, 232)
    amber = (214, 132, 48)
    # main receiver decal box: pixels x 0..176, y 449..499 (176 x 50)
    draw_text(rgba, 8, 453, "ZENITH AR-9", 2, white)
    draw_text(rgba, 8, 474, "FRONTBORNE ARMS  5.56x45", 1, (170, 176, 182))
    draw_text(rgba, 8, 487, "SER ZB-004217", 1, (150, 156, 162))
    # accent chevron logo at x 198..240, y 452..492 (two stacked stripes)
    for i in range(16):
        for t in range(4):
            for px, py in ((200 + i, 462 + i + t), (231 - i, 462 + i + t)):
                o = (py * TEX + px) * 4
                rgba[o], rgba[o + 1], rgba[o + 2] = amber
    # magazine calibre decal: pixels x 260..284, y 452..460
    draw_text(rgba, 260, 452, "5.56", 1, white)
    return bytes(rgba)


# ── image writers ───────────────────────────────────────────────────────────────
def opaque_atlas(atlas, width, height):
    """Copy of the atlas with alpha forced to 255 (the renderer keeps the spec map in alpha)."""
    buf = bytearray(atlas)
    buf[3::4] = b"\xff" * (width * height)
    return buf


def save_texture_png(path, atlas, width, height):
    """Save the atlas as an opaque game texture (alpha = 255)."""
    save_png(path, opaque_atlas(atlas, width, height), width, height)


def save_png(path, rgba, width, height):
    Path(path).write_bytes(sfc.png_encode(width, height, bytes(rgba)))


def save_png_q(path, rgba, width, height, bits=6):
    """PNG for previews: channels rounded to `bits` levels so the file stays small in git."""
    step = 256 >> bits
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        row = bytearray(rgba[y * stride:(y + 1) * stride])
        for i in range(0, stride, 4):
            for c in range(3):
                v = row[i + c] + step // 2
                row[i + c] = (v & ~(step - 1)) if v < 256 else 255 & ~(step - 1)
        raw += row
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    Path(path).write_bytes(blob)
    return blob


def save_png_pal(path, rgba, width, height, colors=64):
    """Indexed-colour PNG for previews: median-cut palette + zlib, so previews stay tiny in git."""
    # sample pixels for the palette
    samples = []
    step = max(1, (width * height) // 20000)
    for i in range(0, width * height, step):
        o = i * 4
        samples.append((rgba[o], rgba[o + 1], rgba[o + 2]))

    def box_stats(box):
        rs = [p[0] for p in box]
        gs = [p[1] for p in box]
        bs = [p[2] for p in box]
        return (max(rs) - min(rs), max(gs) - min(gs), max(bs) - min(bs))

    boxes = [samples]
    while len(boxes) < colors:
        best, best_rng, best_ax = -1, -1, 0
        for bi, box in enumerate(boxes):
            if len(box) < 2:
                continue
            r = box_stats(box)
            ax = 0 if r[0] >= r[1] and r[0] >= r[2] else (1 if r[1] >= r[2] else 2)
            if r[ax] > best_rng:
                best, best_rng, best_ax = bi, r[ax], ax
        if best < 0 or best_rng <= 0:
            break
        box = boxes[best]
        box = sorted(box, key=lambda p: p[best_ax])
        mid = len(box) // 2
        boxes[best:best + 1] = [box[:mid], box[mid:]]
    palette = []
    for box in boxes:
        n = float(len(box))
        palette.append((int(sum(p[0] for p in box) / n), int(sum(p[1] for p in box) / n), int(sum(p[2] for p in box) / n)))
    while len(palette) < 2:
        palette.append((0, 0, 0))
    cache = {}
    idx = bytearray(width * height)
    for i in range(width * height):
        o = i * 4
        key = (rgba[o] >> 3, rgba[o + 1] >> 3, rgba[o + 2] >> 3)
        ci = cache.get(key)
        if ci is None:
            r, g, b = rgba[o], rgba[o + 1], rgba[o + 2]
            bd, ci = 1 << 30, 0
            for pi, (pr, pg, pb) in enumerate(palette):
                d = (r - pr) * (r - pr) + (g - pg) * (g - pg) + (b - pb) * (b - pb)
                if d < bd:
                    bd, ci = d, pi
            cache[key] = ci
        idx[i] = ci
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw += idx[y * width:(y + 1) * width]

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    plte = b"".join(bytes(c) for c in palette)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"PLTE", plte) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    Path(path).write_bytes(blob)
    return blob


def save_tga(path, rgba, width, height):
    """Uncompressed 24-bit TGA, bottom-up (the layout the game's TGA loader reads)."""
    out = bytearray(struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, width, height, 24, 0x20))
    for y in range(height - 1, -1, -1):
        row = rgba[y * width * 4:(y + 1) * width * 4]
        for x in range(width):
            o = x * 4
            out += bytes((row[o + 2], row[o + 1], row[o]))
    Path(path).write_bytes(bytes(out))


# ── game model (LMA) + OBJ / GLB ────────────────────────────────────────────────
def to_lma(mb, gun_id, muzzle_mm, eject_mm, material="EMFX Default", layer=None):
    """Build the LMA dict from a MeshBuilder (native units, one mesh node SF_B_root)."""
    s = 1.0 / MM_PER_UNIT
    layer = layer or f"sf_a_g_{gun_id}"
    nodes = [
        {"name": "SF_B_root", "parent": "", "pos": (0.0, 0.0, 0.0), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)},
        {"name": "flame", "parent": "SF_B_root", "pos": tuple(c * s for c in muzzle_mm), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)},
        {"name": "cartridge", "parent": "SF_B_root", "pos": tuple(c * s for c in eject_mm), "rot": (0.0, 0.0, 0.0, 1.0), "scale": (1.0, 1.0, 1.0)},
    ]
    verts = [{"original": i, "pos": (p[0] * s, p[1] * s, p[2] * s), "normal": n, "uv": mb.uvs[i]}
             for i, (p, n) in enumerate(zip(mb.verts, mb.normals))]
    sub = {"material": 0, "vertices": verts, "indices": list(mb.tris)}
    return {
        "kind": "LMA", "nodes": nodes,
        "materials": [{"name": material, "layers": [layer]}],
        "meshes": [{"node": 0, "original_vertices": len(verts), "submeshes": [sub]}],
        "motion": [],
    }


def write_lma_file(m, path):
    blob = sfc.write_lma(m)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(blob)
    return blob


def write_obj_glb(m, out_dir, name, texture_uri):
    """Write <name>.obj/.mtl/.glb (metres = native units x 0.233/100) through the Dev Console."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    scale = GUN_CM_PER_UNIT / 100.0
    m2 = {"kind": "LMA", "nodes": m["nodes"], "materials": m["materials"], "meshes": m["meshes"], "motion": []}
    obj, mtl = sfg.export_obj(m2, out, name, scale)
    sfg.export_gltf(m2, out, name, scale, {0: texture_uri})
    return obj, out / f"{name}.glb"
