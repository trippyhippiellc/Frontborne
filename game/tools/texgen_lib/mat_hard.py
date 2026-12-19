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


# ── Concrete family ──────────────────────────────────────────────────────────────────────────
def concrete(N, seed=11, base=(150, 148, 142), wear=1.0, pores=1.0, streak=1.0, cracks=1.0,
             joints=0, rough=1.0):
    mott = nz.fbm(N, 3, 5, seed)
    fine = nz.fbm(N, 28, 3, seed + 101)
    low = nz.fbm(N, 2, 3, seed + 202)
    stainf = nz.fbm(N, 4, 3, seed + 505)
    streakf = nz.fbm(N, 24, 3, seed + 303, stretch=0.08)
    crackf = nz.crack_lines(N, 3, seed + 404, width=0.021, warp=(low, low), amp=6.0, octaves=3) if cracks > 0 else None
    crack2 = nz.crack_lines(N, 8, seed + 414, width=0.014, octaves=3) if cracks > 0 else None
    out = bytearray(N * N * 3)
    br, bg, bb = base
    for y in range(N):
        row = y * N
        if joints:
            jy = y % (N // joints)
            yseam = 0.0
            if jy < 2:
                yseam = 1.0
            elif jy == 2:
                yseam = 0.45
            elif jy == N // joints - 1:
                yseam = -0.45
        else:
            yseam = 0.0
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            m = mott[i] - 0.5
            f = fine[i] - 0.5
            lo = low[i] - 0.5
            r = br + m * 28 + f * 24 * rough + (g - 0.5) * 10
            gg = bg + m * 28 + f * 24 * rough + (g - 0.5) * 10
            b = bb + m * 28 + f * 24 * rough + (g - 0.5) * 10
            # large warm / cool drift so the surface is never one flat tint
            r += lo * 11
            b -= lo * 9
            # damp stains: dark, slightly warm
            st = nz.smoothstep(0.55 - 0.08 * wear, 0.80, stainf[i]) * wear
            if st > 0.0:
                r -= st * 24
                gg -= st * 27
                b -= st * 30
            k = streakf[i] * 0.7 + fine[i] * 0.3
            sk = nz.smoothstep(0.58, 0.86, k) * streak * wear
            if sk > 0.0:
                r -= sk * 15
                gg -= sk * 16
                b -= sk * 17
            if crackf is not None:
                c = crackf[i] * cracks
                if c > 0.02:
                    r -= c * 62
                    gg -= c * 62
                    b -= c * 58
                c = crack2[i] * cracks * 0.55
                if c > 0.02:
                    r -= c * 40
                    gg -= c * 40
                    b -= c * 38
            if g < 0.022 * pores:      # air pores
                d = 28 * pores
                r -= d
                gg -= d
                b -= d
            if joints:
                jx = x % (N // joints)
                xs = 1.0 if jx < 2 else 0.45 if jx == 2 else -0.45 if jx == N // joints - 1 else 0.0
                s = xs if abs(xs) > abs(yseam) else yseam
                if s > 0.0:
                    r -= s * 52
                    gg -= s * 52
                    b -= s * 50
                elif s < 0.0:
                    r -= s * 16
                    gg -= s * 16
                    b -= s * 15
            _store2(out, i, r, gg, b)
    return out


# ── Red brick, running bond ──────────────────────────────────────────────────────────────────
def brick(N, seed=21, rows=16, cols=8, mortar_col=(168, 162, 150), tone=1.0, soot=1.0):
    bh = N // rows
    bw = N // cols
    m = 3                                   # mortar half-width in pixels
    out = bytearray(N * N * 3)
    bricks = [((144, 64, 50), 1.0), ((158, 84, 58), 1.0), ((116, 52, 44), 1.0),
              ((132, 72, 54), 1.0), ((110, 58, 50), 1.0)]
    mott = nz.fbm(N, 16, 4, seed + 3)
    fine = nz.fbm(N, 48, 2, seed + 7)
    sootf = nz.fbm(N, 3, 3, seed + 50)
    streakf = nz.fbm(N, 24, 3, seed + 60, stretch=0.08)
    chipf = nz.fbm(N, 28, 2, seed + 70)
    mr, mg, mb = mortar_col
    for y in range(N):
        row = y * N
        rw = y // bh
        ly = y % bh
        odd = (rw & 1) * (bw // 2)
        for x in range(N):
            i = row + x
            bx = (x + odd) % N
            cl = bx // bw
            lx = bx % bw
            g = _hash(x, y, seed)
            # brick colour, varied per brick
            pal = bricks[int(_hash(cl, rw, seed + 1) * len(bricks)) % len(bricks)]
            k = _hash(cl, rw, seed + 2)
            br, bg, bb = pal[0]
            v = (k - 0.5) * 26 * tone
            br = br * tone * 0.94 + v
            bg = bg * tone * 0.94 + v * 0.55
            bb = bb * tone * 0.94 + v * 0.4
            ex = lx if lx < bw - 1 - lx else bw - 1 - lx
            ey = ly if ly < bh - 1 - ly else bh - 1 - ly
            edge = ex if ex < ey else ey
            chip = 0.0
            if edge < 6 and chipf[i] > 0.60 - 0.02 * edge:
                chip = 1.0
            if edge < m or chip:
                # mortar
                r = mr + (mott[i] - 0.5) * 18 + (g - 0.5) * 12
                gg = mg + (mott[i] - 0.5) * 18 + (g - 0.5) * 12
                b = mb + (mott[i] - 0.5) * 18 + (g - 0.5) * 12
                if edge >= m:
                    r -= 16
                    gg -= 16
                    b -= 15
                elif edge >= m - 1:
                    r -= 26
                    gg -= 26
                    b -= 24          # shadow where brick meets mortar
            else:
                mo = mott[i] - 0.5
                fi = fine[i] - 0.5
                r = br + mo * 22 + fi * 12 + (g - 0.5) * 9
                gg = bg + mo * 15 + fi * 8 + (g - 0.5) * 7
                b = bb + mo * 12 + fi * 7 + (g - 0.5) * 7
                # bevel: brick face edge slightly darker, a lighter worn rim just inside
                if edge < m + 2:
                    r -= 20
                    gg -= 14
                    b -= 12
                elif edge == m + 2:
                    r += 8
                    gg += 6
                    b += 5
            # soot, damp and streaks over everything
            s = nz.smoothstep(0.52, 0.82, sootf[i]) * soot
            if s > 0.0:
                r -= s * 26
                gg -= s * 28
                b -= s * 28
            sk = nz.smoothstep(0.62, 0.88, streakf[i]) * 0.8 * soot
            if sk > 0.0:
                r -= sk * 18
                gg -= sk * 19
                b -= sk * 20
            _store2(out, i, r, gg, b)
    return out


# ── Plaster / stucco with flaked patches ─────────────────────────────────────────────────────
def plaster(N, seed=31, base=(208, 198, 180), flake=1.0, cracks=1.0, tint=(0, 0, 0)):
    low = nz.fbm(N, 2, 3, seed)
    coarse = nz.fbm(N, 6, 5, seed + 3, warp=(low, low), amp=8.0)
    trowel = nz.fbm(N, 8, 3, seed + 7, stretch=2.4)
    fine = nz.fbm(N, 40, 2, seed + 11)
    flakef = nz.fbm(N, 3, 3, seed + 13, warp=(low, low), amp=7.0)
    crackf = nz.crack_lines(N, 4, seed + 17, width=0.018, warp=(low, low), amp=6.0, octaves=3)
    crack2 = nz.crack_lines(N, 9, seed + 27, width=0.013, octaves=3)
    streakf = nz.fbm(N, 22, 3, seed + 19, stretch=0.08)
    br, bg, bb = base
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            lo = low[i] - 0.5
            c = coarse[i] - 0.5
            t = trowel[i] - 0.5
            r = br + c * 30 + t * 16 + (g - 0.5) * 7 + lo * 14 + tint[0] * lo
            gg = bg + c * 30 + t * 14 + (g - 0.5) * 7 + lo * 10 + tint[1] * lo
            b = bb + c * 28 + t * 12 + (g - 0.5) * 7 - lo * 12 + tint[2] * lo
            # water stains
            sk = nz.smoothstep(0.58, 0.86, streakf[i]) * 0.8
            if sk > 0.0:
                r -= sk * 20
                gg -= sk * 21
                b -= sk * 22
            # flaked plaster: underlayer shows through, ragged edge, sparse patches
            if flake > 0:
                fv = flakef[i] + 0.05 * (fine[i] - 0.5) + 0.04 * (coarse[i] - 0.5) + (1.0 - flake) * 0.2
                fm = nz.smoothstep(0.668, 0.686, fv)
                if fm > 0.0:
                    ur = 152 + c * 26 + (g - 0.5) * 8
                    ug = 136 + c * 24 + (g - 0.5) * 8
                    ub = 116 + c * 20 + (g - 0.5) * 8
                    r = r + (ur - r) * fm
                    gg = gg + (ug - gg) * fm
                    b = b + (ub - b) * fm
                rim = nz.smoothstep(0.656, 0.668, fv) * (1.0 - nz.smoothstep(0.668, 0.678, fv))
                if rim > 0.0:
                    r += rim * 24
                    gg += rim * 22
                    b += rim * 20
            ck = crackf[i] * cracks
            if ck > 0.02:
                r -= ck * 64
                gg -= ck * 62
                b -= ck * 58
            ck = crack2[i] * cracks * 0.55
            if ck > 0.02:
                r -= ck * 40
                gg -= ck * 38
                b -= ck * 36
            _store2(out, i, r, gg, b)
    return out


# ── Corrugated metal (painted or bare, with rust, seams and bolts) ───────────────────────────
def corrugated(N, seed=41, base=(128, 140, 150), period=32, horizontal=False, rust=0.5,
               seams=True, fade=0.35, bolt=True):
    low = nz.fbm(N, 2, 3, seed)
    lowf = nz.fbm(N, 3, 3, seed + 2)
    rustf = nz.fbm(N, 4, 3, seed + 5, warp=(low, low), amp=6.0)
    rdet = nz.fbm(N, 20, 3, seed + 9)
    streakf = nz.fbm(N, 24, 3, seed + 13, stretch=0.08)
    hair = nz.fbm(N, 40, 2, seed + 17, stretch=0.5)
    br, bg, bb = base
    rust_stops = [(0.0, (58, 36, 26)), (0.35, (100, 54, 32)), (0.65, (138, 78, 42)),
                  (0.85, (166, 102, 56)), (1.0, (188, 126, 74))]
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        sy = y % 256
        for x in range(N):
            i = row + x
            g = _hash(x, y, seed)
            a = y if horizontal else x
            ph = TAU * ((a % period) + 0.5) / period
            cw = math.cos(ph)
            sw = math.sin(ph)
            shade = 0.80 + 0.20 * sw
            spec = max(0.0, cw * 0.85 + 0.25) ** 5
            lo = lowf[i] - 0.5
            # paint fading toward grey, slight large-scale variation
            r = br + (152 - br) * (lo * 2.0 * fade + fade * 0.2)
            gg = bg + (153 - bg) * (lo * 2.0 * fade + fade * 0.2)
            b = bb + (150 - bb) * (lo * 2.0 * fade + fade * 0.2)
            r = r * shade + spec * 34 + (g - 0.5) * 6
            gg = gg * shade + spec * 34 + (g - 0.5) * 6
            b = b * shade + spec * 36 + (g - 0.5) * 6
            # thin scratches
            if hair[i] < 0.30 and g < 0.30:
                r += 22
                gg += 22
                b += 24
            # rust blotches, heavier in the valleys and under the seam
            rv = rustf[i] + 0.10 * (rdet[i] - 0.5) - 0.08 * max(0.0, cw)
            if seams:
                rv += 0.14 if sy < 20 else 0.0
            rm = nz.smoothstep(0.585, 0.70, rv) * rust * 1.6
            if rm > 0.0:
                if rm > 1.0:
                    rm = 1.0
                rc = nz.ramp(rdet[i] * 0.75 + (lowf[i] - 0.5) * 0.4, rust_stops)
                r = r + (rc[0] * shade - r) * rm
                gg = gg + (rc[1] * shade - gg) * rm
                b = b + (rc[2] * shade - b) * rm
            # rust drips running down the valleys
            dr = nz.smoothstep(0.66, 0.9, streakf[i]) * rust * 0.85
            if dr > 0.0 and cw < 0.35:
                r = r + (118 - r) * dr
                gg = gg + (62 - gg) * dr
                b = b + (34 - b) * dr
            if seams:
                sxm = x % 256
                if sy < 3:
                    d = 0.42 if sy < 2 else 0.25
                    r *= 1.0 - d
                    gg *= 1.0 - d
                    b *= 1.0 - d
                elif sy == 3:
                    r += 16
                    gg += 16
                    b += 18
                if bolt and 3 <= sy <= 15 and (sxm % 64) >= 28 and (sxm % 64) <= 36:
                    dx = (sxm % 64) - 32
                    dy = sy - 9
                    d2 = dx * dx + dy * dy
                    if d2 <= 22:
                        if dx + dy < -2:
                            r += 26
                            gg += 26
                            b += 28
                        elif dx + dy > 3:
                            r -= 34
                            gg -= 34
                            b -= 34
                        else:
                            r -= 10
                            gg -= 10
                            b -= 10
            _store2(out, i, r, gg, b)
    return out


# ── Rusted steel plate with rivets ───────────────────────────────────────────────────────────
def rusted_steel(N, seed=51, paint=(96, 102, 106), rust=0.55, rivets=True):
    mott = nz.fbm(N, 4, 4, seed)
    fine = nz.fbm(N, 28, 3, seed + 3)
    low = nz.fbm(N, 2, 3, seed + 5)
    rustf = nz.fbm(N, 4, 3, seed + 7, warp=(low, low), amp=5.0)
    rdet = nz.fbm(N, 18, 3, seed + 9, warp=(low, low), amp=3.0)
    streakf = nz.fbm(N, 24, 3, seed + 11, stretch=0.08)
    stops = [(0.0, (48, 32, 24)), (0.3, (86, 48, 30)), (0.55, (124, 68, 38)),
             (0.8, (158, 94, 52)), (1.0, (184, 122, 72))]
    pr, pg, pb = paint
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        cy = y % 128
        for x in range(N):
            i = row + x
            cx = x % 128
            g = _hash(x, y, seed)
            mo = mott[i] - 0.5
            fi = fine[i] - 0.5
            # surviving paint, scratched
            r = pr + mo * 26 + fi * 14 + (g - 0.5) * 8
            gg = pg + mo * 26 + fi * 14 + (g - 0.5) * 8
            b = pb + mo * 26 + fi * 14 + (g - 0.5) * 8
            if g > 0.985:
                r += 30
                gg += 30
                b += 32
            # rust mask: blobby patches, ragged through the fine detail
            fv = rustf[i] + 0.16 * (rdet[i] - 0.5)
            rm = nz.smoothstep(0.505, 0.635, fv) * rust * 1.9
            if rm > 0.0:
                if rm > 1.0:
                    rm = 1.0
                rc = nz.ramp(nz.clamp(rdet[i] * 0.85 + (mott[i] - 0.5) * 0.3), stops)
                r = r + (rc[0] - r) * rm
                gg = gg + (rc[1] - gg) * rm
                b = b + (rc[2] - b) * rm
                if rm > 0.5 and g < 0.03:
                    r -= 28
                    gg -= 22
                    b -= 18
            # rust weeping down from the upper seam
            dr = nz.smoothstep(0.60, 0.9, streakf[i]) * rust
            if dr > 0.0:
                r = r + (112 - r) * dr * 0.8
                gg = gg + (58 - gg) * dr * 0.8
                b = b + (32 - b) * dr * 0.8
            # plate seams every 128 px and rivets along them
            if rivets:
                if cx < 2 or cy < 2:
                    r *= 0.62
                    gg *= 0.62
                    b *= 0.62
                elif cx == 2 or cy == 2:
                    r += 18
                    gg += 18
                    b += 18
                dx = cx - 18
                dy = cy - 18
                d2 = dx * dx + dy * dy
                if d2 <= 30:
                    rim = 0.5 + 0.5 * math.cos(d2 * 0.24)
                    if dx + dy < -2:
                        r += 24 + rim * 8
                        gg += 24 + rim * 8
                        b += 24 + rim * 8
                    elif dx + dy > 4:
                        r -= 30
                        gg -= 30
                        b -= 30
                    else:
                        r -= 8
                        gg -= 8
                        b -= 8
            _store2(out, i, r, gg, b)
    return out


# ── Asphalt with aggregate, cracks and repair patches ────────────────────────────────────────
def asphalt(N, seed=61, base=(56, 56, 60), cracks=1.0, agg=0.11):
    mott = nz.fbm(N, 4, 5, seed)
    low = nz.fbm(N, 2, 3, seed + 3)
    crackf = nz.crack_lines(N, 3, seed + 5, width=0.020, warp=(low, low), amp=6.0, octaves=3)
    crack2 = nz.crack_lines(N, 8, seed + 6, width=0.014, octaves=3)
    patchn = nz.fbm(N, 2, 3, seed + 9, warp=(low, low), amp=5.0)
    oil = nz.fbm(N, 5, 3, seed + 11)
    br, bg, bb = base
    out = bytearray(N * N * 3)
    for y in range(N):
        row = y * N
        for x in range(N):
            i = row + x
            h = _hash(x, y, seed)
            h2 = _hash(x, y, seed + 1)
            mo = mott[i] - 0.5
            r = br + mo * 22 + (h2 - 0.5) * 8
            gg = bg + mo * 22 + (h2 - 0.5) * 8
            b = bb + mo * 22 + (h2 - 0.5) * 10
            # repair patch: darker, fresher, with a tar edge
            pv = patchn[i] + 0.03 * (mott[i] - 0.5)
            pm = nz.smoothstep(0.655, 0.668, pv)
            if pm > 0.0:
                r = r + (42 - r) * pm * 0.85
                gg = gg + (43 - gg) * pm * 0.85
                b = b + (48 - b) * pm * 0.85
            rim = nz.smoothstep(0.644, 0.655, pv) * (1.0 - pm)
            if rim > 0.0:
                r -= rim * 9
                gg -= rim * 9
                b -= rim * 9
            # aggregate stones (fewer inside a fresh patch)
            aa = agg * (1.0 - 0.6 * pm)
            if h < aa:
                t = h / aa
                if t < 0.35:
                    sr, sg, sb = 142, 136, 126
                elif t < 0.7:
                    sr, sg, sb = 112, 108, 100
                else:
                    sr, sg, sb = 82, 78, 74
                k = 0.45 + 0.45 * h2
                r = r + (sr - r) * k
                gg = gg + (sg - gg) * k
                b = b + (sb - b) * k
            elif h > 0.90:
                r -= 12
                gg -= 12
                b -= 12
            ck = crackf[i] * cracks
            if ck > 0.03:
                r = r + (20 - r) * ck
                gg = gg + (20 - gg) * ck
                b = b + (23 - b) * ck
                if ck < 0.35:
                    r += 16 * (0.35 - ck) * 2.0
                    gg += 16 * (0.35 - ck) * 2.0
                    b += 16 * (0.35 - ck) * 2.0
            c2 = crack2[i] * 0.55 * cracks
            if c2 > 0.05:
                r -= c2 * 26
                gg -= c2 * 26
                b -= c2 * 26
            om = nz.smoothstep(0.66, 0.84, oil[i])
            if om > 0.0:
                r -= om * 9
                gg -= om * 9
                b -= om * 8
            _store2(out, i, r, gg, b)
    return out
