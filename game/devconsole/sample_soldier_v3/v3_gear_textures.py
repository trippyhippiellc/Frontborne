"""Sample soldier v3: shared gear texture painters (pads / gloves / lens / plastic atlas,
boots atlas and the heavy-look face shield), split from v3_textures.py.

All textures are original, generated from code, deterministic.  The format carries one
diffuse texture per material, so folds, stitching, seams, wear, dirt and light/shadow
relief are painted straight into the colour.

Python 3.12 standard library only.
"""
from __future__ import annotations

import math

from v3_lib import Field, clamp8, crisp, hash2i, smoothstep, vnoise


# -- Pads / gloves / webbing / plastic atlas (1024, shared) ----------------------
def tex_pads(size, pal, seed=50):
    glove, padc, rubber, web, plastic, hi = pal["glove"], pal["glove_pad"], pal["rubber"], pal["web_dark"], pal["plastic"], pal["plastic_hi"]
    stitch = pal["stitch"]
    f_n = Field(lambda u, v: vnoise(u, v, 14, seed + 1, 3), 128)
    f_r = Field(lambda u, v: vnoise(u, v, 30, seed + 2, 2), 160)
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    pn, pr = f_n.at, f_r.at
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            grain = (hash2i(px, py, 23) - 0.5) * 9.0
            if v < 0.50 and u < 0.50:
                # -- tactical glove: woven nylon, panel seams, knuckle pad row, grip dots --
                a, bb = u / 0.50, v / 0.50
                n = pn(u, v)
                r, g, b = glove[0] * (0.82 + 0.34 * n), glove[1] * (0.82 + 0.34 * n), glove[2] * (0.82 + 0.34 * n)
                # fine weave
                wv = 0.5 + 0.5 * math.sin(px * 1.7) * math.sin(py * 1.7)
                r *= 0.92 + 0.14 * wv
                g *= 0.92 + 0.14 * wv
                b *= 0.92 + 0.14 * wv
                # panel seams
                if abs(bb - 0.33) < 0.012 or abs(bb - 0.68) < 0.012 or abs(a - 0.5) < 0.010:
                    r *= 0.60
                    g *= 0.60
                    b *= 0.60
                if abs(abs(bb - 0.33) - 0.022) < 0.007 or abs(abs(bb - 0.68) - 0.022) < 0.007:
                    r += (stitch[0] - r) * 0.55
                    g += (stitch[1] - g) * 0.55
                    b += (stitch[2] - b) * 0.55
                # knuckle armour pads across the middle panel
                if 0.36 < bb < 0.65:
                    for k in range(4):
                        ca = (k + 0.5) / 4.0
                        d = math.hypot((a - ca) / 0.105, (bb - 0.50) / 0.105)
                        if d < 1.0:
                            kk = crisp(d, 0.80, 0.25)
                            r += (padc[0] * (0.85 + 0.25 * (1 - d)) - r) * kk
                            g += (padc[1] * (0.85 + 0.25 * (1 - d)) - g) * kk
                            b += (padc[2] * (0.85 + 0.25 * (1 - d)) - b) * kk
                            if d > 0.72:
                                r *= 0.72
                                g *= 0.72
                                b *= 0.72
                # grip dots on the lower panel (fingers / palm)
                if bb > 0.70:
                    da = (a * 18.0) % 1.0 - 0.5
                    db = ((bb - 0.70) * 22.0) % 1.0 - 0.5
                    if da * da + db * db < 0.07:
                        r *= 0.74
                        g *= 0.74
                        b *= 0.74
                # dust / wear
                kd = crisp(pr(u, v), 0.56, 0.10) * 0.30
                r += (pal["dust"][0] - r) * kd
                g += (pal["dust"][1] - g) * kd
                b += (pal["dust"][2] - b) * kd
            elif v < 0.50:
                # -- hard knee / elbow / shoulder pad shell --
                a, bb = (u - 0.50) / 0.50, v / 0.50
                n = pr(u, v)
                r, g, b = rubber[0] * (0.82 + 0.34 * n), rubber[1] * (0.82 + 0.34 * n), rubber[2] * (0.82 + 0.34 * n)
                # horizontal shell ribs with dark grooves and highlight crests
                rib = math.sin(bb * 2 * math.pi * 7.0)
                if rib > 0.35:
                    k = (rib - 0.35) / 0.65
                    r += (hi[0] - r) * k * 0.55
                    g += (hi[1] - g) * k * 0.55
                    b += (hi[2] - b) * k * 0.55
                elif rib < -0.55:
                    r *= 0.58
                    g *= 0.58
                    b *= 0.58
                # central cap plate
                d = math.hypot((a - 0.5) / 0.30, (bb - 0.52) / 0.30)
                if d < 1.0:
                    kk = crisp(d, 0.86, 0.2)
                    r += (rubber[0] * 1.18 - r) * kk
                    g += (rubber[1] * 1.18 - g) * kk
                    b += (rubber[2] * 1.18 - b) * kk
                    if 0.80 < d < 0.95:
                        r *= 0.55
                        g *= 0.55
                        b *= 0.55
                # scuffs and scratches
                sc = crisp(pr(u * 2.0, v * 2.0), 0.62, 0.05) * 0.45
                if sc > 0:
                    r += (hi[0] - r) * sc
                    g += (hi[1] - g) * sc
                    b += (hi[2] - b) * sc
                # rivets
                for ra, rb in ((0.20, 0.20), (0.80, 0.20), (0.20, 0.84), (0.80, 0.84)):
                    d2 = math.hypot((a - ra) / 0.05, (bb - rb) / 0.05)
                    if d2 < 1.0:
                        kk = crisp(d2, 0.8, 0.3)
                        r += ((hi[0] + 30) - r) * kk
                        g += ((hi[1] + 30) - g) * kk
                        b += ((hi[2] + 30) - b) * kk
            elif v < 0.75 and u < 0.72:
                # -- webbing strap (a along, b across) --
                a, bb = u / 0.72, (v - 0.50) / 0.25
                n = pn(u * 2.0, v * 2.0)
                r, g, b = web[0] * (0.84 + 0.3 * n), web[1] * (0.84 + 0.3 * n), web[2] * (0.84 + 0.3 * n)
                if bb < 0.16 or bb > 0.84:
                    r += (stitch[0] - r) * 0.62
                    g += (stitch[1] - g) * 0.62
                    b += (stitch[2] - b) * 0.62
                rr = math.sin(a * 240.0 * math.pi) * 0.5 + 0.5
                r *= 0.84 + 0.26 * rr
                g *= 0.84 + 0.26 * rr
                b *= 0.84 + 0.26 * rr
                if 0.44 < bb < 0.56:
                    r *= 0.82
                    g *= 0.82
                    b *= 0.82
            elif v < 0.75:
                # -- goggle lens: glossy dark glass with diagonal reflections --
                a, bb = (u - 0.72) / 0.28, (v - 0.50) / 0.25
                r, g, b = 22.0, 34.0, 54.0
                streak = (a * 0.9 + bb * 0.5) % 1.0
                k1 = crisp(1.0 - abs(streak - 0.36) / 0.11, 0.0, 0.6)
                k2 = crisp(1.0 - abs(streak - 0.56) / 0.04, 0.0, 0.6)
                k = min(1.0, k1 * 0.75 + k2 * 0.5)
                r += (150 - r) * k
                g += (192 - g) * k
                b += (232 - b) * k
                edge = min(a, 1.0 - a, bb, 1.0 - bb)
                if edge < 0.10:
                    r *= 0.55
                    g *= 0.55
                    b *= 0.55
                if bb > 0.80:
                    r += (70 - r) * 0.4
                    g += (92 - g) * 0.4
                    b += (126 - b) * 0.4
            else:
                # -- hard plastic / polymer (buckles, holster, rails, NVG mount, goggles frame) --
                a, bb = u, (v - 0.75) / 0.25
                n = pr(u, v)
                r, g, b = plastic[0] * (0.85 + 0.3 * n), plastic[1] * (0.85 + 0.3 * n), plastic[2] * (0.85 + 0.3 * n)
                # moulded slot grid (reads as buckles / rail slots / holster panels)
                sa = (a * 8.0) % 1.0
                sb_ = (bb * 2.0) % 1.0
                if 0.20 < sa < 0.80 and 0.30 < sb_ < 0.70 and (int(a * 8.0) + int(bb * 2.0)) % 2 == 0:
                    k = 0.5
                    r += (hi[0] - r) * k * 0.6
                    g += (hi[1] - g) * k * 0.6
                    b += (hi[2] - b) * k * 0.6
                    if 0.36 < sa < 0.64 and 0.42 < sb_ < 0.58:
                        r *= 0.45
                        g *= 0.45
                        b *= 0.45
                # edge highlight bands
                if sb_ < 0.06 or sb_ > 0.94:
                    r += (hi[0] - r) * 0.5
                    g += (hi[1] - g) * 0.5
                    b += (hi[2] - b) * 0.5
                # scratches
                sc = crisp(pr(u * 3.0, v * 3.0), 0.66, 0.03) * 0.5
                if sc > 0:
                    r += (hi[0] - r) * sc * 0.7
                    g += (hi[1] - g) * sc * 0.7
                    b += (hi[2] - b) * sc * 0.7
            o = (py * size + px) * 4
            rgba[o] = clamp8(r + grain)
            rgba[o + 1] = clamp8(g + grain)
            rgba[o + 2] = clamp8(b + grain)
            rgba[o + 3] = 255
    return bytes(rgba)


