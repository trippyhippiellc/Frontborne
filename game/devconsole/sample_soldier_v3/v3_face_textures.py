"""Sample soldier v3: face and skin texture painters, split from v3_textures.py.

The face texture is readable at close range: eyes (sclera, iris, pupil, highlight, lash line),
brows, nose, lips, stubble, hair and two-tone camo paint.  Skin is the plain forearm / neck map.

Python 3.12 standard library only.
"""
from __future__ import annotations

import math

from v3_lib import Field, clamp8, crisp, hash2i, smoothstep, vnoise


# -- Face (1024) -----------------------------------------------------------------
def tex_face(size, pal):
    """Readable face: skin shading, eyes with lids/lashes/iris/highlight, brows, nose shadow,
    lips, stubble and two-tone camo paint stripes.  u=0.5 is the nose line, v runs from the
    brow (0.3) through the eyes (0.415) to the chin (0.95)."""
    skin, skin_sh, lip, hair = pal["skin"], pal["skin_sh"], pal["lip"], pal["hair"]
    pa, pb = pal["paint_a"], pal["paint_b"]
    f_m = Field(lambda u, v: vnoise(u, v, 9, 3, 2), 96)
    f_p = Field(lambda u, v: vnoise(u, v, 7, 31, 3), 128)
    f_s = Field(lambda u, v: vnoise(u, v, 48, 5, 1), 256)
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    pm, pp, ps = f_m.at, f_p.at, f_s.at
    cx = 0.085                     # eye centre offset from 0.5 (u)
    vy = 0.415                     # eye line (v)
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            n = pm(u, v)
            r, g, b = skin[0] * (0.93 + 0.14 * n), skin[1] * (0.93 + 0.14 * n), skin[2] * (0.93 + 0.14 * n)
            # broad form shading: forehead / cheeks lighter, sides and under-jaw darker
            side = abs(u - 0.5)
            k = smoothstep(0.20, 0.42, side) * 0.45 + smoothstep(0.86, 0.99, v) * 0.30
            r += (skin_sh[0] - r) * k
            g += (skin_sh[1] - g) * k
            b += (skin_sh[2] - b) * k
            # forehead highlight
            kf = (1.0 - smoothstep(0.0, 0.10, abs(v - 0.24))) * (1.0 - smoothstep(0.05, 0.20, side))
            r += 14 * kf
            g += 12 * kf
            b += 10 * kf
            # nose bridge highlight & side shadows
            if 0.38 < v < 0.56:
                dn = abs(u - 0.5)
                if dn < 0.022:
                    r += 16
                    g += 14
                    b += 12
                elif dn < 0.055:
                    kk = (1.0 - (dn - 0.022) / 0.033) * 0.45 * math.sin((v - 0.38) / 0.18 * math.pi)
                    r += (skin_sh[0] - r) * kk
                    g += (skin_sh[1] - g) * kk
                    b += (skin_sh[2] - b) * kk
            # nostrils + tip shadow
            for ex in (-1.0, 1.0):
                dn = math.hypot((u - (0.5 + ex * 0.036)) / 0.020, (v - 0.565) / 0.012)
                if dn < 1.0:
                    k = (1.0 - dn) * 0.85
                    r += (70 - r) * k
                    g += (44 - g) * k
                    b += (34 - b) * k
            # cheekbone highlights and cheek shadow
            for ex in (-1.0, 1.0):
                dcc = math.hypot((u - (0.5 + ex * 0.125)) / 0.07, (v - 0.50) / 0.05)
                if dcc < 1.0:
                    r += 10 * (1.0 - dcc)
                    g += 9 * (1.0 - dcc)
                    b += 8 * (1.0 - dcc)
            # eye sockets (shadow around both eyes) + brows + eyes
            for ex in (-1.0, 1.0):
                ex_c = 0.5 + ex * cx
                ds = math.hypot((u - ex_c) / 0.085, (v - (vy - 0.005)) / 0.048)
                if ds < 1.0:
                    kk = (1.0 - ds) * 0.42
                    r += (skin_sh[0] - r) * kk
                    g += (skin_sh[1] - g) * kk
                    b += (skin_sh[2] - b) * kk
                # eyebrow: arched band
                bu = (u - ex_c) / 0.070
                arch = -0.012 * (1.0 - bu * bu) + 0.004
                bv = (v - (0.378 + arch)) / 0.014
                if abs(bu) < 1.0 and abs(bv) < 1.0 and abs(bu) > 0.05:
                    edge = 1.0 - abs(bv)
                    kk = min(1.0, edge * 3.0) * 0.88
                    r += (hair[0] - r) * kk
                    g += (hair[1] - g) * kk
                    b += (hair[2] - b) * kk
                # eye opening (almond shape)
                eu = (u - ex_c) / 0.044
                lid = 0.020 * max(0.0, 1.0 - eu * eu) ** 0.7
                ev = v - (vy + 0.013 * (u - ex_c) * ex * 2.0)
                if abs(eu) < 1.0 and abs(ev) < lid + 0.004:
                    if abs(ev) < lid:
                        r, g, b = (224, 218, 210)
                        # iris
                        di = math.hypot((u - ex_c) / 0.019, ev / 0.020)
                        if di < 1.0:
                            r, g, b = (86, 104, 112) if di > 0.5 else (52, 66, 78)
                        dp = math.hypot((u - ex_c) / 0.0075, ev / 0.008)
                        if dp < 1.0:
                            r, g, b = (14, 14, 16)
                        hl = math.hypot((u - (ex_c - 0.006)) / 0.004, (ev + 0.005) / 0.004)
                        if hl < 1.0:
                            r, g, b = (250, 250, 250)
                        # upper lid shadow
                        if ev < -lid * 0.55:
                            r *= 0.62
                            g *= 0.62
                            b *= 0.62
                    else:
                        r *= 0.72
                        g *= 0.72
                        b *= 0.72
                # lash line
                if abs(eu) < 1.0 and abs(ev - (-lid - 0.003)) < 0.0045:
                    r *= 0.35
                    g *= 0.35
                    b *= 0.35
                # lower lid crease
                if abs(eu) < 0.9 and abs(ev - (lid + 0.010)) < 0.005:
                    kk = 0.35
                    r += (skin_sh[0] - r) * kk
                    g += (skin_sh[1] - g) * kk
                    b += (skin_sh[2] - b) * kk
            # lips
            lu = (u - 0.5) / 0.072
            if abs(lu) < 1.0:
                lv = v - 0.668 - 0.006 * (lu * lu)
                thick = 0.020 * (1.0 - abs(lu) ** 1.6)
                if abs(lv) < thick:
                    edge = 1.0 - abs(lv) / thick
                    kk = min(1.0, edge * 2.5) * 0.72
                    r += (lip[0] - r) * kk
                    g += (lip[1] - g) * kk
                    b += (lip[2] - b) * kk
                    if lv < 0:
                        r *= 0.86
                        g *= 0.86
                        b *= 0.86
                if abs(lv) < 0.0035:
                    r *= 0.45
                    g *= 0.45
                    b *= 0.45
            # chin shadow + dimple hint
            if abs(u - 0.5) < 0.06 and 0.72 < v < 0.76:
                kk = 0.25 * (1.0 - abs(u - 0.5) / 0.06)
                r += (skin_sh[0] - r) * kk
                g += (skin_sh[1] - g) * kk
                b += (skin_sh[2] - b) * kk
            # jaw/chin lower shadow
            if v > 0.80:
                kk = smoothstep(0.80, 0.97, v) * 0.40
                r += (skin_sh[0] * 0.8 - r) * kk
                g += (skin_sh[1] * 0.8 - g) * kk
                b += (skin_sh[2] * 0.8 - b) * kk
            # stubble on jaw and upper lip
            if v > 0.60 and (v > 0.69 or abs(u - 0.5) > 0.06):
                if v < 0.70 and abs(u - 0.5) < 0.085:
                    pass
                else:
                    st = ps(u * 2.0, v * 2.0)
                    kk = smoothstep(0.60, 0.80, v) * 0.30 * (0.4 + 0.6 * st)
                    r += (hair[0] - r) * kk
                    g += (hair[1] - g) * kk
                    b += (hair[2] - b) * kk
            # hair / sideburns at the far sides and the back of the head
            if side > 0.36 and v < 0.74:
                kk = smoothstep(0.36, 0.45, side)
                strand = 0.72 + 0.55 * pm(u * 3.0, v * 0.35) + 0.12 * math.sin(px * 0.9 + n * 6.0)
                r += (hair[0] * strand - r) * kk
                g += (hair[1] * strand - g) * kk
                b += (hair[2] * strand - b) * kk
            # camo paint: forehead band stripes and cheek streaks (rough masked edges)
            pn = pp(u, v)
            streak = (((u - 0.5) * (1.0 if v < 0.36 else 0.6) + (v - 0.36) * 0.8) % 0.11)
            in_fore = 0.29 < v < 0.345 and 0.34 < u < 0.66 and streak < 0.045
            in_cheek = (0.46 < v < 0.60) and 0.10 < abs(u - 0.5) < 0.22 and (streak < 0.040)
            if (in_fore or in_cheek) and pn > 0.38:
                kk = crisp(pn, 0.40, 0.06)
                c = pa if pn < 0.56 else pb
                r += (c[0] - r) * kk * 0.92
                g += (c[1] - g) * kk * 0.92
                b += (c[2] - b) * kk * 0.92
            grain = (hash2i(px, py, 19) - 0.5) * 7.0
            o = (py * size + px) * 4
            rgba[o] = clamp8(r + grain)
            rgba[o + 1] = clamp8(g + grain)
            rgba[o + 2] = clamp8(b + grain)
            rgba[o + 3] = 255
    return bytes(rgba)


# -- Skin (512) ------------------------------------------------------------------
def tex_skin(size, pal):
    skin, skin_sh = pal["skin"], pal["skin_sh"]
    f_n = Field(lambda u, v: vnoise(u, v, 10, 13, 2), 96)
    f_p = Field(lambda u, v: vnoise(u, v, 40, 17, 1), 128)
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    pn, pp = f_n.at, f_p.at
    at = 0
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            n = pn(u, v)
            sh = 0.90 + 0.18 * n
            r, g, b = skin[0] * sh, skin[1] * sh, skin[2] * sh
            # faint muscle/fold shading
            fold = math.sin(v * 2 * math.pi * 3 + n * 3.0) * 0.5 + 0.5
            k = fold * 0.16
            r += (skin_sh[0] - r) * k
            g += (skin_sh[1] - g) * k
            b += (skin_sh[2] - b) * k
            grain = (pp(u, v) - 0.5) * 10
            rgba[at] = clamp8(r + grain)
            rgba[at + 1] = clamp8(g + grain)
            rgba[at + 2] = clamp8(b + grain)
            rgba[at + 3] = 255
            at += 4
    return bytes(rgba)
