"""Preview images: a labelled contact sheet of every texture, and three small ray-traced mock-ups
(a wall corner, an open floor, a sky panorama cut from the generated cube faces)."""
from __future__ import annotations

import math

from . import noise as nz
from . import png
from .materials import SHEET_ORDER
from .sky import SKY_FACES, SKY_ORDER, Dome, sky_faces

TAU = 2.0 * math.pi


class Tex:
    """A texture with a small mip pyramid for quick sampling."""

    def __init__(self, rgb, N):
        self.N = N
        self.levels = [rgb]
        size = N
        cur = rgb
        while size > 8:
            size //= 2
            cur = png.downsample_to(cur, size * 2, size)
            self.levels.append(cur)

    def _at(self, lvl, u, v):
        L = self.levels[lvl]
        S = self.N >> lvl
        x = int(u * S) % S
        y = int(v * S) % S
        i = (y * S + x) * 3
        return L[i], L[i + 1], L[i + 2]

    def sample(self, u, v, lod=0.0):
        if lod <= 0.0:
            return self._at(0, u, v)
        li = int(lod)
        if li >= len(self.levels) - 1:
            return self._at(len(self.levels) - 1, u, v)
        f = lod - li
        if f > 0.6:
            li += 1
        return self._at(li, u, v)


def _normalize(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / L, v[1] / L, v[2] / L)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


