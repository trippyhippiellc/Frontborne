"""Sky backdrops: a tileable cloud dome per sky, cut into the six cube faces the game's world
loader names (right, left, top, bottom, back, front) for each sky folder under sky/<name>/.

Clouds are built from clusters of soft rounded puffs (a cumulus bank: flat shaded base, bright
windward tops) placed on an equirectangular dome, then sampled by direction into the six faces.
"""
from __future__ import annotations

import math
import random

from . import noise as nz

TAU = 2.0 * math.pi
PI = math.pi

# name -> dome style and cloud style
SKIES = {
    "morning": dict(
        zenith=(70, 114, 178), mid=(124, 162, 208), horizon=(242, 216, 186), below=(198, 180, 158),
        sun_az=0.11, sun_el=0.13, glow=(255, 214, 158), glow_str=0.45, glow_pow=5.0,
        coverage=0.46, lit=(255, 247, 236), shade=(154, 164, 190), seed=201, puffs=7),
    "morning2": dict(
        zenith=(92, 126, 170), mid=(154, 176, 204), horizon=(226, 232, 238), below=(204, 212, 220),
        sun_az=0.36, sun_el=0.16, glow=(244, 244, 240), glow_str=0.20, glow_pow=4.0,
        coverage=0.72, lit=(248, 250, 253), shade=(146, 162, 188), seed=207, puffs=10),
    "afternoon": dict(
        zenith=(46, 90, 164), mid=(96, 142, 200), horizon=(198, 216, 232), below=(168, 186, 202),
        sun_az=0.20, sun_el=0.82, glow=(255, 248, 226), glow_str=0.24, glow_pow=5.0,
        coverage=0.40, lit=(255, 255, 255), shade=(154, 170, 198), seed=213, puffs=5),
    "afternoon2": dict(
        zenith=(56, 80, 140), mid=(120, 130, 178), horizon=(248, 186, 126), below=(198, 160, 130),
        sun_az=0.86, sun_el=0.17, glow=(255, 198, 130), glow_str=0.70, glow_pow=4.0,
        coverage=0.50, lit=(255, 224, 186), shade=(146, 134, 164), seed=219, puffs=6),
}

SKY_ORDER = ["morning", "morning2", "afternoon", "afternoon2"]
SKY_FACES = ("right.bmp", "left.bmp", "top.bmp", "bottom.bmp", "back.bmp", "front.bmp")

# cube face: centre, right (image +x), up (image -y)
_FACES = {
    "right": ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
    "left": ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
    "top": ((0, 1, 0), (1, 0, 0), (0, 0, -1)),
    "bottom": ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    "back": ((0, 0, -1), (-1, 0, 0), (0, 1, 0)),
    "front": ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
}


