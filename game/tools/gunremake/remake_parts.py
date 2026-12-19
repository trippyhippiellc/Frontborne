"""Shared detail helpers for the six gun builders (curved magazine, sling loop, side pins)."""
from __future__ import annotations

import math

from remake_lib import add_box, add_loft, add_screw


def curved_mag(mb, x_top, y_top, radius, arc_len, half_depth, half_width, n=13, band="POLY", bevel=4.5,
               floor_size=None, floor_band="DARK", ribs=(4, 7, 10), rib_band="DARK", spine=True):
    """Curved box magazine: top at (x_top, y_top) going down and curving forward (radius, arc_len).
    Returns the list of stations (cx, cy, angle)."""
    stations = []
    for i in range(n):
        s = arc_len * i / (n - 1)
        phi = s / radius
        cx = x_top + radius * (1.0 - math.cos(phi))
        cy = y_top - radius * math.sin(phi)
        stations.append((cx, cy, phi - math.pi / 2.0))
    add_loft(mb, [(cx, cy, ang, half_depth, half_width) for cx, cy, ang in stations], band=band, bevel=bevel)
    ex, ey, ea = stations[-1]
    deg = math.degrees(ea)
    tx, ty = math.cos(ea), math.sin(ea)
    fs = floor_size or (2.0 * half_depth + 6.0, 10.0, 2.0 * half_width + 4.0)
    add_box(mb, (ex + tx * 4.0, ey + ty * 4.0, 0.0), fs, bevel=2.5, band=floor_band, rot=(0, 0, deg))
    for k in ribs:
        if k >= len(stations):
            continue
        cx, cy, ang = stations[k]
        d = math.degrees(ang)
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * (half_width + 1.0)), (5.0, 24.0, 2.2), bevel=0.8, band=rib_band, rot=(0, 0, d))
        if spine:
            nx, ny = math.cos(ang), math.sin(ang)
            add_box(mb, (cx - nx * (half_depth + 0.8), cy - ny * (half_depth + 0.8), 0.0),
                    (4.0, 26.0, 2.0 * half_width - 8.0), bevel=0.8, band=rib_band, rot=(0, 0, d))
    return stations


def sling_loop(mb, x, y, z, h=26.0, w=18.0, t=4.0, band="DARK"):
    """Small rectangular sling loop in the X-Y plane at depth z."""
    add_box(mb, (x, y + h * 0.5, z), (w, t, t), bevel=1.0, band=band)
    add_box(mb, (x, y - h * 0.5, z), (w, t, t), bevel=1.0, band=band)
    add_box(mb, (x + w * 0.5, y, z), (t, h, t), bevel=1.0, band=band)
    add_box(mb, (x - w * 0.5, y, z), (t, h, t), bevel=1.0, band=band)


def side_pins(mb, xs, y, z, r=3.6, h=2.2, band="STEEL"):
    """Rivet / pin heads on both sides of the receiver (z = half width)."""
    for x in xs:
        for s in (1, -1):
            add_screw(mb, (x, y, s * z), (0, 0, s), r=r, h=h, band=band)