# ── A tiny ray tracer for a few axis-aligned rectangles and boxes ────────────────────────────
def render(W, H, eye, target, fov_deg, sky, prims, sun, ground_y=0.0, ground_tex=None,
           ground_rule=None, ground_tile=6.0, fog=0.0, ss=2, exposure=1.0):
    """prims: list of dicts kind='rect' or 'box' with a material key and tile metres.
    ground_tex: Tex for the y=ground_y plane; ground_rule(x, z, z_road) -> (Tex, tile) overrides."""
    fwd = _normalize((target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]))
    right = _normalize(_cross((0.0, 1.0, 0.0), fwd))
    up = _cross(fwd, right)
    tan_v = math.tan(math.radians(fov_deg) * 0.5)
    tan_h = tan_v * (W / H)
    L = _normalize(sun)
    sdx, sdy, sdz = L
    rgb = bytearray(W * H * 3)
    inv = 1.0 / (ss * ss)
    for py in range(H):
        row = py * W
        for px in range(W):
            ar = ag = ab = 0.0
            for sy in range(ss):
                vy = (1.0 - 2.0 * ((py + (sy + 0.5) / ss) / H)) * tan_v
                for sx in range(ss):
                    vx = (2.0 * ((px + (sx + 0.5) / ss) / W) - 1.0) * tan_h
                    dx = fwd[0] + right[0] * vx + up[0] * vy
                    dy = fwd[1] + right[1] * vx + up[1] * vy
                    dz = fwd[2] + right[2] * vx + up[2] * vy
                    dlen = math.sqrt(dx * dx + dy * dy + dz * dz)
                    dx /= dlen
                    dy /= dlen
                    dz /= dlen
                    best_t = 1e9
                    best_n = None
                    best_tex = None
                    best_u = best_v = 0.0
                    best_tile = 1.0
                    # ground plane
                    if dy < -1e-5:
                        t = (ground_y - eye[1]) / dy
                        if 0 < t < best_t:
                            hx = eye[0] + dx * t
                            hz = eye[2] + dz * t
                            if ground_tex is not None:
                                best_t = t
                                best_n = (0.0, 1.0, 0.0)
                                best_tex = ground_tex
                                best_u = hx
                                best_v = hz
                                best_tile = ground_tile
                    for pr in prims:
                        if pr["kind"] == "rect":
                            n = pr["normal"]
                            den = dx * n[0] + dy * n[1] + dz * n[2]
                            if abs(den) < 1e-6 or den > 0:
                                continue
                            t = ((pr["at"] - (eye[0] * n[0] + eye[1] * n[1] + eye[2] * n[2])) / den)
                            if not (0 < t < best_t):
                                continue
                            hx = eye[0] + dx * t
                            hy = eye[1] + dy * t
                            hz = eye[2] + dz * t
                            ax = pr["axis"]
                            h = (hx, hy, hz)[ax]
                            if h < pr["min"] or h > pr["max"]:
                                continue
                            # the two in-plane axes
                            b1 = (ax + 1) % 3
                            b2 = (ax + 2) % 3
                            best_t = t
                            best_n = n
                            best_tex = pr["tex"]
                            best_u = (hx, hy, hz)[b1]
                            best_v = (hx, hy, hz)[b2]
                            best_tile = pr["tile"]
                        else:
                            mn = pr["min"]
                            mx = pr["max"]
                            t0 = -1e9
                            t1 = 1e9
                            nrm = (0.0, 1.0, 0.0)
                            for k in range(3):
                                if abs((dx, dy, dz)[k]) < 1e-9:
                                    if eye[k] < mn[k] or eye[k] > mx[k]:
                                        t0 = 1e9
                                        break
                                    continue
                                inv_d = 1.0 / (dx, dy, dz)[k]
                                a = (mn[k] - eye[k]) * inv_d
                                b = (mx[k] - eye[k]) * inv_d
                                sign = -1.0
                                if a > b:
                                    a, b = b, a
                                    sign = 1.0
                                if a > t0:
                                    t0 = a
                                    nrm = [0.0, 0.0, 0.0]
                                    nrm[k] = sign
                                    nrm = tuple(nrm)
                                if b < t1:
                                    t1 = b
                            if t0 > t1 or t0 <= 0 or t0 >= best_t:
                                continue
                            t = t0
                            hx = eye[0] + dx * t
                            hy = eye[1] + dy * t
                            hz = eye[2] + dz * t
                            best_t = t
                            best_n = nrm
                            best_tex = pr["tex"]
                            best_tile = pr["tile"]
                            if best_n[1] != 0.0:
                                best_u, best_v = hx, hz
                            elif best_n[0] != 0.0:
                                best_u, best_v = hz, hy
                            else:
                                best_u, best_v = hx, hy
                    if best_n is None:
                        col = sky.sample_dir(dx, dy, dz)
                    else:
                        lod = 0.0
                        if best_t > 700.0:
                            lod = (best_t - 700.0) / 900.0
                        if best_tex is not None:
                            tr, tg, tb = best_tex.sample(best_u / best_tile, best_v / best_tile, lod)
                        else:
                            tr, tg, tb = 128, 128, 128
                        ndl = best_n[0] * sdx + best_n[1] * sdy + best_n[2] * sdz
                        if ndl < 0.0:
                            ndl = 0.0
                        shade = 0.40 + 0.78 * ndl
                        # a touch of sky fill from the other side, and warm bounce off the floor
                        fill = 0.20 * (0.5 - 0.5 * ndl)
                        r = tr * shade * 1.20 + 255 * fill * 0.55
                        g = tg * shade * 1.20 + 255 * fill * 0.62
                        b = tb * shade * 1.20 + 255 * fill * 0.72
                        if best_n[1] < 0.5 and best_n[1] > -0.5:
                            # slight warm bounce near the floor
                            bnc = max(0.0, 1.0 - 1.4 / (1.0 + max(0.0, (eye[1] + dy * best_t - ground_y))))
                            r += 26 * bnc
                            g += 20 * bnc
                            b += 12 * bnc
                        if fog > 0.0:
                            f = 1.0 - math.exp(-(best_t * fog) ** 2)
                            if f > 0.0:
                                fc = sky.sample_dir(dx, 0.03, dz)
                                r = r + (fc[0] - r) * f
                                g = g + (fc[1] - g) * f
                                b = b + (fc[2] - b) * f
                        col = (r, g, b)
                    ar += col[0]
                    ag += col[1]
                    ab += col[2]
            o = (row + px) * 3
            r = ar * inv * exposure
            g = ag * inv * exposure
            b = ab * inv * exposure
            rgb[o] = 255 if r > 255 else 0 if r < 0 else int(r)
            rgb[o + 1] = 255 if g > 255 else 0 if g < 0 else int(g)
            rgb[o + 2] = 255 if b > 255 else 0 if b < 0 else int(b)
    return rgb


