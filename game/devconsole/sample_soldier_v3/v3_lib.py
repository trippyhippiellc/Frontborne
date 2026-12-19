"""Sample soldier v3 toolkit: vector maths, the skinned mesh builder (Body), tileable noise
fields for the texture painters, and PNG save helpers (full colour or palette-quantized).

Python 3.12 standard library only.  The mesh frame is the game's model frame: +Y up, the
character faces -Z, +X is the character's left, 1 unit = 0.5 cm.
"""
from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))

import sfcore as core  # noqa: E402
import sfmodel as sm  # noqa: E402


# ── Small vector helpers ────────────────────────────────────────────────────────
def vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def vmul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def vdot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def vcross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def vlen(a): return math.sqrt(vdot(a, a))


def vnorm(a):
    l = vlen(a)
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 1.0, 0.0)


def vlerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def sgn(v):
    return -1.0 if v < 0 else 1.0


def frame_of(tangent, ref=(0.0, 0.0, 1.0)):
    """Orthonormal (R, F) across a tangent: R across the body (near +/-X), F depth (near +Z)."""
    t = vnorm(tangent)
    r = vcross(ref, t)
    if vlen(r) < 0.2:
        r = vcross((0.0, 1.0, 0.0), t)
    r = vnorm(r)
    f = vnorm(vcross(t, r))
    return r, f


