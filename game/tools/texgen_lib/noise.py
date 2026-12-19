"""Tileable noise fields for the texture generator (pure Python, standard library only).

Every field is a flat list of floats of length size*size, row-major, y first.  All noise is
periodic in x and y so a field can be tiled without a seam.  Octave lattices divide the
texture size, so seams stay invisible at every octave.
"""
from __future__ import annotations

import math
import random

TAU = 2.0 * math.pi


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    if e0 == e1:
        return 0.0 if x < e0 else 1.0
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * (3.0 - 2.0 * t)


def _fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def perlin(size, period, seed, period_y=None, warp=None, amp=0.0):
    """Tileable gradient noise in about -1..1 over the texture.  `warp` = (wx, wy) fields of
    0..1 adds `amp` pixels of domain warp before sampling (makes edges ragged and organic)."""
    py = period_y if period_y else period
    rng = random.Random(seed * 7919 + period * 131 + py * 17)
    gx = [0.0] * (period * py)
    gy = [0.0] * (period * py)
    for i in range(period * py):
        a = rng.random() * TAU
        gx[i] = math.cos(a)
        gy[i] = math.sin(a)
    sx = period / size
    sy = py / size
    out = [0.0] * (size * size)
    fade = _fade
    if warp is not None:
        wx, wy = warp
        for y in range(size):
            row = y * size
            yb = y * sy
            for x in range(size):
                i = row + x
                px = x * sx + wx[i] * amp
                qy = yb + wy[i] * amp
                xi = math.floor(px)
                yi = math.floor(qy)
                fx = px - xi
                fy = qy - yi
                x0 = xi % period
                y0 = yi % py
                x1 = (x0 + 1) % period
                y1 = (y0 + 1) % py
                a = y0 * period
                b = y1 * period
                i00 = a + x0
                i10 = a + x1
                i01 = b + x0
                i11 = b + x1
                n00 = gx[i00] * fx + gy[i00] * fy
                n10 = gx[i10] * (fx - 1.0) + gy[i10] * fy
                n01 = gx[i01] * fx + gy[i01] * (fy - 1.0)
                n11 = gx[i11] * (fx - 1.0) + gy[i11] * (fy - 1.0)
                ux = fade(fx)
                uy = fade(fy)
                nx0 = n00 + (n10 - n00) * ux
                nx1 = n01 + (n11 - n01) * ux
                out[i] = nx0 + (nx1 - nx0) * uy
        return out
    for y in range(size):
        row = y * size
        yb = y * sy
        yi = math.floor(yb)
        fy = yb - yi
        y0 = yi % py
        y1 = (y0 + 1) % py
        uy = fade(fy)
        a = y0 * period
        b = y1 * period
        for x in range(size):
            px = x * sx
            xi = math.floor(px)
            fx = px - xi
            x0 = xi % period
            x1 = (x0 + 1) % period
            i00 = a + x0
            i10 = a + x1
            i01 = b + x0
            i11 = b + x1
            n00 = gx[i00] * fx + gy[i00] * fy
            n10 = gx[i10] * (fx - 1.0) + gy[i10] * fy
            n01 = gx[i01] * fx + gy[i01] * (fy - 1.0)
            n11 = gx[i11] * (fx - 1.0) + gy[i11] * (fy - 1.0)
            ux = fade(fx)
            nx0 = n00 + (n10 - n00) * ux
            nx1 = n01 + (n11 - n01) * ux
            out[row + x] = nx0 + (nx1 - nx0) * uy
    return out


def fbm(size, freq, octaves, seed, gain=0.5, ridged=False, warp=None, amp=0.0, stretch=1,
        first_seed=None):
    """Fractal sum of perlin octaves, normalised to 0..1.  `stretch` multiplies the y period
    (values above 1 stretch features along y, below 1 along x)."""
    acc = [0.0] * (size * size)
    norm = 0.0
    a = 1.0
    f = freq
    for o in range(octaves):
        sd = (seed if first_seed is None or o else first_seed) + o * 1013
        n = perlin(size, max(1, int(f)), sd, period_y=max(1, int(f * stretch)),
                   warp=warp if o == 0 else None, amp=amp if o == 0 else 0.0)
        if ridged:
            for i in range(size * size):
                v = 1.0 - abs(n[i])
                acc[i] += a * v * v
        else:
            for i in range(size * size):
                acc[i] += a * n[i]
        norm += a
        a *= gain
        f *= 2
        if f > size // 2:
            break
    inv = 1.0 / norm
    if ridged:
        return [clamp(v * inv) for v in acc]
    return [clamp(v * inv * 0.85 + 0.5) for v in acc]


def ridged_lines(size, freq, octaves, seed, width=0.08, warp=None, amp=0.0, stretch=1):
    """Thin crack-like lines: 1 on the ridge of a ridged fbm, falling to 0 at `width`."""
    r = fbm(size, freq, octaves, seed, ridged=True, warp=warp, amp=amp, stretch=stretch)
    hi = 1.0 - width
    return [smoothstep(hi, 1.0, v) for v in r]


def crack_lines(size, freq, seed, width=0.025, warp=None, amp=0.0, octaves=2, stretch=1):
    """Thin winding crack lines: 1 on the zero-crossing of a perlin sum, 0 away from it.
    (The zero set of gradient noise is a natural, continuous, tileable line.)"""
    acc = [0.0] * (size * size)
    norm = 0.0
    a = 1.0
    f = freq
    for o in range(octaves):
        n = perlin(size, max(1, int(f)), seed + o * 1013, period_y=max(1, int(f * stretch)),
                   warp=warp if o == 0 else None, amp=amp if o == 0 else 0.0)
        for i in range(size * size):
            acc[i] += a * abs(n[i])
        norm += a
        a *= 0.55
        f *= 2
        if f > size // 2:
            break
    inv = 1.0 / norm
    return [smoothstep(width, 0.0, v * inv) for v in acc]


def blur(field, size, radius=1, wrap=True):
    """Box blur a field; used for soft masks and light maps."""
    if radius <= 0:
        return field
    tmp = [0.0] * (size * size)
    out = [0.0] * (size * size)
    w = 2 * radius + 1
    for y in range(size):
        row = y * size
        for x in range(size):
            s = 0.0
            for k in range(-radius, radius + 1):
                xx = (x + k) % size if wrap else min(size - 1, max(0, x + k))
                s += field[row + xx]
            tmp[row + x] = s / w
    for y in range(size):
        for x in range(size):
            s = 0.0
            for k in range(-radius, radius + 1):
                yy = (y + k) % size if wrap else min(size - 1, max(0, y + k))
                s += tmp[yy * size + x]
            out[y * size + x] = s / w
    return out


def rand2(ix, iy, seed=0):
    """Deterministic 0..1 hash of integer cell coordinates."""
    h = (ix * 374761393 + iy * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return (h & 0xFFFFFF) / 16777216.0


def ramp(t, stops):
    """Piecewise-linear colour ramp.  stops: [(pos, (r, g, b)), ...] sorted by pos."""
    if t <= stops[0][0]:
        return stops[0][1]
    for k in range(1, len(stops)):
        p0, c0 = stops[k - 1]
        p1, c1 = stops[k]
        if t <= p1:
            u = (t - p0) / (p1 - p0) if p1 > p0 else 0.0
            return (c0[0] + (c1[0] - c0[0]) * u,
                    c0[1] + (c1[1] - c0[1]) * u,
                    c0[2] + (c1[2] - c0[2]) * u)
    return stops[-1][1]
