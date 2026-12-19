"""Procedural, seamless 512x512 surface materials for Frontborne's maps.

Every material is built only from tileable noise (texgen_lib.noise) and integer pixel patterns
that wrap at the texture size, so the result tiles with no seam.  Each builder returns RGB
bytes: 512*512*3.
"""
from __future__ import annotations

import math

from . import noise as nz

TAU = 2.0 * math.pi


def _hash(x, y, seed):
    h = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return (h & 0xFFFFFF) / 16777216.0


def _store2(out, i, r, g, b):
    o = i * 3
    out[o] = 255 if r > 255 else 0 if r < 0 else int(r)
    out[o + 1] = 255 if g > 255 else 0 if g < 0 else int(g)
    out[o + 2] = 255 if b > 255 else 0 if b < 0 else int(b)


# ── Ground: dirt, sand, soil ─────────────────────────────────────────────────────────────────
def ground(N, seed=71, base=(124, 98, 72), pebbles=0.05, dark=(84, 66, 50), light=(156, 130, 100),
           pebble_cols=((150, 146, 138), (120, 112, 102), (172, 160, 140), (98, 90, 82)),
           clods=1.0, streaks=1.0, warp=1.0):
    low = nz.fbm(N, 2, 3, seed)
    mott = nz.fbm(N, 5, 5, seed + 1, warp=(low, low), amp=6.0 * warp)
    clod = nz.fbm(N, 10, 3, seed + 3)
    fine = nz.fbm(N, 48, 3, seed + 5)
    pebn = nz.fbm(N, 3, 3, seed + 7)
    strk = nz.fbm(N, 10, 3, seed + 9, stretch=2.2)
    br, bg, bb = base
    dr, dg, db = dark
    lr, lg, lb = light
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            h = _hash(x, y, seed)
            h2 = _hash(x, y, seed + 2)
            v = mott[i] + 0.40 * (clod[i] - 0.5) * clods + 0.22 * (fine[i] - 0.5)
            if v < 0.5:
                k = nz.smoothstep(0.18, 0.5, v)
                r = dr + (br - dr) * k
                gg = dg + (bg - dg) * k
                b = db + (bb - db) * k
            else:
                k = nz.smoothstep(0.5, 0.86, v)
                r = br + (lr - br) * k
                gg = bg + (lg - bg) * k
                b = bb + (lb - bb) * k
            st = (strk[i] - 0.5) * 22 * streaks
            r += st + (h2 - 0.5) * 12
            gg += st * 0.9 + (h2 - 0.5) * 12
            b += st * 0.8 + (h2 - 0.5) * 12
            # pebbles: lumpy in patches, with a small shadow under each
            pm = pebbles * nz.smoothstep(0.32, 0.72, pebn[i])
            if h < pm:
                t = h / pm if pm > 0 else 1.0
                if t < 0.16:
                    r *= 0.55
                    gg *= 0.55
                    b *= 0.55
                else:
                    c = pebble_cols[int(h2 * len(pebble_cols)) % len(pebble_cols)]
                    k = 0.60 + 0.35 * (1.0 - t)
                    r = r + (c[0] - r) * k
                    gg = gg + (c[1] - gg) * k
                    b = b + (c[2] - b) * k
            _store2(out, i, r, gg, b)
    return out