# -- Boots atlas (1024, shared) --------------------------------------------------
def tex_boots(size, pal, seed=70):
    leather, ldark, lace, sole, sole_hi, dust = pal["leather"], pal["leather_dark"], pal["lace"], pal["sole"], pal["sole_hi"], pal["dust"]
    f_n = Field(lambda u, v: vnoise(u, v, 12, seed + 1, 3), 128)
    f_c = Field(lambda u, v: vnoise(u, v, 26, seed + 2, 2), 160)
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    pn, pc = f_n.at, f_c.at
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            grain = (hash2i(px, py, 29) - 0.5) * 8.0
            if v < 0.50 and u < 0.50:
                # -- boot leather / nylon upper --
                n = pn(u, v)
                r, g, b = leather[0] * (0.82 + 0.34 * n), leather[1] * (0.82 + 0.34 * n), leather[2] * (0.82 + 0.34 * n)
                # creases
                cr = pc(u, v)
                if cr > 0.56:
                    k = crisp(cr, 0.58, 0.06) * 0.5
                    r += (ldark[0] - r) * k
                    g += (ldark[1] - g) * k
                    b += (ldark[2] - b) * k
                elif cr < 0.40:
                    k = crisp(0.40 - cr, 0.02, 0.06) * 0.35
                    r += 22 * k
                    g += 18 * k
                    b += 14 * k
                # leather grain pores
                gr = math.sin(px * 2.3) * math.sin(py * 2.3)
                r += gr * 4
                g += gr * 4
                b += gr * 4
                # dust low down
                kd = smoothstep(0.55, 0.90, v / 0.50) * 0.25
                r += (dust[0] - r) * kd
                g += (dust[1] - g) * kd
                b += (dust[2] - b) * kd
            elif v < 0.78 and u < 0.25:
                # -- lace panel: tongue + criss-cross laces + eyelets --
                a, bb = u / 0.25, (v - 0.50) / 0.28
                n = pn(u * 2.0, v * 2.0)
                r, g, b = ldark[0] * (0.9 + 0.3 * n), ldark[1] * (0.9 + 0.3 * n), ldark[2] * (0.9 + 0.3 * n)
                row = bb * 8.0
                rf = row - int(row)
                # crossed laces: two diagonal bands per row forming an X
                d1 = abs((a - 0.5) - (rf - 0.5) * 1.1)
                d2 = abs((a - 0.5) + (rf - 0.5) * 1.1)
                if (d1 < 0.075 or d2 < 0.075) and 0.25 < a < 0.75:
                    shade = 1.0 if d1 < d2 else 0.86
                    r, g, b = lace[0] * shade + 18, lace[1] * shade + 16, lace[2] * shade + 14
                    if min(d1, d2) < 0.02:
                        r += 24
                        g += 22
                        b += 18
                # eyelets at both edges
                ey = math.hypot((abs(a - 0.5) - 0.30) / 0.06, (rf - 0.5) / 0.14)
                if ey < 1.0 and 0.10 < a < 0.90:
                    r, g, b = (26, 26, 28) if ey < 0.6 else (120, 112, 96)
                # tongue centre seam
                if abs(a - 0.5) < 0.03:
                    r *= 0.72
                    g *= 0.72
                    b *= 0.72
            elif v < 0.78 and u < 0.50:
                # -- toe / heel cap: scuffed, darker leather with a bright wear edge --
                a, bb = (u - 0.25) / 0.25, (v - 0.50) / 0.28
                n = pn(u * 2.0, v * 2.0)
                r, g, b = leather[0] * 0.74 * (0.8 + 0.34 * n), leather[1] * 0.74 * (0.8 + 0.34 * n), leather[2] * 0.74 * (0.8 + 0.34 * n)
                sc = crisp(pc(u * 2.0, v * 2.0), 0.54, 0.05)
                if sc > 0:
                    k = sc * 0.55
                    r += (leather[0] * 1.25 - r) * k
                    g += (leather[1] * 1.25 - g) * k
                    b += (leather[2] * 1.25 - b) * k
                # damp mud at the bottom edge
                kd = smoothstep(0.60, 1.0, bb) * 0.5
                r += (ldark[0] * 0.8 - r) * kd
                g += (ldark[1] * 0.8 - g) * kd
                b += (ldark[2] * 0.8 - b) * kd
            elif v < 0.76:
                # -- sole side wall: rubber with moulded grooves and mud line --
                a, bb = (u - 0.50) / 0.50, (v - 0.50) / 0.26
                r, g, b = sole[0] * 1.25, sole[1] * 1.25, sole[2] * 1.25
                if int(bb * 10) % 2 == 0:
                    r *= 0.70
                    g *= 0.70
                    b *= 0.70
                if bb < 0.10:
                    r += (sole_hi[0] - r) * 0.55
                    g += (sole_hi[1] - g) * 0.55
                    b += (sole_hi[2] - b) * 0.55
                if bb > 0.84:
                    r += (dust[0] - r) * 0.55
                    g += (dust[1] - g) * 0.55
                    b += (dust[2] - b) * 0.55
                # stitch line where the upper meets the sole
                if abs(bb - 0.06) < 0.025:
                    r += (dust[0] * 0.7 + 30 - r) * 0.7
                    g += (dust[1] * 0.7 + 28 - g) * 0.7
                    b += (dust[2] * 0.7 + 24 - b) * 0.7
            else:
                # -- crisp lug tread --
                a, bb = (u - 0.50) / 0.50, (v - 0.76) / 0.24
                r, g, b = sole[0] * 0.72, sole[1] * 0.72, sole[2] * 0.72
                # chevron lugs
                row = bb * 14.0
                rf = row - int(row)
                col = (a * 8.0 + int(row) * 0.5) % 1.0
                lug = 0.22 < rf < 0.78 and 0.14 < col < 0.86
                if lug:
                    r, g, b = sole[0] * 1.5 + 6, sole[1] * 1.5 + 6, sole[2] * 1.5 + 6
                    if rf > 0.66 or col > 0.76:
                        r *= 0.72
                        g *= 0.72
                        b *= 0.72
                    if rf < 0.30:
                        r += (sole_hi[0] - r) * 0.6
                        g += (sole_hi[1] - g) * 0.6
                        b += (sole_hi[2] - b) * 0.6
                # mud in the grooves
                km = crisp(pc(u, v), 0.52, 0.1) * 0.35
                r += (dust[0] * 0.75 - r) * km
                g += (dust[1] * 0.75 - g) * km
                b += (dust[2] * 0.75 - b) * km
            o = (py * size + px) * 4
            rgba[o] = clamp8(r + grain)
            rgba[o + 1] = clamp8(g + grain)
            rgba[o + 2] = clamp8(b + grain)
            rgba[o + 3] = 255
    return bytes(rgba)


