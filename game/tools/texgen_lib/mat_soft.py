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
def ground(N, seed=71, base=(108, 80, 56), pebble=(132, 118, 100), damp=0.5, ripples=0.0,
           pebble_amount=0.35):
    mott = nz.fbm(N, 5, 5, seed)
    low = nz.fbm(N, 2, 3, seed + 3)
    clod = nz.fbm(N, 14, 3, seed + 5, ridged=True)
    grain = nz.fbm(N, 48, 2, seed + 7)
    dampf = nz.fbm(N, 3, 3, seed + 9)
    rip = nz.fbm(N, 6, 2, seed + 11, stretch=0.35) if ripples else None
    br, bg, bb = base
    pcols = [(pebble[0], pebble[1], pebble[2]), (pebble[0] + 14, pebble[1] + 12, pebble[2] + 8),
             (pebble[0] - 34, pebble[1] - 32, pebble[2] - 28)]
    # pebbles: one candidate per 32 px cell
    CELL = 32
    cells = {}
    for cy in range(N // CELL):
        for cx in range(N // CELL):
            h = _hash(cx, cy, seed + 21)
            if h < pebble_amount:
                pxc = cx * CELL + 5 + int(_hash(cx, cy, seed + 23) * (CELL - 10))
                pyc = cy * CELL + 5 + int(_hash(cx, cy, seed + 25) * (CELL - 10))
                rad = 1.1 + _hash(cx, cy, seed + 27) ** 2 * 3.4
                col = pcols[int(_hash(cx, cy, seed + 29) * 3) % 3]
                cells[(cx, cy)] = (pxc, pyc, rad, col)
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        cyc = y // CELL
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            mo = mott[i] - 0.5
            lo = low[i] - 0.5
            cl = clod[i] - 0.5
            gr = grain[i] - 0.5
            r = br + mo * 32 + cl * 28 + gr * 15 + (g - 0.5) * 11 + lo * 18
            gg = bg + mo * 28 + cl * 24 + gr * 13 + (g - 0.5) * 10 + lo * 12
            b = bb + mo * 22 + cl * 18 + gr * 10 + (g - 0.5) * 9 + lo * 7
            dm = nz.smoothstep(0.52, 0.78, dampf[i]) * damp
            if dm > 0.0:
                r -= dm * 26
                gg -= dm * 24
                b -= dm * 20
            if rip is not None:
                rp = rip[i] - 0.5
                r += rp * 34
                gg += rp * 30
                b += rp * 24
            # pebble in this or a neighbouring cell (pebbles may cross the cell border a little)
            cxc = x // CELL
            for ccy in (cyc - 1, cyc, cyc + 1):
                for ccx in (cxc - 1, cxc, cxc + 1):
                    peb = cells.get((ccx % (N // CELL), ccy % (N // CELL)))
                    if peb is None:
                        continue
                    ddx = x - peb[0]
                    if ddx > N // 2: ddx -= N
                    if ddx < -N // 2: ddx += N
                    ddy = y - peb[1]
                    if ddy > N // 2: ddy -= N
                    if ddy < -N // 2: ddy += N
                    d2 = ddx * ddx + ddy * ddy
                    rr = peb[2]
                    if d2 <= rr * rr:
                        k = 1.0 - d2 / (rr * rr)
                        lit = 0.82 + 0.30 * (-(ddx + ddy) / (rr * 1.4))
                        cr, cg, cb = peb[3]
                        wr = cr * lit + (g - 0.5) * 10
                        wg = cg * lit + (g - 0.5) * 10
                        wb = cb * lit + (g - 0.5) * 10
                        m = min(0.82, 0.22 + k * 1.15)
                        r = r + (wr - r) * m
                        gg = gg + (wg - gg) * m
                        b = b + (wb - b) * m
            _store2(out, i, r, gg, b)
    return out


# ── Grass ────────────────────────────────────────────────────────────────────────────────────
def grass(N, seed=81, stops=None, dry=0.6):
    low = nz.fbm(N, 2, 4, seed)
    mid = nz.fbm(N, 8, 4, seed + 3)
    tuft = nz.fbm(N, 20, 3, seed + 5, ridged=True)
    blade = nz.fbm(N, 44, 3, seed + 9, stretch=0.38)
    fine = nz.fbm(N, 64, 2, seed + 7)
    if stops is None:
        stops = [(0.0, (40, 62, 32)), (0.30, (58, 86, 40)), (0.55, (78, 108, 46)),
                 (0.78, (102, 122, 54)), (1.0, (140, 138, 74))]
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            h = _hash(x, y, seed)
            t = 0.30 * low[i] + 0.26 * mid[i] + 0.24 * tuft[i] + 0.20 * blade[i] + (fine[i] - 0.5) * 0.22
            c = nz.ramp(nz.clamp(t), stops)
            r, gg, b = c
            # single blades: bright and dark flecks, clumps in shadow
            if h < 0.18:
                r -= 20
                gg -= 22
                b -= 12
            elif h > 0.84:
                r += 24
                gg += 26
                b += 12
            if tuft[i] < 0.30:
                k = (0.30 - tuft[i]) / 0.30
                r -= k * 18
                gg -= k * 16
                b -= k * 10
            # dry patches
            dr = nz.smoothstep(0.60, 0.82, low[i]) * dry
            if dr > 0.0:
                r += dr * 36
                gg += dr * 26
                b += dr * 6
            _store2(out, i, r, gg, b)
    return out


# ── Snow ─────────────────────────────────────────────────────────────────────────────────────
def snow(N, seed=91, base=(238, 242, 248), drift=1.0):
    low = nz.fbm(N, 3, 4, seed)
    ripple = nz.fbm(N, 5, 3, seed + 3, stretch=0.35, warp=(low, low), amp=8.0)
    ridge = nz.fbm(N, 9, 3, seed + 4, stretch=0.5, ridged=True)
    fine = nz.fbm(N, 40, 2, seed + 5)
    stops = [(0.0, (172, 196, 228)), (0.30, (206, 222, 240)), (0.55, (230, 238, 248)),
             (0.80, (246, 250, 254)), (1.0, (255, 255, 255))]
    br, bg, bb = base
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            h = _hash(x, y, seed)
            t = nz.clamp(0.5 + (low[i] - 0.5) * 1.7 * drift + (ripple[i] - 0.5) * 0.8
                         + (ridge[i] - 0.5) * 0.35 + (fine[i] - 0.5) * 0.18)
            c = nz.ramp(t, stops)
            r = c[0] * (br / 238.0)
            gg = c[1] * (bg / 242.0)
            b = c[2] * (bb / 248.0)
            if h < 0.018:          # sparkle
                r += 24
                gg += 20
                b += 12
            elif h > 0.9990:       # a speck of grit
                r -= 80
                gg -= 78
                b -= 68
            _store2(out, i, r, gg, b)
    return out


# ── Ice ──────────────────────────────────────────────────────────────────────────────────────
def ice(N, seed=95):
    low = nz.fbm(N, 2, 3, seed)
    depth = nz.fbm(N, 5, 4, seed + 3)
    crack = nz.crack_lines(N, 3, seed + 5, width=0.020, warp=(low, low), amp=8.0, octaves=3)
    crack2 = nz.crack_lines(N, 6, seed + 7, width=0.016, warp=(low, low), amp=5.0, octaves=2)
    frost = nz.fbm(N, 6, 3, seed + 9)
    streak = nz.fbm(N, 20, 3, seed + 11, stretch=0.15)
    stops = [(0.0, (86, 146, 178)), (0.35, (122, 178, 204)), (0.65, (160, 200, 222)),
             (0.85, (190, 220, 236)), (1.0, (214, 234, 244))]
    out = bytearray(N * N * 3)
    CELL = 32
    for y in range(N):
        row = y * N
        cyc = y // CELL
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            t = 0.5 + (low[i] - 0.5) * 0.55 + (depth[i] - 0.5) * 0.75
            c = nz.ramp(nz.clamp(t), stops)
            r, gg, b = c
            st = streak[i] - 0.5
            r += st * 16
            gg += st * 16
            b += st * 12
            fr = nz.smoothstep(0.66, 0.84, frost[i]) * 0.42
            if fr > 0.0:
                r += (226 - r) * fr
                gg += (238 - gg) * fr
                b += (247 - b) * fr
            ck = crack[i]
            if ck > 0.03:
                r = r + (240 - r) * ck
                gg = gg + (250 - gg) * ck
                b = b + (253 - b) * ck
            ck = crack2[i] * 0.6
            if ck > 0.05:
                r += ck * 44
                gg += ck * 40
                b += ck * 34
            # trapped bubbles
            cx = x % CELL - 16
            cy = y % CELL - 16
            if _hash(x // CELL, cyc, seed + 31) < 0.40:
                bx = int(_hash(x // CELL, cyc, seed + 33) * 22) - 11
                by = int(_hash(x // CELL, cyc, seed + 35) * 22) - 11
                rr = 1.2 + _hash(x // CELL, cyc, seed + 37) * 1.8
                ddx = cx - bx
                ddy = cy - by
                d2 = ddx * ddx + ddy * ddy
                if d2 <= rr * rr:
                    k = 1.0 - d2 / (rr * rr)
                    r += 14 + k * 16
                    gg += 14 + k * 14
                    b += 12 + k * 10
            r += (depth[i] - 0.5) * 8 + (g - 0.5) * 5
            gg += (depth[i] - 0.5) * 8 + (g - 0.5) * 5
            b += (depth[i] - 0.5) * 6 + (g - 0.5) * 5
            _store2(out, i, r, gg, b)
    return out


# ── Wood planks ──────────────────────────────────────────────────────────────────────────────
def wood(N, seed=101, planks=8, horizontal=True, warm=(150, 108, 68), weather=0.0,
         dark_edge=True):
    ph = N // planks
    mott = nz.fbm(N, 3, 4, seed)
    low = nz.fbm(N, 2, 3, seed + 3)
    grain = nz.fbm(N, 4, 4, seed + 5, stretch=16.0, warp=(low, low), amp=7.0)
    gline = nz.fbm(N, 9, 3, seed + 7, stretch=30.0, warp=(low, low), amp=4.0)
    fine = nz.fbm(N, 48, 2, seed + 9)
    stainf = nz.fbm(N, 4, 3, seed + 11)
    wr, wg, wb = warm
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            # horizontal planks: vary the row; vertical: swap the axes
            if horizontal:
                px, py = x, y
            else:
                px, py = y, x
            i = row + x
            pr = py // ph
            ly = py % ph
            hp = _hash(pr, 0, seed + 31)
            hq = _hash(pr, 1, seed + 33)
            g = _hash(x, y, seed)
            # per-plank tone and warmth
            shift = (hp - 0.5) * 44
            r = wr + shift + (mott[i] - 0.5) * 26 + (grain[i] - 0.5) * 46 + (g - 0.5) * 8
            gg = wg + shift * 0.72 + (mott[i] - 0.5) * 20 + (grain[i] - 0.5) * 34 + (g - 0.5) * 7
            b = wb + shift * 0.46 + (mott[i] - 0.5) * 14 + (grain[i] - 0.5) * 22 + (g - 0.5) * 6
            # dark growth-ring lines
            gl = nz.smoothstep(0.52, 0.70, gline[i]) * 0.65
            if gl > 0.0:
                r -= gl * 40
                gg -= gl * 30
                b -= gl * 20
            # weathered silver-grey overlay
            if weather > 0.0:
                wv = weather * (0.55 + 0.45 * hp)
                r += (146 - r) * wv
                gg += (140 - gg) * wv
                b += (128 - b) * wv
            # knots
            kx = 48 + hq * (N - 96)
            ky = (pr * ph) + ph * 0.5 + (hp - 0.5) * ph * 0.4
            dx = px - kx
            dy = py - ky
            if horizontal:
                ddx, ddy = dx, dy * 1.7
            else:
                ddx, ddy = dx * 1.7, dy
            d = math.sqrt(ddx * ddx + ddy * ddy)
            if d < 15.0:
                ring = 0.5 + 0.5 * math.cos(d * 1.9)
                kk = (1.0 - d / 15.0) ** 0.7
                r -= kk * (22 + ring * 26)
                gg -= kk * (18 + ring * 20)
                b -= kk * (12 + ring * 14)
            # plank gap with a lit lower lip
            if ly < 2 or ly >= ph - 1:
                if dark_edge:
                    r *= 0.32
                    gg *= 0.32
                    b *= 0.32
                else:
                    r *= 0.55
                    gg *= 0.55
                    b *= 0.55
            elif ly == 2:
                r += 16
                gg += 14
                b += 10
            elif ly == ph - 2:
                r -= 14
                gg -= 12
                b -= 10
            # nails near the board ends
            if 12 <= px % 128 <= 15 and abs(ly - ph // 2) <= 1:
                r *= 0.45
                gg *= 0.45
                b *= 0.45
            # damp stains
            sm = nz.smoothstep(0.58, 0.82, stainf[i]) * 0.6
            if sm > 0.0:
                r -= sm * 24
                gg -= sm * 24
                b -= sm * 22
            r += (fine[i] - 0.5) * 8
            gg += (fine[i] - 0.5) * 8
            b += (fine[i] - 0.5) * 7
            _store2(out, i, r, gg, b)
    return out


# ── Container paint: corrugated sheet steel with scratches and rust ──────────────────────────
def container(N, seed=111, paint=(46, 92, 62), period=40, rust=0.5):
    low = nz.fbm(N, 2, 3, seed)
    fade = nz.fbm(N, 3, 4, seed + 3)
    rustf = nz.fbm(N, 4, 3, seed + 5, warp=(low, low), amp=6.0)
    rdet = nz.fbm(N, 18, 3, seed + 7)
    streakf = nz.fbm(N, 24, 3, seed + 9, stretch=0.08)
    dent = nz.fbm(N, 2, 2, seed + 11)
    pr, pg, pb = paint
    stops = [(0.0, (54, 34, 24)), (0.35, (98, 52, 30)), (0.62, (136, 76, 40)),
             (0.85, (164, 100, 56)), (1.0, (186, 124, 72))]
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            ph = TAU * ((x % period) + 0.5) / period
            cw = math.cos(ph)
            sw = math.sin(ph)
            # trapezoid-like corrugation: soft ridges, steep valleys
            ridge = cw / (0.55 + 0.45 * abs(cw))
            shade = 0.76 + 0.26 * sw * (0.6 + 0.4 * abs(cw)) + 0.08 * ridge
            spec = max(0.0, cw * 0.8 + 0.3) ** 6
            # paint fading to chalky grey at the top of the ridges and in patches
            fv = nz.clamp(fade[i] * 0.75 + 0.22 * max(0.0, ridge) + (dent[i] - 0.5) * 0.25)
            r = pr + (pr * 0.55 + 92 - pr) * fv * 0.75
            gg = pg + (pg * 0.55 + 95 - pg) * fv * 0.75
            b = pb + (pb * 0.55 + 92 - pb) * fv * 0.75
            r = r * shade + spec * 30 + (g - 0.5) * 7
            gg = gg * shade + spec * 30 + (g - 0.5) * 7
            b = b * shade + spec * 32 + (g - 0.5) * 7
            # short horizontal scratches, exposing primer / metal
            sc = _hash(x // 6, y, seed + 13)
            if sc < 0.030 and _hash(x // 6, y, seed + 17) < 0.62:
                r = r + (132 - r) * 0.72
                gg = gg + (124 - gg) * 0.72
                b = b + (112 - b) * 0.72
            # rust blooms, stronger in the valleys
            rv = rustf[i] + 0.10 * (rdet[i] - 0.5) - 0.07 * max(0.0, cw)
            rm = nz.smoothstep(0.615, 0.73, rv) * rust * 1.7
            if rm > 0.0:
                if rm > 1.0:
                    rm = 1.0
                rc = nz.ramp(nz.clamp(rdet[i] * 0.8 + (low[i] - 0.5) * 0.4), stops)
                r = r + (rc[0] * shade - r) * rm
                gg = gg + (rc[1] * shade - gg) * rm
                b = b + (rc[2] * shade - b) * rm
            dr = nz.smoothstep(0.68, 0.9, streakf[i]) * rust * 0.7
            if dr > 0.0 and cw < 0.2:
                r = r + (104 - r) * dr
                gg = gg + (58 - gg) * dr
                b = b + (34 - b) * dr
            _store2(out, i, r, gg, b)
    return out


# ── Diamond-tread metal floor ────────────────────────────────────────────────────────────────
def metal_floor(N, seed=121):
    mott = nz.fbm(N, 4, 4, seed)
    low = nz.fbm(N, 2, 3, seed + 3)
    rustf = nz.fbm(N, 4, 3, seed + 5, warp=(low, low), amp=6.0)
    rdet = nz.fbm(N, 20, 3, seed + 7)
    worn = nz.fbm(N, 3, 3, seed + 9)
    stops = [(0.0, (52, 34, 24)), (0.4, (92, 50, 32)), (0.7, (128, 72, 40)),
             (1.0, (160, 98, 56))]
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        cy = y % 32
        ty = y // 32
        for x in range(N):
            i = row + x
            cx = x % 32
            tx = x // 32
            g = _hash(x, y, seed)
            mo = mott[i] - 0.5
            r = 98 + mo * 26 + (g - 0.5) * 8
            gg = 102 + mo * 26 + (g - 0.5) * 8
            b = 108 + mo * 24 + (g - 0.5) * 8
            # raised lozenge tread, alternating direction per 32 px cell
            u = cx - 16
            v = cy - 16
            if (tx + ty) & 1:
                u, v = v, -u
            a = (u + v) * 0.7071
            bb2 = (u - v) * 0.7071
            if -11 <= a <= 11 and -3 <= bb2 <= 3:
                if bb2 < -1:
                    r += 20
                    gg += 20
                    b += 20
                elif bb2 > 1:
                    r -= 24
                    gg -= 24
                    b -= 24
                else:
                    r += 6
                    gg += 6
                    b += 6
            # rust where the plating has worn through
            rm = nz.smoothstep(0.60, 0.74, rustf[i] + 0.1 * (rdet[i] - 0.5))
            if rm > 0.0:
                rc = nz.ramp(rdet[i], stops)
                r = r + (rc[0] - r) * rm * 0.85
                gg = gg + (rc[1] - gg) * rm * 0.85
                b = b + (rc[2] - b) * rm * 0.85
            # scuffs: polished bright marks
            wv = nz.smoothstep(0.60, 0.8, worn[i]) * 0.35
            if wv > 0.0:
                r += 26 * wv
                gg += 26 * wv
                b += 28 * wv
            _store2(out, i, r, gg, b)
    return out


# ── Sandbags: rows of jute bags with a burlap weave ──────────────────────────────────────────
def sandbag(N, seed=131, rows=4, bags=2):
    bh = N // rows
    bw = N // bags
    hw = bw // 2 - 3
    hh = bh // 2 - 3
    low = nz.fbm(N, 3, 4, seed)
    fine = nz.fbm(N, 32, 2, seed + 3)
    stainf = nz.fbm(N, 5, 3, seed + 5)
    # 4-pixel weave tables (two threads per axis, alternating over/under)
    wx = [0.0, 1.0, 0.0, -1.0]
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        rw = y // bh
        ly = y % bh
        yc = ly - bh // 2
        off = (rw & 1) * (bw // 2)
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            bx = (x + off) % N
            cl = bx // bw
            lx = bx % bw
            xc = lx - bw // 2
            dx = xc / hw
            dy = yc / hh
            # superellipse pillow: a full, slightly squared bag with tight corners
            d4 = dx * dx * dx * dx + dy * dy * dy * dy
            p = d4 ** 0.25 if d4 > 0 else 0.0
            hb = _hash(cl, rw, seed + 7)
            weave = wx[x & 3] * wx[y & 3]
            if p < 1.0:
                # pillow: rounded body, shaded from the upper left
                bulge = 1.0 - p * p
                lit = 0.84 + 0.15 * (-0.42 * dx - 0.72 * dy) + 0.13 * bulge
                jr = 154 + (hb - 0.5) * 36
                jg = 134 + (hb - 0.5) * 30
                jb = 92 + (hb - 0.5) * 22
                r = jr * lit + weave * 13 + (g - 0.5) * 9 + (fine[i] - 0.5) * 14
                gg = jg * lit + weave * 12 + (g - 0.5) * 8 + (fine[i] - 0.5) * 12
                b = jb * lit + weave * 8 + (g - 0.5) * 7 + (fine[i] - 0.5) * 9
                # crease shading at the bag edge
                if p > 0.84:
                    k = (p - 0.84) / 0.16
                    r *= 1.0 - k * 0.42
                    gg *= 1.0 - k * 0.42
                    b *= 1.0 - k * 0.42
                # stitch line across the top of the bag
                if abs(yc + hh - 11) <= 1 and (lx % 10) < 6:
                    r -= 32
                    gg -= 30
                    b -= 24
            else:
                # the small wedge between four bags
                r = 46 + (g - 0.5) * 8
                gg = 38 + (g - 0.5) * 6
                b = 26 + (g - 0.5) * 5
            sm = nz.smoothstep(0.56, 0.82, stainf[i]) * 0.5
            if sm > 0.0:
                r -= sm * 28
                gg -= sm * 26
                b -= sm * 20
            # large dirt shading: some bags dirtier than others
            dbag = 1.0 - 0.14 * nz.smoothstep(0.45, 0.85, low[i])
            r *= dbag
            gg *= dbag
            b *= dbag * 1.04
            _store2(out, i, r, gg, b)
    return out


# ── Camo fabric: four-colour woodland blotches on a woven cloth ──────────────────────────────
def camo(N, seed=141, cols=None, weave=1.0):
    low = nz.fbm(N, 2, 3, seed)
    m1 = nz.fbm(N, 3, 3, seed + 3, warp=(low, low), amp=10.0)
    m2 = nz.fbm(N, 4, 3, seed + 5, warp=(low, low), amp=8.0)
    m3 = nz.fbm(N, 5, 3, seed + 7, warp=(low, low), amp=6.0)
    fold = nz.fbm(N, 2, 4, seed + 9)
    if cols is None:
        cols = [(86, 94, 58), (52, 66, 42), (150, 132, 96), (78, 58, 40)]  # olive, dk green, tan, brown
    olive, dgreen, tan, brown = cols
    wx = [0.0, 1.0, 0.0, -1.0]
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            col = olive
            if m1[i] > 0.595:
                col = dgreen
            if m2[i] > 0.625:
                col = tan
            if m3[i] > 0.640:
                col = brown
            if m1[i] > 0.70 and m3[i] < 0.40:
                col = dgreen
            wv = wx[x & 3] * wx[y & 3] * weave
            shade = 0.88 + (fold[i] - 0.5) * 0.30
            r = col[0] * shade + wv * 10 + (g - 0.5) * 9
            gg = col[1] * shade + wv * 10 + (g - 0.5) * 9
            b2 = col[2] * shade + wv * 7 + (g - 0.5) * 8
            _store2(out, i, r, gg, b2)
    return out