# ── Grass ───────────────────────────────────────────────────────────────────────────────────
def grass(N, seed=81, base=(74, 96, 52), dry=(122, 114, 66), lush=(56, 82, 44), blades=0.5, ground_col=(52, 44, 32)):
    low = nz.fbm(N, 2, 3, seed)
    mott = nz.fbm(N, 5, 4, seed + 1, warp=(low, low), amp=6.0)
    fine = nz.fbm(N, 40, 3, seed + 3)
    dryf = nz.fbm(N, 3, 3, seed + 5, warp=(low, low), amp=5.0)
    br, bg, bb = base
    gr, gg2, gb = ground_col
    out = bytearray(N * N * 3)
    # soil under the turf
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            f = fine[i] - 0.5
            out[i * 3] = max(0, min(255, int(gr + f * 26)))
            out[i * 3 + 1] = max(0, min(255, int(gg2 + f * 26)))
            out[i * 3 + 2] = max(0, min(255, int(gb + f * 22)))
    # blades: short strokes 3-5 px along a mostly upward direction
    nb = int(N * N * blades / 3.2)
    for b in range(nb):
        h = _hash(b, 1, seed + 11)
        h2 = _hash(b, 2, seed + 12)
        h3 = _hash(b, 3, seed + 13)
        h4 = _hash(b, 4, seed + 14)
        x0 = h * N
        y0 = h2 * N
        ang = (h3 - 0.42) * 2.0
        ln = 3 + int(h4 * 3.6)
        dx = math.sin(ang)
        dy = -math.cos(ang)
        mx = x0 / N
        my = y0 / N
        ix0 = int(mx * N) % N
        iy0 = int(my * N) % N
        mo = mott[iy0 * N + ix0] - 0.5
        dr = dryf[iy0 * N + ix0]
        drm = nz.smoothstep(0.50, 0.74, dr + mo * 0.4)
        lum = 0.55 + 0.5 * h4 + mo * 0.35
        r0 = br + (lush[0] - br) * 0.35 + (2 * 0 - 0) * 0.0
        g0 = bg + (lush[1] - bg) * 0.35
        b0 = bb + (lush[2] - bb) * 0.35
        r = r0 * lum + (dry[0] - r0) * drm * 0.85
        g = g0 * lum + (dry[1] - g0) * drm * 0.85
        b = b0 * lum + (dry[2] - b0) * drm * 0.85
        r *= 0.80 + 0.42 * h3
        g *= 0.80 + 0.42 * h3
        b *= 0.80 + 0.42 * h3
        for s in range(ln):
            t = s / (ln - 1.0)
            xx = int(x0 + dx * s) % N
            yy = int(y0 + dy * s) % N
            o = (yy * N + xx) * 3
            f = (0.86 + 0.30 * t) * (0.72 + 0.36 * t)
            al = 0.78 if s < ln - 1 else 0.55
            out[o] = int(out[o] + (min(255, r * f) - out[o]) * al)
            out[o + 1] = int(out[o + 1] + (min(255, g * f) - out[o + 1]) * al)
            out[o + 2] = int(out[o + 2] + (min(255, b * f) - out[o + 2]) * al)
    return out


# ── Snow ─────────────────────────────────────────────────────────────────────────────────────
def snow(N, seed=91, base=(226, 231, 240), shadow=(176, 192, 220), depth=1.0, grain=1.0):
    low = nz.fbm(N, 2, 3, seed)
    drift = nz.fbm(N, 3, 4, seed + 1, warp=(low, low), amp=10.0)
    fine = nz.fbm(N, 32, 3, seed + 2)
    crust = nz.fbm(N, 9, 3, seed + 3, warp=(low, low), amp=3.0)
    br, bg, bb = base
    sr, sg, sb = shadow
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            h = _hash(x, y, seed)
            d = drift[i] - 0.5
            # shade from the local slope of the drift (light from upper-left)
            dl = drift[row + (x - 1) % N]
            du = drift[((y - 1) % N) * N + x]
            slope = (drift[i] - dl) * 0.6 + (drift[i] - du) * 0.6
            sh = nz.clamp(0.5 + d * 1.1 + slope * 7.0 * depth + (crust[i] - 0.5) * 0.5 - 0.22)
            t = nz.smoothstep(0.30, 0.80, sh)
            r = sr + (br - sr) * t
            gg = sg + (bg - sg) * t
            b = sb + (bb - sb) * t
            r += (fine[i] - 0.5) * 14 * grain + (h - 0.5) * 9 * grain
            gg += (fine[i] - 0.5) * 14 * grain + (h - 0.5) * 9 * grain
            b += (fine[i] - 0.5) * 10 * grain + (h - 0.5) * 9 * grain
            # a few bright ice crystals
            if h > 0.992:
                r += 26
                gg += 26
                b += 22
            _store2(out, i, r, gg, b)
    return out