class Dome:
    """Equirectangular sky image (1024 x 512 RGB bytes) for one sky style.
    Row 0 is the nadir (-90 deg elevation), the last row the zenith (+90)."""

    def __init__(self, name):
        self.name = name
        self.style = SKIES[name]
        self.W = 1024
        self.H = 512
        self.rgb = self._render()

    def _render(self):
        st = self.style
        W, H = self.W, self.H
        zr, zg, zb = st["zenith"]
        mr, mg, mb = st["mid"]
        hr, hg, hb = st["horizon"]
        br, bg, bb = st["below"]
        gr, gg, gb = st["glow"]
        gstr = st["glow_str"]
        gpow = st["glow_pow"]
        sax = math.cos(st["sun_az"] * TAU)
        saz = math.sin(st["sun_az"] * TAU)
        sel = math.sin(st["sun_el"])
        cel = math.cos(st["sun_el"])
        sdx, sdy, sdz = sax * cel, sel, saz * cel
        rgb = bytearray(W * H * 3)
        # ── gradient and sun glow ──────────────────────────────────────────────────────────
        for y in range(H):
            v = (y + 0.5) / H
            elev = (v - 0.5) * PI
            se = math.sin(elev)
            ce = math.cos(elev)
            up = se if se > 0.0 else 0.0
            tgrad = up ** 0.55
            row = y * W
            for x in range(W):
                az = (x + 0.5) / W * TAU
                dx, dy, dz = ce * math.cos(az), se, ce * math.sin(az)
                if tgrad < 0.36:
                    k = tgrad / 0.36
                    r = hr + (mr - hr) * k
                    g = hg + (mg - hg) * k
                    b = hb + (mb - hb) * k
                else:
                    k = ((tgrad - 0.36) / 0.64) ** 0.85
                    r = mr + (zr - mr) * k
                    g = mg + (zg - mg) * k
                    b = mb + (zb - mb) * k
                if se < 0.0:
                    k = nz.smoothstep(0.0, 0.35, -se)
                    r = hr + (br - hr) * k
                    g = hg + (bg - hg) * k
                    b = hb + (bb - hb) * k
                cosang = dx * sdx + dy * sdy + dz * sdz
                if cosang > 0.0:
                    gl = (cosang ** gpow) * gstr
                    if gl > 0.001:
                        r += gr * gl
                        g += gg * gl
                        b += gb * gl
                    if cosang > 0.9990:
                        dsc = (cosang - 0.9990) / 0.0010
                        r += 150 * dsc * gstr
                        g += 140 * dsc * gstr
                        b += 110 * dsc * gstr
                o = (row + x) * 3
                rgb[o] = 255 if r > 255 else 0 if r < 0 else int(r)
                rgb[o + 1] = 255 if g > 255 else 0 if g < 0 else int(g)
                rgb[o + 2] = 255 if b > 255 else 0 if b < 0 else int(b)
        # ── clouds: clusters of rounded puffs, unioned by height ───────────────────────────
        cov = st["coverage"]
        Hf = [0.0] * (W * H)
        Lf = [0.0] * (W * H)
        rng = random.Random(st["seed"] * 31 + 7)
        ncl = st["puffs"]
        for _c in range(ncl):
            cu = rng.random()
            # more banks sit low over the horizon than at the zenith (perspective)
            cel = 0.07 + (rng.random() ** 1.35) * 1.15
            cx0 = cu * W
            # dome row from the bottom: row 0 is the nadir, the last row the zenith
            cy0 = (0.5 + cel / PI) * H
            rx0 = (66 + rng.random() * 118) * (1.10 - 0.30 * cov)
            bank_h = 0.62 + rng.random() * 0.38
            npf = 5 + int(rng.random() * 6)
            for _p in range(npf):
                pxc = cx0 + rng.gauss(0.0, 0.82 * rx0)
                pyc = cy0 + rng.gauss(0.0, 0.24 * rx0)
                rx = rx0 * (0.50 + 0.62 * rng.random())
                ry = rx * (0.46 + 0.18 * rng.random())
                hpf = bank_h * (0.72 + 0.38 * rng.random())
                x0 = int(pxc - rx)
                x1 = int(pxc + rx) + 1
                y0 = max(0, int(pyc - ry))
                y1 = min(H - 1, int(pyc + ry) + 1)
                inv_rx = 1.0 / rx
                inv_ry = 1.0 / ry
                for yy in range(y0, y1 + 1):
                    dys = (yy - pyc) * inv_ry
                    dys2 = dys * dys
                    if dys2 >= 1.0:
                        continue
                    row = yy * W
                    for xx in range(x0, x1 + 1):
                        dxs = (xx - pxc) * inv_rx
                        d2 = dxs * dxs + dys2
                        if d2 < 1.0:
                            v = 1.0 - d2
                            hg2 = v * v * hpf
                            k = row + (xx % W)
                            if hg2 > Hf[k]:
                                Hf[k] = hg2
                                # rounded shading: upper-left side toward the sun is bright
                                Lf[k] = 0.56 - 0.52 * (dxs * 0.42 + dys * 0.86)
        lit = st["lit"]
        shade = st["shade"]
        # a tiling detail field that frays the cloud edges (turns soft puffs into ragged vapour)
        ctex = nz.fbm(512, 14, 3, st["seed"] + 13)
        for y in range(H):
            v = (y + 0.5) / H
            elev = (v - 0.5) * PI
            se = math.sin(elev)
            if se <= 0.004:
                continue
            hfade = nz.smoothstep(0.008, 0.16, se)
            row = y * W
            for x in range(W):
                k = row + x
                hg2 = Hf[k]
                if hg2 <= 0.015:
                    continue
                tx = (x * 512 // W) & 511
                ty = (y * 512 // H) & 511
                hg2 = hg2 + (ctex[ty * 512 + tx] - 0.5) * 0.30 * (1.0 - min(1.0, hg2))
                if hg2 <= 0.015:
                    continue
                a = nz.smoothstep(0.03, 0.60, hg2) * hfade * 0.95
                lum = nz.clamp(0.24 + Lf[k] * 0.82 + hg2 * 0.30)
                c0 = shade[0] + (lit[0] - shade[0]) * lum
                c1 = shade[1] + (lit[1] - shade[1]) * lum
                c2 = shade[2] + (lit[2] - shade[2]) * lum
                o = k * 3
                rgb[o] = int(rgb[o] + (c0 - rgb[o]) * a)
                rgb[o + 1] = int(rgb[o + 1] + (c1 - rgb[o + 1]) * a)
                rgb[o + 2] = int(rgb[o + 2] + (c2 - rgb[o + 2]) * a)
        return rgb

    def sample_uv(self, u, v):
        """Bilinear sample; u wraps in x, v clamps."""
        W, H = self.W, self.H
        fx = (u % 1.0) * W - 0.5
        fy = nz.clamp(v) * (H - 1)
        x0 = int(math.floor(fx))
        y0 = int(math.floor(fy))
        tx = fx - x0
        ty = fy - y0
        x0 %= W
        x1 = (x0 + 1) % W
        y1 = min(H - 1, y0 + 1)
        rgb = self.rgb
        i00 = (y0 * W + x0) * 3
        i10 = (y0 * W + x1) * 3
        i01 = (y1 * W + x0) * 3
        i11 = (y1 * W + x1) * 3
        out = []
        for c in range(3):
            a = rgb[i00 + c] + (rgb[i10 + c] - rgb[i00 + c]) * tx
            b = rgb[i01 + c] + (rgb[i11 + c] - rgb[i01 + c]) * tx
            out.append(a + (b - a) * ty)
        return out

    def sample_dir(self, dx, dy, dz):
        az = math.atan2(dz, dx) / TAU
        elev = math.atan2(dy, math.hypot(dx, dz))
        return self.sample_uv(az, 0.5 + elev / PI)


def sky_faces(name, N=512):
    """Six cube faces (dict face name -> RGB bytes N*N*3) cut from the sky dome."""
    dome = Dome(name)
    out = {}
    for face in SKY_FACES:
        key = face.split(".")[0]
        c, r, up = _FACES[key]
        rgb = bytearray(N * N * 3)
        for py in range(N):
            cv = (py + 0.5) / N
            bv = 1.0 - 2.0 * cv
            row = py * N
            for px in range(N):
                cu = (px + 0.5) / N
                au = 2.0 * cu - 1.0
                dx = c[0] + r[0] * au + up[0] * bv
                dy = c[1] + r[1] * au + up[1] * bv
                dz = c[2] + r[2] * au + up[2] * bv
                col = dome.sample_dir(dx, dy, dz)
                o = (row + px) * 3
                rgb[o] = 255 if col[0] > 255 else 0 if col[0] < 0 else int(col[0])
                rgb[o + 1] = 255 if col[1] > 255 else 0 if col[1] < 0 else int(col[1])
                rgb[o + 2] = 255 if col[2] > 255 else 0 if col[2] < 0 else int(col[2])
        out[face] = rgb
    return out