# -- Heavy-look gunner face shield texture (512, separate material) --------------
def tex_visor(size, pal, seed=90):
    """Ballistic face shield: painted steel with bolts, scuffs and a dark vision slit band."""
    base = pal.get("visor", (46, 50, 56))
    glint = pal.get("visor_glint", (128, 136, 148))
    f_n = Field(lambda u, v: vnoise(u, v, 10, seed + 1, 3), 128)
    f_r = Field(lambda u, v: vnoise(u, v, 28, seed + 2, 2), 160)
    rgba = bytearray(size * size * 4)
    inv = 1.0 / size
    pn, pr = f_n.at, f_r.at
    for py in range(size):
        v = (py + 0.5) * inv
        for px in range(size):
            u = (px + 0.5) * inv
            n = pn(u, v)
            r, g, b = base[0] * (0.82 + 0.36 * n), base[1] * (0.82 + 0.36 * n), base[2] * (0.82 + 0.36 * n)
            # vision slit: dark band with a glossy glint, at eye height (v 0.09..0.25)
            if 0.09 < v < 0.25:
                r, g, b = base[0] * 0.30, base[1] * 0.34, base[2] * 0.42
                d = abs(v - 0.15)
                if d < 0.030:
                    k = (1.0 - d / 0.030) * 0.75
                    r += (glint[0] - r) * k
                    g += (glint[1] - g) * k
                    b += (glint[2] - b) * k
                if abs(v - 0.09) < 0.010 or abs(v - 0.25) < 0.010:
                    r *= 0.5
                    g *= 0.5
                    b *= 0.5
            # vertical reinforcement ribs
            if abs((u * 6.0) % 1.0 - 0.5) < 0.045:
                r += (glint[0] - r) * 0.35
                g += (glint[1] - g) * 0.35
                b += (glint[2] - b) * 0.35
                if abs((u * 6.0) % 1.0 - 0.5) > 0.030:
                    r *= 0.6
                    g *= 0.6
                    b *= 0.6
            # bolts
            for ba, bb in ((0.08, 0.10), (0.92, 0.10), (0.08, 0.88), (0.92, 0.88)):
                d = math.hypot((u - ba) / 0.035, (v - bb) / 0.035)
                if d < 1.0:
                    k = crisp(d, 0.8, 0.3)
                    r += (glint[0] + 20 - r) * k
                    g += (glint[1] + 20 - g) * k
                    b += (glint[2] + 20 - b) * k
            # edge wear + scratches
            if min(u, 1.0 - u) < 0.04 or min(v, 1.0 - v) < 0.04:
                r += (glint[0] - r) * 0.4
                g += (glint[1] - g) * 0.4
                b += (glint[2] - b) * 0.4
            sc = crisp(pr(u, v), 0.64, 0.04) * 0.5
            if sc > 0:
                r += (glint[0] - r) * sc
                g += (glint[1] - g) * sc
                b += (glint[2] - b) * sc
            grain = (hash2i(px, py, 31) - 0.5) * 8.0
            o = (py * size + px) * 4
            rgba[o] = clamp8(r + grain)
            rgba[o + 1] = clamp8(g + grain)
            rgba[o + 2] = clamp8(b + grain)
            rgba[o + 3] = 255
    return bytes(rgba)