# ── Ice ─────────────────────────────────────────────────────────────────────────────────────
def ice(N, seed=101, base=(176, 204, 222), deep=(86, 128, 160), cracks=1.0):
    low = nz.fbm(N, 2, 3, seed)
    deepf = nz.fbm(N, 3, 4, seed + 1, warp=(low, low), amp=9.0)
    cloud = nz.fbm(N, 8, 4, seed + 2, warp=(low, low), amp=5.0)
    fine = nz.fbm(N, 32, 3, seed + 3)
    # cracks: main set warped, plus long straight fractures in two directions
    crack = nz.crack_lines(N, 3, seed + 5, width=0.020, warp=(low, low), amp=8.0, octaves=3) if cracks > 0 else None
    crack2 = nz.crack_lines(N, 7, seed + 6, width=0.016, warp=(low, low), amp=5.0, octaves=2) if cracks > 0 else None
    br, bg, bb = base
    dr, dg, db = deep
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            h = _hash(x, y, seed)
            # deep water reads through the clear ice in broad patches
            dp = nz.smoothstep(0.46, 0.74, deepf[i] + 0.10 * (cloud[i] - 0.5))
            r = br + (dr - br) * dp * 0.85
            gg = bg + (dg - bg) * dp * 0.85
            b = bb + (db - bb) * dp * 0.85
            # trapped milky bubbles / frost clouds, with fine sparkle
            mc = nz.smoothstep(0.62, 0.86, cloud[i]) * (1.0 - 0.55 * dp)
            if mc > 0.0:
                r = r + (226 - r) * mc * 0.70
                gg = gg + (234 - gg) * mc * 0.70
                b = b + (240 - b) * mc * 0.70
            f = (fine[i] - 0.5) * 16 + (h - 0.5) * 8
            r += f
            gg += f
            b += f
            if h > 0.993:
                r += 22
                gg += 22
                b += 20
            if crack is not None:
                c = crack[i] * cracks
                if c > 0.03:
                    # crack: bright fracture line with a darker blue edge beside it
                    r = r + (244 - r) * c * 0.88
                    gg = gg + (249 - gg) * c * 0.88
                    b = b + (255 - b) * c * 0.88
                elif c > 0.015:
                    r -= 22
                    gg -= 16
                    b -= 8
                c2 = crack2[i] * cracks * 0.75
                if c2 > 0.03:
                    r = r + (232 - r) * c2 * 0.65
                    gg = gg + (240 - gg) * c2 * 0.65
                    b = b + (250 - b) * c2 * 0.65
            _store2(out, i, r, gg, b)
    return out


# ── Planed wood boards ───────────────────────────────────────────────────────────────────────
def wood(N, seed=111, base=(126, 92, 58), boards=8, horizontal=True, planks=True, dark=0.35):
    bw = N // boards
    mott = nz.fbm(N, 4, 4, seed)
    fine = nz.fbm(N, 40, 2, seed + 1)
    worn = nz.fbm(N, 12, 3, seed + 2)
    br, bg, bb = base
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            a = y if horizontal else x
            b = x if horizontal else y
            bidx = a // bw
            la = a % bw
            k = _hash(bidx, 77, seed)
            # per-board tone and grain offset
            off = _hash(bidx, 91, seed) * N
            gy = (b + bidx * 97) % N
            gx = (a * 14 + bidx * 53) % N
            wav = mott[gy * N + ((b + bidx * 31) % N)] - 0.5
            # long grain: stripes along the board, warped by the mott field
            g1 = nz.value_noise((b + wav * 46 + off) * 0.055 + a * 0.012, (a + bidx * 19) * 0.35, 31 + seed)
            g2 = nz.value_noise((b + wav * 30 + off) * 0.17 + a * 0.02, (a + bidx * 23) * 0.9, 37 + seed)
            grain = g1 * 0.65 + g2 * 0.35
            t = 1.0 + (k - 0.5) * 0.26 * 2.0
            v = (grain - 0.5) * 34 + (mott[i] - 0.5) * 18 + (fine[i] - 0.5) * 12
            r = br * t + v
            gg = bg * t + v * 0.80
            b = bb * t + v * 0.62
            # warm worn highlights on the raised grain
            if g1 > 0.62:
                w = (g1 - 0.62) * 2.2 * (0.6 + 0.4 * worn[i])
                r += w * 34
                gg += w * 26
                b += w * 16
            # knots
            kx = _hash(bidx, 5, seed + 3) * bw
            ky = _hash(bidx, 6, seed + 4) * N
            ddx = ((la - bw * 0.5) * 0.9) if horizontal else (la - bw * 0.5)
            ddy = ((b - ky + N * 0.5) % N) - N * 0.5
            if horizontal:
                d2 = (ddx * 0.9) ** 2 + (ddy * 2.4) ** 2
            else:
                d2 = (ddx * 2.4) ** 2 + (ddy * 0.9) ** 2
            if d2 < 90:
                kk = 1.0 - d2 / 90.0
                ring = 0.5 + 0.5 * math.cos(d2 * 0.5)
                r -= kk * (22 + 14 * ring) * dark * 2.0
                gg -= kk * (18 + 12 * ring) * dark * 2.0
                b -= kk * (12 + 8 * ring) * dark * 2.0
            # board edges: dark gap, lighter chamfer on each side
            if planks:
                e = la if la < bw - 1 - la else bw - 1 - la
                if e == 0:
                    r *= 0.40
                    gg *= 0.40
                    b *= 0.40
                elif e == 1:
                    r *= 0.72
                    gg *= 0.72
                    b *= 0.72
                elif e == 2:
                    r += 13
                    gg += 11
                    b += 8
                # butt joints, staggered per board
                bj = (b + int(k * N)) % N
                if bj == 0 or bj == 1:
                    r *= 0.52
                    gg *= 0.52
                    b *= 0.52
                elif bj == 2:
                    r += 12
                    gg += 10
                    b += 7
            # weathering: grey drift in spots
            wm = nz.smoothstep(0.58, 0.86, worn[i]) * 0.30
            if wm > 0.0:
                r += (r * 0.86 + 24 - r) * wm
                gg += (gg * 0.86 + 24 - gg) * wm
                b += (b * 0.86 + 22 - b) * wm
            _store2(out, i, r, gg, b)
    return out