# ── Mesh accumulation ───────────────────────────────────────────────────────────
class Body:
    """One skinned mesh.  `materials` is the look's material table; index 0 is the empty
    placeholder real files carry and the submeshes use 1..len(materials)-1."""

    def __init__(self, nodes, materials):
        self.nodes = nodes
        self.materials = list(materials)
        self.index = {n["name"]: i for i, n in enumerate(nodes)}
        self.subs = {mi: {"material": mi, "vertices": [], "indices": []} for mi in range(1, len(self.materials))}
        self.orig = {}          # rounded position -> original vertex id
        self.skin = []          # per original vertex: [[bone index, weight], ...]
        self.part_tris = {}

    def _orig_for(self, pos, weights):
        key = (round(pos[0], 4), round(pos[1], 4), round(pos[2], 4))
        oid = self.orig.get(key)
        w = [(self.index[b], float(x)) for b, x in weights if x > 0]
        tot = sum(x for _, x in w) or 1.0
        w = [(b, x / tot) for b, x in w]
        if oid is None:
            oid = len(self.skin)
            self.orig[key] = oid
            self.skin.append(w)
        return oid

    def add_vert(self, mat, pos, nrm, uv, weights):
        oid = self._orig_for(pos, weights)
        v = {"original": oid, "pos": (float(pos[0]), float(pos[1]), float(pos[2])),
             "normal": (float(nrm[0]), float(nrm[1]), float(nrm[2])), "uv": (float(uv[0]), float(uv[1]))}
        verts = self.subs[mat]["vertices"]
        verts.append(v)
        return len(verts) - 1

    def add_surface(self, mat, fn, wfun, nu, nv, closed_u=True, uvfun=None, uv_scale=(1.0, 1.0), part=None):
        """Parametric surface: fn(u, v) -> (pos, hint) with u, v in [0, 1].

        Normals come from finite differences of fn and are flipped to agree with hint."""
        cols = nu + 1
        grid = []
        eps = 1e-3
        for j in range(cols):
            u = j / nu
            uu = u % 1.0 if closed_u else u
            col = []
            for i in range(nv + 1):
                v = i / nv
                p, hint = fn(uu, v)
                if closed_u:
                    pu = fn((uu + eps) % 1.0, v)[0]
                else:
                    pu = fn(min(1.0, uu + eps), v)[0]
                if v + eps <= 1.0:
                    pv = fn(uu, v + eps)[0]
                    dv = vsub(pv, p)
                else:
                    pv = fn(uu, v - eps)[0]
                    dv = vsub(p, pv)
                du = vsub(pu, p)
                n = vcross(du, dv)
                if vlen(n) < 1e-10:
                    n = hint
                n = vnorm(n)
                if vdot(n, hint) < 0:
                    n = vmul(n, -1.0)
                uv = uvfun(u, v, p) if uvfun else (u * uv_scale[0], v * uv_scale[1])
                col.append(self.add_vert(mat, p, n, uv, wfun(u, v)))
            grid.append(col)
        idx = self.subs[mat]["indices"]
        before = len(idx) // 3
        for j in range(nu):
            a = grid[j]
            b = grid[(j + 1) % cols] if closed_u else grid[j + 1]
            for i in range(nv):
                idx += [a[i], a[i + 1], b[i], b[i], a[i + 1], b[i + 1]]
        if part:
            self.part_tris[part] = self.part_tris.get(part, 0) + (len(idx) // 3 - before)

    # ── primitives ──────────────────────────────────────────────────────────────
    def add_tube(self, mat, pts, radii, weights, nu=14, sub=2, cap0=True, cap1=True, power=2.0,
                 uv_scale=(1.0, 1.0), uv_rect=(0.0, 0.0, 1.0, 1.0), uvfun=None, part=None,
                 ref=(0.0, 0.0, 1.0), twist=0.0):
        """Lofted tube through `pts` with (rx, rz) per ring and weights per ring.

        uvfun(u, v, lu, lv, p) gets the wrap coordinate u, the length coordinate v and the
        scaled atlas coordinates lu, lv; without it the UVs land in `uv_rect`."""
        n = len(pts)
        tangents = []
        for i in range(n):
            a = pts[max(0, i - 1)]
            b = pts[min(n - 1, i + 1)]
            tangents.append(vnorm(vsub(b, a)))
        frames = [frame_of(t, ref) for t in tangents]
        x0, y0, x1, y1 = uv_rect

        def at(v):
            t = v * (n - 1)
            i = min(n - 2, int(t)) if n > 1 else 0
            f = t - i if n > 1 else 0.0
            c = vlerp(pts[i], pts[i + 1], f) if n > 1 else pts[0]
            ra = radii[i]
            rb = radii[i + 1] if n > 1 else radii[i]
            rx = ra[0] + (rb[0] - ra[0]) * f
            rz = ra[1] + (rb[1] - ra[1]) * f
            fa, fb = frames[i], frames[min(n - 1, i + 1)]
            r = vnorm(vlerp(fa[0], fb[0], f))
            fr = vnorm(vlerp(fa[1], fb[1], f))
            return c, rx, rz, r, fr, tangents[i]

        def wfun(u, v):
            t = v * (n - 1)
            i = min(n - 2, int(t))
            f = t - i
            wa = dict(weights[i])
            wb = dict(weights[min(n - 1, i + 1)])
            out = {}
            for k in set(wa) | set(wb):
                out[k] = wa.get(k, 0.0) * (1 - f) + wb.get(k, 0.0) * f
            return [(k, x) for k, x in out.items() if x > 1e-6]

        def shp(th):
            return (sgn(math.cos(th)) * abs(math.cos(th)) ** (2.0 / power),
                    sgn(math.sin(th)) * abs(math.sin(th)) ** (2.0 / power))

        def uvfn(u, v, p):
            lu, lv = u * uv_scale[0], v * uv_scale[1]
            if uvfun:
                return uvfun(u, v, lu, lv, p)
            return (x0 + (x1 - x0) * lu, y0 + (y1 - y0) * lv)

        def fn(u, v):
            c, rx, rz, r, fr, _t = at(v)
            cs, sn = shp(2 * math.pi * u + twist)
            p = vadd(c, vadd(vmul(r, rx * cs), vmul(fr, rz * sn)))
            hint = vnorm(vadd(vmul(r, cs / max(rx, 1e-3)), vmul(fr, sn / max(rz, 1e-3))))
            return p, hint

        self.add_surface(mat, fn, wfun, nu, (n - 1) * sub, True, uvfun=uvfn, part=part)
        for which, flag in ((0.0, cap0), (1.0, cap1)):
            if not flag:
                continue
            c, rx, rz, r, fr, t = at(which)
            out_dir = vmul(t, -1.0 if which == 0.0 else 1.0)
            w = wfun(0.0, which)
            uv = uvfn(0.5, which, c)
            ci = self.add_vert(mat, vadd(c, vmul(out_dir, 0.4)), out_dir, uv, w)
            ring = []
            for j in range(nu):
                cs, sn = shp(2 * math.pi * j / nu + twist)
                p = vadd(c, vadd(vmul(r, rx * cs), vmul(fr, rz * sn)))
                ring.append(self.add_vert(mat, p, out_dir, uv, w))
            idx = self.subs[mat]["indices"]
            before = len(idx) // 3
            for j in range(nu):
                a, b = ring[j], ring[(j + 1) % nu]
                idx += [ci, b, a] if which == 0.0 else [ci, a, b]
            if part:
                self.part_tris[part] = self.part_tris.get(part, 0) + (len(idx) // 3 - before)

    def add_ellipsoid(self, mat, center, radii, weights, axes=None, nu=16, nv=10, phi0=-math.pi / 2,
                      phi1=math.pi / 2, power=2.0, uv_rect=(0.0, 0.0, 1.0, 1.0), uv_scale=(1.0, 1.0),
                      part=None, shape=None, uvfun=None):
        """Superellipsoid around `center` with (side, front, up) radii along `axes`."""
        a, b, c = axes if axes else ((1, 0, 0), (0, 0, 1), (0, 1, 0))
        rx, rz, ry = radii
        x0, y0, x1, y1 = uv_rect

        def wfun(u, v):
            return weights

        def fn(u, v):
            th = 2 * math.pi * u
            ph = phi0 + (phi1 - phi0) * v
            cth, sth = math.cos(th), math.sin(th)
            cph, sph = math.cos(ph), math.sin(ph)
            if power != 2.0:
                cs = sgn(cth) * abs(cth) ** (2.0 / power)
                sn = sgn(sth) * abs(sth) ** (2.0 / power)
                cp = sgn(cph) * abs(cph) ** (2.0 / power)
                sp = sgn(sph) * abs(sph) ** (2.0 / power)
            else:
                cs, sn, cp, sp = cth, sth, cph, sph
            drx, drz, dry = shape(th, ph) if shape else (1.0, 1.0, 1.0)
            p = vadd(center, vadd(vmul(a, rx * drx * cs * cp), vadd(vmul(b, rz * drz * sn * cp), vmul(c, ry * dry * sp))))
            hint = vnorm(vadd(vmul(a, cs * cp / max(rx, 1e-3)), vadd(vmul(b, sn * cp / max(rz, 1e-3)), vmul(c, sp / max(ry, 1e-3)))))
            return p, hint

        def uvf(u, v, p):
            if uvfun:
                return uvfun(u, v, p)
            return (x0 + (x1 - x0) * u * uv_scale[0], y0 + (y1 - y0) * v * uv_scale[1])

        self.add_surface(mat, fn, wfun, nu, nv, True, uvfun=uvf, part=part)

    def add_ring(self, mat, center, rx, rz, tube_r, weights, nu=20, nv=6, part=None, axis_y=True, power=2.0,
                 uv_rect=(0.0, 0.0, 1.0, 1.0), uv_scale=(1.0, 1.0)):
        """A torus-like band around the body (belt, helmet band, straps)."""
        def fn(u, v):
            th = 2 * math.pi * u
            ph = 2 * math.pi * v
            cs = sgn(math.cos(th)) * abs(math.cos(th)) ** (2.0 / power)
            sn = sgn(math.sin(th)) * abs(math.sin(th)) ** (2.0 / power)
            ex = vmul((1, 0, 0), rx * cs)
            ez = vmul((0, 0, 1), rz * sn)
            out = vnorm(vadd(vmul((1, 0, 0), cs / max(rx, 1e-3)), vmul((0, 0, 1), sn / max(rz, 1e-3))))
            up = (0.0, 1.0, 0.0) if axis_y else (1.0, 0.0, 0.0)
            base = vadd(center, vadd(ex, ez))
            p = vadd(base, vadd(vmul(out, tube_r * math.cos(ph)), vmul(up, tube_r * math.sin(ph))))
            hint = vnorm(vadd(vmul(out, math.cos(ph)), vmul(up, math.sin(ph))))
            return p, hint

        x0, y0, x1, y1 = uv_rect
        self.add_surface(mat, fn, lambda u, v: weights, nu, nv, True,
                         uvfun=lambda u, v, p: (x0 + (x1 - x0) * u * uv_scale[0], y0 + (y1 - y0) * v * uv_scale[1]),
                         part=part)

    def add_band(self, mat, center, axis, rx, rz, a, b, weights, nu=24, nv=8, power=2.0,
                 uv_rect=(0.0, 0.0, 1.0, 1.0), uv_scale=(1.0, 1.0), part=None, ref=(0.0, 0.0, 1.0)):
        """Closed band around `axis` in the plane perpendicular to it: ellipse (rx, rz) with a
        flat-ish cross-section of radial half-thickness `a` and half-width `b` along the axis."""
        ax = vnorm(axis)
        r, f = frame_of(ax, ref)
        x0, y0, x1, y1 = uv_rect

        def spow(v):
            return sgn(v) * abs(v) ** (2.0 / power)

        def fn(u, v):
            th = 2 * math.pi * u
            ph = 2 * math.pi * v
            cs, sn = spow(math.cos(th)), spow(math.sin(th))
            base = vadd(center, vadd(vmul(r, rx * cs), vmul(f, rz * sn)))
            out = vnorm(vadd(vmul(r, cs / max(rx, 1e-3)), vmul(f, sn / max(rz, 1e-3))))
            cp, sp = spow(math.cos(ph)), spow(math.sin(ph))
            p = vadd(base, vadd(vmul(out, a * cp), vmul(ax, b * sp)))
            hint = vnorm(vadd(vmul(out, cp / max(a, 1e-3)), vmul(ax, sp / max(b, 1e-3))))
            return p, hint

        self.add_surface(mat, fn, lambda u, v: weights, nu, nv, True,
                         uvfun=lambda u, v, p: (x0 + (x1 - x0) * u * uv_scale[0], y0 + (y1 - y0) * v * uv_scale[1]),
                         part=part)

    def add_box(self, mat, center, half, axes, weights, uv_rect=(0.0, 0.0, 1.0, 1.0), part=None, uvfun=None):
        """Crisp box: flat faces with per-face normals and a face-local UV in `uv_rect`."""
        r, f, u = axes
        hr, hf, hu = half
        x0, y0, x1, y1 = uv_rect

        def P(sr, sf, su):
            return vadd(center, vadd(vmul(r, hr * sr), vadd(vmul(f, hf * sf), vmul(u, hu * su))))

        # (normal axis, sign, tangent axis, tangent axis, half tangent, half tangent, flip winding)
        faces = [
            (u, 1.0, r, f, hr, hf, True), (u, -1.0, r, f, hr, hf, False),
            (r, 1.0, f, u, hf, hu, True), (r, -1.0, f, u, hf, hu, False),
            (f, 1.0, r, u, hr, hu, True), (f, -1.0, r, u, hr, hu, False),
        ]
        ax_half = (hr, hf, hu)
        ax_vec = (r, f, u)
        idx = self.subs[mat]["indices"]
        before = len(idx) // 3
        for nax, sgn_, tax, tbx, ha, hb, flip in faces:
            na = ax_vec.index(nax)
            nrm = vmul(nax, sgn_)
            c0 = vadd(center, vmul(nrm, ax_half[na]))
            corners = [(c0, -ha, -hb), (c0, ha, -hb), (c0, ha, hb), (c0, -ha, hb)]
            ids = []
            pts_f = []
            for k, (cc, sa, sb) in enumerate(corners):
                p = vadd(cc, vadd(vmul(tax, sa), vmul(tbx, sb)))
                pts_f.append(p)
                lu, lv = (sa / ha + 1.0) * 0.5, (sb / hb + 1.0) * 0.5
                uv = uvfun(lu, lv) if uvfun else (x0 + (x1 - x0) * lu, y0 + (y1 - y0) * lv)
                ids.append(self.add_vert(mat, p, nrm, uv, weights))
            g = vcross(vsub(pts_f[1], pts_f[0]), vsub(pts_f[2], pts_f[0]))
            if vdot(g, nrm) < 0:
                ids.reverse()
            idx += [ids[0], ids[1], ids[2], ids[0], ids[2], ids[3]]
        if part:
            self.part_tris[part] = self.part_tris.get(part, 0) + (len(idx) // 3 - before)

    def finish(self, node_index):
        submeshes = []
        for mi in range(1, len(self.materials)):
            s = self.subs[mi]
            if s["indices"]:
                submeshes.append({"material": mi, "vertices": s["vertices"], "indices": s["indices"]})
        return {"node": node_index, "original_vertices": len(self.skin), "submeshes": submeshes, "skin": self.skin}


# ── Tileable noise fields (texture painters) ────────────────────────────────────
def hash2i(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n ^= n >> 16
    return (n & 0xFFFFFF) * (1.0 / 16777216.0)


def vnoise(u, v, cells, seed, octaves=3, persistence=0.5):
    """Tileable value noise on [0,1)^2 (lattice wraps at `cells`)."""
    total, amp, norm, c = 0.0, 1.0, 0.0, cells
    for o in range(octaves):
        x, y = u * c, v * c
        ix, iy = math.floor(x), math.floor(y)
        fx, fy = x - ix, y - iy
        fx = fx * fx * (3 - 2 * fx)
        fy = fy * fy * (3 - 2 * fy)
        ixm, iym = ix % c, iy % c
        nx, ny = (ixm + 1) % c, (iym + 1) % c
        sd = seed + o * 131
        a = hash2i(ixm, iym, sd)
        b = hash2i(nx, iym, sd)
        d = hash2i(ixm, ny, sd)
        e = hash2i(nx, ny, sd)
        total += amp * ((a + (b - a) * fx) * (1 - fy) + (d + (e - d) * fx) * fy)
        norm += amp
        amp *= persistence
        c *= 2
    return total / norm


class Field:
    """A tileable scalar field sampled from a low-res grid with bilinear wrap."""

    def __init__(self, fn, n=160):
        self.n = n
        self.d = [0.0] * (n * n)
        for j in range(n):
            v = j / n
            row = j * n
            for i in range(n):
                self.d[row + i] = fn(i / n, v)

    def at(self, u, v):
        n = self.n
        x = u * n
        y = v * n
        ix = math.floor(x)
        iy = math.floor(y)
        fx = x - ix
        fy = y - iy
        ix %= n
        iy %= n
        ix1 = ix + 1 if ix + 1 < n else 0
        iy1 = iy + 1 if iy + 1 < n else 0
        d = self.d
        r0 = iy * n
        r1 = iy1 * n
        a = d[r0 + ix]
        b = d[r0 + ix1]
        c = d[r1 + ix]
        e = d[r1 + ix1]
        return (a + (b - a) * fx) * (1.0 - fy) + (c + (e - c) * fx) * fy


def mixc(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def clamp01(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def crisp(t, edge, width=0.03):
    """Soft step from 0 to 1 across `edge` with band `width` (crisp camo edges)."""
    return clamp01((t - edge) / width + 0.5)


def smoothstep(e0, e1, x):
    t = clamp01((x - e0) / (e1 - e0)) if e1 != e0 else (1.0 if x >= e1 else 0.0)
    return t * t * (3 - 2 * t)


def clamp8(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def encode_tile(fn, size):
    """fn(u, v) -> (r, g, b); returns PNG bytes of a size x size image (tileable if fn wraps)."""
    rgba = bytearray(size * size * 4)
    at = 0
    inv = 1.0 / size
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            r, g, b = fn(u, v, px, py)
            rgba[at] = clamp8(r)
            rgba[at + 1] = clamp8(g)
            rgba[at + 2] = clamp8(b)
            rgba[at + 3] = 255
            at += 4
    return core.png_encode(size, size, bytes(rgba))


def save_png(path, w, h, rgba):
    Path(path).write_bytes(core.png_encode(w, h, rgba))


# ── Palette PNG (for previews under a size budget) ──────────────────────────────
def _encode_palette_png(w, h, idx, palette):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += idx[y * w:(y + 1) * w]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)
    plte = bytes(b for c in palette for b in c[:3])
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"PLTE", plte) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def _median_cut(samples, colors):
    def score(box):
        if len(box) < 2:
            return 0
        rs = [0, 0, 0]
        lo = [255, 255, 255]
        hi = [0, 0, 0]
        for c in box:
            for k in range(3):
                x = c[k]
                if x < lo[k]:
                    lo[k] = x
                if x > hi[k]:
                    hi[k] = x
        return max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) * len(box)
    boxes = [list(samples)]
    while len(boxes) < colors:
        bi = max(range(len(boxes)), key=lambda i: score(boxes[i]))
        box = boxes[bi]
        if len(box) < 2 or score(box) == 0:
            break
        lo = [255, 255, 255]
        hi = [0, 0, 0]
        for c in box:
            for k in range(3):
                if c[k] < lo[k]:
                    lo[k] = c[k]
                if c[k] > hi[k]:
                    hi[k] = c[k]
        ax = max(range(3), key=lambda k: hi[k] - lo[k])
        box.sort(key=lambda c: c[ax])
        mid = len(box) // 2
        boxes[bi] = box[:mid]
        boxes.append(box[mid:])
    pal = []
    for b in boxes:
        n = len(b)
        if not n:
            continue
        pal.append((sum(c[0] for c in b) // n, sum(c[1] for c in b) // n, sum(c[2] for c in b) // n))
    return pal


def quantize_rgba(w, h, rgba, colors, step=5):
    samples = []
    for i in range(0, w * h, step):
        o = i * 4
        samples.append((rgba[o], rgba[o + 1], rgba[o + 2]))
    pal = _median_cut(samples, colors)
    cache = {}
    idx = bytearray(w * h)
    for i in range(w * h):
        o = i * 4
        r, g, b = rgba[o], rgba[o + 1], rgba[o + 2]
        key = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)
        pi = cache.get(key)
        if pi is None:
            best = 1 << 30
            pi = 0
            for k, c in enumerate(pal):
                d = (r - c[0]) ** 2 + (g - c[1]) ** 2 + (b - c[2]) ** 2
                if d < best:
                    best = d
                    pi = k
            cache[key] = pi
        idx[i] = pi
    return bytes(idx), pal


def save_png_budget(path, w, h, rgba, budget=115_000):
    """Write a PNG under `budget` bytes: full colour first, then palette PNGs with fewer colours."""
    data = core.png_encode(w, h, rgba)
    if len(data) <= budget:
        Path(path).write_bytes(data)
        return len(data), "rgba"
    used = 0
    for colors in (256, 192, 128, 96, 64, 48, 32):
        idx, pal = quantize_rgba(w, h, rgba, colors)
        blob = _encode_palette_png(w, h, idx, pal)
        used = len(blob)
        if used <= budget:
            Path(path).write_bytes(blob)
            return used, f"palette{len(pal)}"
    Path(path).write_bytes(blob)
    return used, f"palette{len(pal)}-over-budget"