def _rect(at, axis, lo, hi, tex, tile, normal):
    return dict(kind="rect", at=at, axis=axis, min=lo, max=hi, tex=tex, tile=tile, normal=normal)


def _box(mn, mx, tex, tile):
    return dict(kind="box", min=mn, max=mx, tex=tex, tile=tile)


# ── Contact sheet ────────────────────────────────────────────────────────────────────────────
def contact_sheet(out_path, textures, sky_thumbs, N=512, cols=8, thumb=72, colours=72):
    items = [(name, textures[name]) for name in SHEET_ORDER if name in textures]
    items += [(f"sky {name}", rgb) for name, rgb in sky_thumbs]
    rows = (len(items) + cols - 1) // cols
    head = 24
    lab = 12
    pad = 8
    W = pad + cols * (thumb + pad)
    H = head + rows * (thumb + lab + pad) + pad
    rgb = bytearray(W * H * 3)
    png.fill_rect(rgb, W, H, 0, 0, W, H, (22, 24, 28))
    png.draw_text(rgb, W, H, pad, 8, "FRONTBORNE TEXTURE PACK - 512X512 SEAMLESS - DXT1 MIPS", (228, 230, 234))
    for idx, (name, src) in enumerate(items):
        cx = pad + (idx % cols) * (thumb + pad)
        cy = head + (idx // cols) * (thumb + lab + pad)
        th = png.downsample_to(src, N, thumb)
        png.fill_rect(rgb, W, H, cx - 1, cy - 1, cx + thumb + 1, cy + thumb + 1, (70, 74, 82))
        for y in range(thumb):
            o = ((cy + y) * W + cx) * 3
            s = y * thumb * 3
            rgb[o:o + thumb * 3] = th[s:s + thumb * 3]
        png.draw_text(rgb, W, H, cx, cy + thumb + 2, name.replace("_", " "), (196, 200, 206))
    return png.write_png(out_path, W, H, rgb, colours=colours)


# ── Mock-ups ─────────────────────────────────────────────────────────────────────────────────
def mockup_wall_corner(out_path, textures, dome, N=512, colours=60):
    T = {k: Tex(v, N) for k, v in textures.items()}
    W, H = 576, 324
    prims = [
        # left wall x = -2.2 (brick), facing +x
        _rect(-2.2, 0, -8.0, 2.4, T["wall_brick"], 4.0, (1.0, 0.0, 0.0)),
        # back wall z = -2.2 (concrete), facing +z
        _rect(-2.2, 2, -8.0, 2.4, T["wall_concrete"], 5.0, (0.0, 0.0, 1.0)),
        # a painted container against the back wall
        _box((0.25, 0.0, -2.18), (2.3, 2.2, -1.25), T["cover_container"], 3.0),
        # a sandbag row at the foot of the brick wall
        _box((-2.18, 0.0, 0.2), (-1.5, 0.85, 2.4), T["sandbag"], 1.1),
    ]
    eye = (2.55, 1.62, 2.9)
    target = (-0.9, 1.05, -1.0)
    sun = (0.45, 0.72, 0.52)
    rgb = render(W, H, eye, target, 68.0, dome, prims, sun, ground_y=0.0,
                 ground_tex=T["road"], ground_tile=5.0, fog=0.00035, ss=2, exposure=1.06)
    return png.write_png(out_path, W, H, rgb, colours=colours)


def mockup_floor(out_path, textures, dome, N=512, colours=60):
    T = {k: Tex(v, N) for k, v in textures.items()}
    W, H = 576, 324
    prims = [
        # container across the road
        _box((-4.4, 0.0, -9.5), (-3.2, 2.6, -2.0), T["cover_container2"], 3.0),
        # low sandbag wall in the yard
        _box((0.9, 0.0, -5.2), (3.6, 0.85, -4.4), T["sandbag"], 1.1),
        # corrugated metal shed side
        _box((4.2, 0.0, -9.0), (7.5, 3.2, -3.0), T["wall_metal"], 4.0),
        # brick wall on the far side
        _rect(-7.0, 2, -11.0, 7.5, T["wall_brick"], 4.0, (0.0, 0.0, 1.0)),
    ]
    road = T["road"]
    grass = T["grass"]
    dirt = T["dirt"]

    class _Ground:
        def sample(self, u, v, lod=0.0):
            # u = x, v = z: asphalt road for |x| < 2.4, dirt shoulder, grass beyond
            ax = abs(u)
            if ax < 2.4:
                return road.sample(u / 5.0, v / 5.0, lod)
            if ax < 3.1:
                return dirt.sample(u / 6.0, v / 6.0, lod)
            return grass.sample(u / 8.0, v / 8.0, lod)

    eye = (-0.4, 1.62, 4.2)
    target = (-1.1, 1.15, -8.0)
    sun = (-0.38, 0.70, 0.60)
    rgb = render(W, H, eye, target, 66.0, dome, prims, sun, ground_y=0.0,
                 ground_tex=_Ground(), ground_tile=1.0, fog=0.00028, ss=2, exposure=1.06)
    return png.write_png(out_path, W, H, rgb, colours=colours)


def _face_sample(faces, N, dx, dy, dz):
    ax, ay, az = abs(dx), abs(dy), abs(dz)
    if ax >= ay and ax >= az:
        if dx > 0:
            key = "right.bmp"
            au, bv = -dz / ax, dy / ax
        else:
            key = "left.bmp"
            au, bv = dz / ax, dy / ax
    elif ay >= az:
        if dy > 0:
            key = "top.bmp"
            au, bv = dx / ay, -dz / ay
        else:
            key = "bottom.bmp"
            au, bv = dx / ay, dz / ay
    else:
        if dz > 0:
            key = "front.bmp"
            au, bv = dx / az, dy / az
        else:
            key = "back.bmp"
            au, bv = -dx / az, dy / az
    face = faces[key]
    x = int((au + 1.0) * 0.5 * N) % N
    y = int((1.0 - bv) * 0.5 * N)
    y = 0 if y < 0 else N - 1 if y >= N else y
    i = (y * N + x) * 3
    return face[i], face[i + 1], face[i + 2]


def mockup_sky(out_path, sky_name, faces, N=512, colours=112):
    """360-degree strip cut from the six generated cube faces of one sky (shows the seams)."""
    W, H = 960, 344
    el0, el1 = math.radians(-18.0), math.radians(72.0)
    rgb = bytearray(W * H * 3)
    for py in range(H):
        v = (py + 0.5) / H
        el = el1 + (el0 - el1) * v
        ce, se = math.cos(el), math.sin(el)
        row = py * W
        for px in range(W):
            az = ((px + 0.5) / W - 0.5) * TAU
            r, g, b = _face_sample(faces, N, ce * math.cos(az), se, ce * math.sin(az))
            o = (row + px) * 3
            rgb[o] = r
            rgb[o + 1] = g
            rgb[o + 2] = b
    png.fill_rect(rgb, W, H, 0, 0, W, 22, (16, 18, 22))
    png.draw_text(rgb, W, H, 8, 7, f"SKY {sky_name.upper()} - 360 DEG FROM THE SIX CUBE FACES (RIGHT LEFT TOP BOTTOM BACK FRONT)",
                  (230, 232, 236))
    return png.write_png(out_path, W, H, rgb, colours=colours)