# ── Shipping container side (painted corrugated steel, ribs, door end) ──────────────────────
def container(N, seed=121, base=(92, 112, 104), rust=0.40, door=False, fade=0.30, lettering=True):
    low = nz.fbm(N, 2, 3, seed)
    lowf = nz.fbm(N, 3, 3, seed + 2)
    rustf = nz.fbm(N, 4, 3, seed + 5, warp=(low, low), amp=6.0)
    rdet = nz.fbm(N, 20, 3, seed + 9)
    streakf = nz.fbm(N, 26, 3, seed + 13, stretch=0.06)
    scratch = nz.fbm(N, 40, 2, seed + 17, stretch=0.6)
    br, bg, bb = base
    stops = [(0.0, (52, 34, 26)), (0.35, (96, 52, 32)), (0.65, (134, 76, 42)),
             (0.85, (162, 98, 54)), (1.0, (182, 120, 70))]
    out = bytearray(N * N * 3)
    period = 32
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            lo = lowf[i] - 0.5
            # paint: base + faded patches
            r = br + (150 - br) * (fade * (lo * 2.0 + 0.15))
            gg = bg + (152 - bg) * (fade * (lo * 2.0 + 0.15))
            b = bb + (148 - bb) * (fade * (lo * 2.0 + 0.15))
            if door:
                # door end: two leaves, flat panels with a centre lock rod and corner castings
                if x < 4 or x >= N - 4 or y < 4 or y >= N - 4:
                    r *= 0.55
                    gg *= 0.55
                    b *= 0.55
                elif x < 8 or x >= N - 8 or y < 8 or y >= N - 8:
                    r += 14
                    gg += 14
                    b += 14
                # flat recessed panels
                if 40 < x < 236 or 276 < x < 472:
                    if 60 < y < 452:
                        r *= 0.93
                        gg *= 0.93
                        b *= 0.93
                # vertical lock rods
                for rx in (246, 252, 260, 266):
                    if abs(x - rx) <= 1:
                        r += 26
                        gg += 26
                        b += 28
                if abs(y - 120) < 4 and (240 < x < 272):
                    r *= 0.6
                    gg *= 0.6
                    b *= 0.6
                if abs(y - 400) < 4 and (240 < x < 272):
                    r *= 0.6
                    gg *= 0.6
                    b *= 0.6
                # hinge blocks on the outer edges
                for hy in (90, 256, 422):
                    if (8 < x < 30 or N - 30 < x < N - 8) and abs(y - hy) < 14:
                        r *= 0.72
                        gg *= 0.72
                        b *= 0.72
            else:
                # corrugated ribs
                ph = TAU * ((x % period) + 0.5) / period
                cw = math.cos(ph)
                sw = math.sin(ph)
                shade = 0.84 + 0.16 * sw
                r = r * shade + (g - 0.5) * 6
                gg = gg * shade + (g - 0.5) * 6
                b = b * shade + (g - 0.5) * 6
                if sw > 0.55 and cw > -0.2:
                    hp = (sw - 0.55) / 0.45 * 16
                    r += hp
                    gg += hp
                    b += hp
                # top and bottom rails
                if y < 14 or y >= N - 14:
                    r *= 0.80
                    gg *= 0.80
                    b *= 0.80
                elif y < 18 or y >= N - 18:
                    r += 12
                    gg += 12
                    b += 12
                # corner castings
                if (x < 26 or x >= N - 26) and (y < 26 or y >= N - 26):
                    r *= 0.58
                    gg *= 0.58
                    b *= 0.58
                # painted block lettering area: a few broad rectangles reading as stencilled marks
                if lettering and 96 < y < 168 and 66 < x < 446:
                    # split into blocky glyph-like columns; just a code pattern
                    u = (x - 66) // 30
                    v = (y - 96) // 72
                    gx = (x - 66) % 30
                    gy = (y - 96) % 72
                    on = ((u * 7 + 3) % 5) != 0 and (gx > 5 and gx < 24)
                    if v in (0, 1) and on:
                        if gy in (22, 48) or (gy < 22 and (u + gy // 11) % 2 == 0) or (gy > 48 and (u + 1) % 2 == 1):
                            r = r + (224 - r) * 0.82
                            gg = gg + (224 - gg) * 0.82
                            b = b + (214 - b) * 0.82
            # rust blotches and drips
            rv = rustf[i] + 0.10 * (rdet[i] - 0.5) + (0.10 if y > N - 60 else 0.0) + (0.06 if y < 40 else 0.0)
            rm = nz.smoothstep(0.560, 0.68, rv) * rust * 1.7
            if rm > 0.0:
                if rm > 1.0:
                    rm = 1.0
                rc = nz.ramp(rdet[i] * 0.8 + (lowf[i] - 0.5) * 0.35, stops)
                r = r + (rc[0] * 0.92 - r) * rm
                gg = gg + (rc[1] * 0.92 - gg) * rm
                b = b + (rc[2] * 0.92 - b) * rm
            dr = nz.smoothstep(0.64, 0.90, streakf[i]) * rust * 0.85
            if dr > 0.0:
                r = r + (118 - r) * dr
                gg = gg + (60 - gg) * dr
                b = b + (32 - b) * dr
            # scratches showing primer
            sc = nz.smoothstep(0.72, 0.92, scratch[i]) * 0.55
            if sc > 0.0 and g < 0.5:
                r = r + (158 - r) * sc
                gg = gg + (156 - gg) * sc
                b = b + (150 - b) * sc
            _store2(out, i, r, gg, b)
    return out


# ── Diamond-plate steel floor ───────────────────────────────────────────────────────────────
def metal_floor(N, seed=131, base=(92, 96, 102), rust=0.25, wear=1.0):
    mott = nz.fbm(N, 4, 4, seed)
    low = nz.fbm(N, 2, 3, seed + 1)
    fine = nz.fbm(N, 32, 3, seed + 2)
    rustf = nz.fbm(N, 4, 3, seed + 3, warp=(low, low), amp=5.0)
    rdet = nz.fbm(N, 18, 3, seed + 4)
    wearf = nz.fbm(N, 3, 3, seed + 5, warp=(low, low), amp=5.0)
    stops = [(0.0, (50, 34, 26)), (0.4, (92, 52, 32)), (0.7, (130, 74, 42)), (1.0, (168, 104, 60))]
    br, bg, bb = base
    out = bytearray(N * N * 3)
    cell = 32
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            cx = (x % cell) - cell * 0.5 + 0.5
            cy = (y % cell) - cell * 0.5 + 0.5
            # alternate lozenges each cell (checkerboard of two orientations)
            parity = ((x // cell) + (y // cell)) & 1
            if parity:
                a = cx + cy
                b2 = cx - cy
            else:
                a = cx - cy
                b2 = cx + cy
            # a raised lozenge: long axis 17 px, short 6 px, soft shoulder
            pa = 1.0 - (abs(b2) / 5.2) ** 2 - (abs(a) / 17.0) ** 2
            mo = mott[i] - 0.5
            fi = fine[i] - 0.5
            # worn path: polished tops where traffic runs
            wv = nz.smoothstep(0.44, 0.70, wearf[i])
            r = br + mo * 20 + fi * 10 + (g - 0.5) * 7
            gg = bg + mo * 20 + fi * 10 + (g - 0.5) * 7
            b = bb + mo * 22 + fi * 10 + (g - 0.5) * 7
            if pa > 0.0:
                # top face: light on the up-left flank, dark on the down-right flank
                slope = (-a * 0.06 + b2 * 0.22)
                hl = nz.clamp(0.5 + slope * 0.9) * 26
                r += hl + 10 + wv * 26
                gg += hl + 10 + wv * 26
                b += hl + 12 + wv * 28
                edge = abs(pa) * 5.0
                if edge < 0.55:
                    r -= 30
                    gg -= 30
                    b -= 30
            # rust settles around the lozenge feet
            fv = rustf[i] + 0.10 * (rdet[i] - 0.5) + (0.08 if pa < 0.0 else -0.02)
            rm = nz.smoothstep(0.560, 0.67, fv) * rust * 1.8
            if rm > 0.0:
                if rm > 1.0:
                    rm = 1.0
                rc = nz.ramp(rdet[i], stops)
                r = r + (rc[0] - r) * rm
                gg = gg + (rc[1] - gg) * rm
                b = b + (rc[2] - b) * rm
            if g < 0.02:
                r -= 18
                gg -= 18
                b -= 18
            _store2(out, i, r, gg, b)
    return out


# ── Sandbag wall ─────────────────────────────────────────────────────────────────────────────
def sandbag(N, seed=141, base=(170, 150, 110), rows=6, bags=5, stitch=True, tone=1.0):
    rh = N // rows
    bwid = N // bags
    out = bytearray(N * N * 3)
    fabric = nz.fbm(N, 40, 2, seed)
    weave = nz.fbm(N, 8, 2, seed + 2, stretch=0.15)
    dirtf = nz.fbm(N, 3, 3, seed + 3)
    fade = nz.fbm(N, 5, 3, seed + 5)
    br, bg, bb = base
    for y in range(N):
        row = y * N
        rw = y // rh
        ly = y % rh
        odd = (rw & 1) * (bwid // 2)
        for x in range(N):
            i = row + x
            bx = (x + odd) % N
            cl = bx // bwid
            lx = bx % bwid
            g = _hash(x, y, seed)
            # bag bounds: a superellipse filling the cell with slight overhang
            u = (lx + 0.5) / bwid * 2.0 - 1.0
            v = (ly + 0.5) / rh * 2.0 - 1.0
            # per-bag size and sag
            k1 = _hash(cl, rw, seed + 1)
            k2 = _hash(cl, rw, seed + 2)
            sx = 1.16 + 0.10 * k1
            sy = 1.10 + 0.10 * k2
            # a sagging top edge: lower in the middle
            sag = (1.0 - u * u) * 0.16
            d = (abs(u) / sx) ** 3.2 + (abs(v - sag * (1.0 if v < 0 else 0.2)) / sy) ** 3.2
            # the visible piece of this bag: inside d<1 and not covered by the row above
            above = ly < rh * 0.16 and ((abs(u) / sx) ** 3.2 + (abs(v + 1.0) / sy) ** 3.2) < 1.0
            if d >= 1.0 or above:
                # gap between bags: deep shadow
                r = 34 + (g - 0.5) * 10
                gg = 30 + (g - 0.5) * 10
                bb2 = 26 + (g - 0.5) * 10
            else:
                # cloth shading: pillowed - light from top-left, dark at the bottom and sides
                nz3 = 1.0 - d
                dome_l = math.sqrt(nz3) if nz3 > 0.0 else 0.0
                lx2 = u * 0.55 - v * 0.60
                sh = 0.42 + 0.52 * dome_l + 0.30 * lx2 * dome_l
                sh = nz.clamp(sh)
                bt = 1.0 + (k1 - 0.5) * 0.18 * tone
                r = br * sh * bt
                gg = bg * sh * bt
                bb2 = bb * sh * bt
                # burlap: weave cross-hatch + coarse threads
                wv = weave[i] - 0.5
                fi = fabric[i] - 0.5
                r += wv * 20 + fi * 22 + (g - 0.5) * 9
                gg += wv * 18 + fi * 22 + (g - 0.5) * 9
                bb2 += wv * 14 + fi * 20 + (g - 0.5) * 9
                # sewn seams along the bag body (two horizontal stitch lines)
                if stitch:
                    e = abs(abs(v) - 0.62)
                    if e < 0.045:
                        st = 0.5 + 0.5 * math.cos(u * 44.0)
                        dk = 1.0 - 0.30 * st
                        r *= dk
                        gg *= dk
                        bb2 *= dk
                # highlight on the upper-left shoulder
                hi = nz.smoothstep(0.55, 0.95, dome_l * (0.85 - 0.35 * v + 0.25 * (-u)))
                if hi > 0.0:
                    r += hi * 30
                    gg += hi * 26
                    bb2 += hi * 18
            # dirt and water staining that ignores bag edges
            dm = nz.smoothstep(0.56, 0.84, dirtf[i]) * 0.55
            if dm > 0.0:
                r = r + (r * 0.62 - r) * dm
                gg = gg + (gg * 0.60 - gg) * dm
                bb2 = bb2 + (bb2 * 0.54 - bb2) * dm
            fm = nz.smoothstep(0.60, 0.88, fade[i]) * 0.30
            if fm > 0.0:
                r = r + (196 - r) * fm * 0.5
                gg = gg + (186 - gg) * fm * 0.5
                bb2 = bb2 + (156 - bb2) * fm * 0.5
            _store2(out, i, r, gg, bb2)
    return out


# ── Camo fabric (four-colour battle dress, blob shapes) ─────────────────────────────────────
def camo(N, seed=151, cols=((74, 84, 52), (98, 88, 60), (52, 58, 44), (128, 112, 78)), weave=1.0):
    low = nz.fbm(N, 2, 3, seed)
    f1 = nz.fbm(N, 6, 3, seed + 1, warp=(low, low), amp=10.0)
    f2 = nz.fbm(N, 6, 3, seed + 2, warp=(low, low), amp=10.0)
    f3 = nz.fbm(N, 5, 3, seed + 3, warp=(low, low), amp=9.0)
    f4 = nz.fbm(N, 5, 3, seed + 4, warp=(low, low), amp=9.0)
    cloth = nz.fbm(N, 36, 2, seed + 5, stretch=0.25)
    cloth2 = nz.fbm(N, 36, 2, seed + 6, stretch=3.0)
    fold = nz.fbm(N, 3, 3, seed + 7, warp=(low, low), amp=6.0)
    out = bytearray(N * N * 3)
    c0, c1, c2, c3 = cols
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            # organic blobs: each layer is a soft-thresholded warped field, giving rounded islands
            # base olive c0; overlap of two big fields gives the dark green c2
            b1 = nz.smoothstep(0.565, 0.590, f1[i])
            b2 = nz.smoothstep(0.600, 0.625, f2[i])
            b3 = nz.smoothstep(0.635, 0.660, f3[i])
            r, gg, b = c0
            if b1 > 0.0:
                r = r + (c2[0] - r) * b1
                gg = gg + (c2[1] - gg) * b1
                b = b + (c2[2] - b) * b1
            if b2 > 0.0:
                r = r + (c1[0] - r) * b2
                gg = gg + (c1[1] - gg) * b2
                b = b + (c1[2] - b) * b2
            if b3 > 0.0:
                r = r + (c3[0] - r) * b3
                gg = gg + (c3[1] - gg) * b3
                b = b + (c3[2] - b) * b3
            # if the dark and tan blobs meet, dark wins the overlap
            ov = b1 * b3
            if ov > 0.0:
                r = r + (c2[0] - r) * ov * 0.75
                gg = gg + (c2[1] - gg) * ov * 0.75
                b = b + (c2[2] - b) * ov * 0.75
            # cloth shading: ripstop grid, soft folds, fibre noise
            wv = (cloth[i] - 0.5) * 16 * weave + (cloth2[i] - 0.5) * 12 * weave
            fo = (fold[i] - 0.5) * 26
            r += wv + fo + (g - 0.5) * 8
            gg += wv + fo + (g - 0.5) * 8
            b += wv + fo * 0.9 + (g - 0.5) * 8
            _store2(out, i, r, gg, b)
    return out
