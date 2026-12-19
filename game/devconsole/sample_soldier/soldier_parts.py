"""Sample soldier v2, part 1: constants, the mesh builder (Body) and the original procedural
textures.  build_soldier.py imports everything from here and builds the soldier.

Python 3.12 standard library only.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))

import sfcore as core  # noqa: E402
import sfmodel as sm  # noqa: E402

MODEL_NAME = "frontborne_soldier_v2"
TEX_SIZE = 256

# Material table: index 0 is the placeholder real files carry (the game reads the material
# table index-for-index).  Each real material has one layer: its texture stem.
MATERIALS = [
    ("EMFX Default", None),
    ("fb_v2_camo", "fb_v2_camo"),
    ("fb_v2_vest", "fb_v2_vest"),
    ("fb_v2_face", "fb_v2_face"),
    ("fb_v2_skin", "fb_v2_skin"),
    ("fb_v2_helmet", "fb_v2_helmet"),
    ("fb_v2_pads", "fb_v2_pads"),
    ("fb_v2_boots", "fb_v2_boots"),
]
MAT = {name: i for i, (name, _layer) in enumerate(MATERIALS)}
CAMO, VEST, FACE, SKIN, HELMET, PADS, BOOTS = (MAT["fb_v2_" + n] for n in ("camo", "vest", "face", "skin", "helmet", "pads", "boots"))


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
def vlerp(a, b, t): return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
def sgn(v): return -1.0 if v < 0 else 1.0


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
    def __init__(self, nodes):
        self.nodes = nodes
        self.index = {n["name"]: i for i, n in enumerate(nodes)}
        self.subs = {mi: {"material": mi, "vertices": [], "indices": []} for mi in range(1, len(MATERIALS))}
        self.orig = {}          # rounded position -> original vertex id
        self.skin = []          # per original vertex: [[bone, weight], ...]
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
        """Parametric surface: fn(u, v) -> (pos, hint) with u,v in [0,1].

        Normals come from finite differences of fn and are flipped to agree with hint.
        """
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
                pu = fn(uu + eps, v)[0] if closed_u else fn(min(1.0, uu + eps), v)[0]
                if closed_u and uu + eps > 1.0:
                    pu = fn(uu + eps - 1.0, v)[0]
                pv = fn(uu, min(1.0, v + eps))[0]
                du = vsub(pu, p)
                dv = vsub(pv, p)
                if v + eps > 1.0:
                    dv = vsub(p, fn(uu, v - eps)[0])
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
        for j in range(nu if closed_u else nu):
            a = grid[j]
            b = grid[(j + 1) % cols] if closed_u else grid[j + 1]
            for i in range(nv):
                # u around, v along: counter-clockwise seen from outside
                idx += [a[i], a[i + 1], b[i], b[i], a[i + 1], b[i + 1]]
        if part:
            self.part_tris[part] = self.part_tris.get(part, 0) + (len(idx) // 3 - before)

    # ── primitives ──────────────────────────────────────────────────────────────
    def add_tube(self, mat, pts, radii, weights, nu=14, sub=2, cap0=True, cap1=True, power=2.0,
                 uv_scale=(1.0, 1.0), part=None, ref=(0.0, 0.0, 1.0), twist=0.0):
        """Lofted tube through `pts` with (rx, rz) per ring and weights per ring."""
        n = len(pts)
        tangents = []
        for i in range(n):
            a = pts[max(0, i - 1)]
            b = pts[min(n - 1, i + 1)]
            tangents.append(vnorm(vsub(b, a)))
        frames = [frame_of(t, ref) for t in tangents]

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

        def fn(u, v):
            c, rx, rz, r, fr, _t = at(v)
            th = 2 * math.pi * u + twist
            cs = sgn(math.cos(th)) * abs(math.cos(th)) ** (2.0 / power)
            sn = sgn(math.sin(th)) * abs(math.sin(th)) ** (2.0 / power)
            p = vadd(c, vadd(vmul(r, rx * cs), vmul(fr, rz * sn)))
            hint = vnorm(vadd(vmul(r, cs / max(rx, 1e-3)), vmul(fr, sn / max(rz, 1e-3))))
            return p, hint

        self.add_surface(mat, fn, wfun, nu, (n - 1) * sub, True, uv_scale=uv_scale, part=part)
        # caps (a flat fan per end)
        for which, flag in ((0.0, cap0), (1.0, cap1)):
            if not flag:
                continue
            c, rx, rz, r, fr, t = at(which)
            out_dir = vmul(t, -1.0 if which == 0.0 else 1.0)
            w = wfun(0.0, which)
            verts = self.subs[mat]["vertices"]
            uv = (0.0, 0.0) if uv_scale == (1.0, 1.0) else (0.0, which * uv_scale[1])
            ci = self.add_vert(mat, vadd(c, vmul(out_dir, 0.4)), out_dir, uv, w)
            ring = []
            for j in range(nu):
                th = 2 * math.pi * j / nu
                cs = sgn(math.cos(th)) * abs(math.cos(th)) ** (2.0 / power)
                sn = sgn(math.sin(th)) * abs(math.sin(th)) ** (2.0 / power)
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
                      phi1=math.pi / 2, power=2.0, uv_rect=(0.0, 0.0, 1.0, 1.0), part=None, shape=None,
                      uvfun=None):
        """Superellipsoid around `center` with (side, front, up) radii along `axes`."""
        a, b, c = axes if axes else ((1, 0, 0), (0, 0, 1), (0, 1, 0))
        rx, rz, ry = radii

        def wfun(u, v):
            return weights

        def fn(u, v):
            th = 2 * math.pi * u
            ph = phi0 + (phi1 - phi0) * v
            cth, sth = math.cos(th), math.sin(th)
            cph, sph = math.cos(ph), math.sin(ph)
            # superellipsoid: exponent on the latitude and longitude factors
            cs = sgn(cth) * abs(cth) ** (2.0 / power)
            sn = sgn(sth) * abs(sth) ** (2.0 / power)
            cp = sgn(cph) * abs(cph) ** (2.0 / power) if power != 2.0 else cph
            sp = sgn(sph) * abs(sph) ** (2.0 / power) if power != 2.0 else sph
            drx, drz, dry = (shape(th, ph) if shape else (1.0, 1.0, 1.0))
            p = vadd(center, vadd(vmul(a, rx * drx * cs * cp), vadd(vmul(b, rz * drz * sn * cp), vmul(c, ry * dry * sp))))
            hint = vnorm(vadd(vmul(a, cs * cp / max(rx, 1e-3)), vadd(vmul(b, sn * cp / max(rz, 1e-3)), vmul(c, sp / max(ry, 1e-3)))))
            return p, hint

        def uvf(u, v, p):
            if uvfun:
                return uvfun(u, v, p)
            x0, y0, x1, y1 = uv_rect
            return (x0 + (x1 - x0) * u, y0 + (y1 - y0) * v)

        self.add_surface(mat, fn, wfun, nu, nv, True, uvfun=uvf, part=part)

    def add_ring(self, mat, center, rx, rz, tube_r, weights, nu=20, nv=6, part=None, axis_y=True, power=2.0):
        """A torus-like band around the body (belt, helmet band, straps)."""
        def fn(u, v):
            th = 2 * math.pi * u
            ph = 2 * math.pi * v
            cs = sgn(math.cos(th)) * abs(math.cos(th)) ** (2.0 / power)
            sn = sgn(math.sin(th)) * abs(math.sin(th)) ** (2.0 / power)
            # point on the waist/belt ellipse and its outward normal
            ex = vmul((1, 0, 0), rx * cs)
            ez = vmul((0, 0, 1), rz * sn)
            out = vnorm(vadd(vmul((1, 0, 0), cs / max(rx, 1e-3)), vmul((0, 0, 1), sn / max(rz, 1e-3))))
            up = (0.0, 1.0, 0.0) if axis_y else (1.0, 0.0, 0.0)
            base = vadd(center, vadd(ex, ez))
            p = vadd(base, vadd(vmul(out, tube_r * math.cos(ph)), vmul(up, tube_r * math.sin(ph))))
            hint = vnorm(vadd(vmul(out, math.cos(ph)), vmul(up, math.sin(ph))))
            return p, hint

        self.add_surface(mat, fn, lambda u, v: weights, nu, nv, True, part=part)

    def finish(self, node_index):
        submeshes = []
        for mi in range(1, len(MATERIALS)):
            s = self.subs[mi]
            if s["indices"]:
                submeshes.append({"material": mi, "vertices": s["vertices"], "indices": s["indices"]})
        mesh = {"node": node_index, "original_vertices": len(self.skin), "submeshes": submeshes, "skin": self.skin}
        return mesh


# ── Procedural textures (original, generated here; deterministic) ───────────────
def _hash2(x, y, seed):
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n ^= n >> 16
    return (n & 0xFFFFFF) / float(0xFFFFFF)


def _vnoise(x, y, cell, seed):
    x /= cell
    y /= cell
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    fx = fx * fx * (3 - 2 * fx)
    fy = fy * fy * (3 - 2 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix + 1, iy, seed)
    c = _hash2(ix, iy + 1, seed)
    d = _hash2(ix + 1, iy + 1, seed)
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy


def _clamp8(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def _make_tex(fn, size=TEX_SIZE, tile=1.0):
    """fn(u, v) -> (r, g, b) on u,v in [0,1) tileable when fn wraps."""
    rgba = bytearray(size * size * 4)
    at = 0
    for py in range(size):
        v = (py + 0.5) / size
        for px in range(size):
            u = (px + 0.5) / size
            r, g, b = fn(u, v)
            rgba[at:at + 4] = bytes((_clamp8(r), _clamp8(g), _clamp8(b), 255))
            at += 4
    return core.png_encode(size, size, bytes(rgba))


def _tile_noise(u, v, cells, seed, octaves=3):
    """Tileable value noise: wrap the lattice on `cells`."""
    total, amp, norm, c = 0.0, 1.0, 0.0, cells
    for o in range(octaves):
        x, y = u * c, v * c
        ix, iy = math.floor(x) % c, math.floor(y) % c
        fx, fy = x - math.floor(x), y - math.floor(y)
        fx = fx * fx * (3 - 2 * fx)
        fy = fy * fy * (3 - 2 * fy)
        nx, ny = (ix + 1) % c, (iy + 1) % c
        a, b = _hash2(ix, iy, seed), _hash2(nx, iy, seed)
        d, e = _hash2(ix, ny, seed), _hash2(nx, ny, seed)
        total += amp * ((a + (b - a) * fx) * (1 - fy) + (d + (e - d) * fx) * fy)
        norm += amp
        amp *= 0.5
        c *= 2
    return total / norm


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def tex_camo(u, v):
    """Modern four-tone camouflage: dark green, olive, tan, brown blotches."""
    n1 = _tile_noise(u, v, 3, 11)
    n2 = _tile_noise(u, v, 6, 29)
    n3 = _tile_noise(u, v, 12, 47)
    t = n1 * 0.62 + n2 * 0.28 + n3 * 0.10
    dark, olive, tan, brown = (52, 62, 42), (92, 100, 62), (142, 128, 92), (74, 58, 42)
    if t < 0.36:
        c = mix(dark, olive, t / 0.36)
    elif t < 0.50:
        c = mix(olive, brown, (t - 0.36) / 0.14)
    elif t < 0.64:
        c = mix(brown, tan, (t - 0.50) / 0.14)
    else:
        c = mix(tan, olive, min(1.0, (t - 0.64) / 0.22))
    grain = (_hash2(int(u * 256), int(v * 256), 7) - 0.5) * 14
    weave = math.sin(u * 256 * math.pi) * 3 + math.sin(v * 256 * math.pi) * 3
    return c[0] + grain + weave, c[1] + grain + weave, c[2] + grain + weave


def tex_vest(u, v):
    """Olive plate carrier / nylon: MOLLE webbing rows and stitching."""
    base = (78, 82, 60)
    n = _tile_noise(u, v, 16, 5, 2)
    c = mix(base, (92, 96, 70), n)
    row = int(v * 16)
    fy = (v * 16) - row
    if 0.18 < fy < 0.74 and row % 2 == 0:          # webbing strap
        c = mix(c, (66, 70, 52), 0.55)
        if fy < 0.24 or fy > 0.68:                  # stitches at the strap edges
            c = mix(c, (104, 104, 82), 0.6)
    dash = (int(u * 32) % 2 == 0) and abs(fy - 0.46) < 0.06
    if dash:
        c = mix(c, (118, 116, 92), 0.5)
    grain = (_hash2(int(u * 256), int(v * 256), 3) - 0.5) * 10
    return c[0] + grain, c[1] + grain, c[2] + grain


def tex_skin(u, v):
    n = _tile_noise(u, v, 10, 13, 2)
    c = mix((186, 138, 106), (204, 156, 124), n)
    grain = (_hash2(int(u * 256), int(v * 256), 17) - 0.5) * 8
    return c[0] + grain, c[1] + grain, c[2] + grain


def tex_face(u, v):
    """Skin-toned face map. u=0.5 is the nose line, v runs top of head (0) to chin (1)."""
    base = mix((190, 142, 110), (206, 158, 126), _tile_noise(u, v, 8, 23, 2))
    r, g, b = base
    # darker camo paint stripes over the cheeks and forehead (original pattern)
    paint = _tile_noise(u, v, 5, 31)
    band = (v > 0.12 and v < 0.30) or (v > 0.50 and v < 0.62)
    if 0.30 < paint < 0.62 and band:
        r, g, b = mix((r, g, b), (62, 74, 48) if paint < 0.47 else (74, 58, 42), 0.72)
    # brows
    for ex in (0.355, 0.645):
        if abs(v - 0.355) < 0.028 and abs(u - ex) < 0.085:
            k = 1.0 - abs(v - 0.355) / 0.028
            r, g, b = mix((r, g, b), (52, 40, 30), 0.85 * k)
        # eye: white, iris, pupil
        du, dv = (u - ex) / 0.062, (v - 0.405) / 0.032
        d = du * du + dv * dv
        if d < 1.0:
            r, g, b = mix((r, g, b), (226, 220, 212), 0.9)
            if d < 0.42:
                r, g, b = mix((r, g, b), (72, 88, 96), 0.95)
            if d < 0.16:
                r, g, b = mix((r, g, b), (16, 16, 18), 0.97)
        if abs(v - 0.445) < 0.012 and abs(u - ex) < 0.07:   # lower lid shadow
            r, g, b = mix((r, g, b), (140, 100, 80), 0.5)
    # nose sides and nostrils
    if abs(u - 0.5) < 0.075 and 0.36 < v < 0.60:
        k = (1.0 - abs(u - 0.5) / 0.075) * math.sin((v - 0.36) / 0.24 * math.pi)
        r, g, b = mix((r, g, b), (160, 112, 86), 0.5 * k)
    if 0.585 < v < 0.615 and 0.04 < abs(u - 0.5) < 0.075:
        r, g, b = mix((r, g, b), (96, 62, 48), 0.6)
    # mouth
    if abs(v - 0.72) < 0.018 and abs(u - 0.5) < 0.13:
        k = 1.0 - abs(u - 0.5) / 0.13
        r, g, b = mix((r, g, b), (120, 72, 66), 0.85 * (0.5 + 0.5 * k))
    if abs(v - 0.745) < 0.014 and abs(u - 0.5) < 0.10:
        r, g, b = mix((r, g, b), (150, 100, 84), 0.45)
    grain = (_hash2(int(u * 256), int(v * 256), 19) - 0.5) * 6
    return r + grain, g + grain, b + grain


def tex_helmet(u, v):
    """Matte helmet cover: dark olive cloth with weave and worn edges."""
    n = _tile_noise(u, v, 8, 41, 3)
    c = mix((56, 64, 46), (72, 80, 58), n)
    weave = math.sin(u * 256 * math.pi) * 4 + math.sin(v * 256 * math.pi) * 4
    wear = _tile_noise(u, v, 24, 53, 1)
    if wear > 0.72:
        c = mix(c, (96, 98, 80), (wear - 0.72) / 0.28 * 0.6)
    grain = (_hash2(int(u * 256), int(v * 256), 9) - 0.5) * 9
    return c[0] + weave + grain, c[1] + weave + grain, c[2] + weave + grain


def tex_pads(u, v):
    """Dark rubber / nylon for knee pads, gloves, belt and straps."""
    n = _tile_noise(u, v, 12, 61, 2)
    c = mix((36, 38, 40), (58, 60, 62), n)
    ribs = 0.5 + 0.5 * math.sin(v * 256 * 0.35)
    c = mix(c, (30, 32, 34), 0.45 * ribs)
    if (int(u * 64) % 4 == 0) and (v * 64) % 4 < 1.2:     # stitch dots
        c = mix(c, (84, 84, 80), 0.6)
    grain = (_hash2(int(u * 256), int(v * 256), 2) - 0.5) * 8
    return c[0] + grain, c[1] + grain, c[2] + grain


def tex_boots(u, v):
    """Dark leather boots: grain, creases, sole edge along the bottom."""
    n = _tile_noise(u, v, 10, 71, 3)
    c = mix((44, 36, 30), (66, 54, 42), n)
    if v > 0.82:                                         # sole / welt
        c = mix((24, 24, 24), (40, 40, 38), (v - 0.82) / 0.18)
    crease = 0.5 + 0.5 * math.sin(u * 256 * 0.12 + n * 6.0)
    c = mix(c, (32, 26, 22), 0.25 * crease)
    grain = (_hash2(int(u * 256), int(v * 256), 5) - 0.5) * 7
    return c[0] + grain, c[1] + grain, c[2] + grain


TEXTURES = {
    "fb_v2_camo": tex_camo, "fb_v2_vest": tex_vest, "fb_v2_face": tex_face, "fb_v2_skin": tex_skin,
    "fb_v2_helmet": tex_helmet, "fb_v2_pads": tex_pads, "fb_v2_boots": tex_boots,
}
