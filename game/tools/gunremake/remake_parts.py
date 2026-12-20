"""Shared detail helpers for the six new gun builders."""
from __future__ import annotations

import math

from remake_lib import add_box, add_cyl, add_screw, add_sweep_xy, add_torus


def curved_mag(mb, x_top, y_top, radius, arc_len, half_depth, half_width, n=14, band="POLY", bevel=4.5,
               floor_size=None, floor_band="DARK", ribs=(4, 7, 10), rib_band="DARK", spine=True,
               curve_sign=1.0, corner=None, floor_thick=9.0):
    """Curved box magazine, top at (x_top, y_top), going down and curving forward.

    radius is the bend radius; arc_len is the length along the curve.  curve_sign = -1 makes
    the magazine curve rearward instead.  Returns the stations (cx, cy, angle).
    """
    stations = []
    for i in range(n):
        s = arc_len * i / (n - 1)
        phi = s / radius
        cx = x_top + curve_sign * radius * (1.0 - math.cos(phi))
        cy = y_top - radius * math.sin(phi)
        stations.append((cx, cy, phi * curve_sign - math.pi * 0.5))
    cr = corner if corner is not None else max(2.0, min(half_depth, half_width) * 0.34)
    add_sweep_xy(mb, [(cx, cy, ang, half_depth, half_width, cr) for cx, cy, ang in stations],
                 band=band, nc=3, crease=42.0)
    ex, ey, ea = stations[-1]
    tx, ty = math.cos(ea), math.sin(ea)
    nx, ny = -ty, tx
    deg = math.degrees(ea)
    fs = floor_size or (2.0 * half_depth + 7.0, floor_thick, 2.0 * half_width + 5.0)
    add_box(mb, (ex + tx * (floor_thick * 0.5 + 1.0), ey + ty * (floor_thick * 0.5 + 1.0), 0.0),
            fs, bevel=2.2, band=floor_band, rot=(0, 0, deg), crease=30.0)
    for k in ribs:
        if k >= len(stations):
            continue
        cx, cy, ang = stations[k]
        d = math.degrees(ang)
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * (half_width + 0.8)), (4.2, 20.0, 2.2), bevel=0.9,
                    band=rib_band, rot=(0, 0, d), crease=28.0)
        if spine:
            add_box(mb, (cx - nx * (half_depth + 0.7) * curve_sign, cy - ny * (half_depth + 0.7) * curve_sign, 0.0),
                    (3.8, 22.0, 2.0 * half_width - 8.0), bevel=0.9, band=rib_band, rot=(0, 0, d), crease=28.0)
    return stations


def sling_loop(mb, x, y, z, h=26.0, w=18.0, t=3.6, band="DARK", plane="xy"):
    """Rounded rectangular sling loop made from four small rounded tubes."""
    if plane == "xy":
        # top/bottom along X, sides along Y
        for s in (-1, 1):
            add_cyl(mb, (x - w * 0.5, y + s * h * 0.5, z), (x + w * 0.5, y + s * h * 0.5, z), t * 0.5,
                    seg=8, band=band, bevel=t * 0.2)
        for s in (-1, 1):
            add_cyl(mb, (x + s * w * 0.5, y - h * 0.5, z), (x + s * w * 0.5, y + h * 0.5, z), t * 0.5,
                    seg=8, band=band, bevel=t * 0.2)
    else:
        for s in (-1, 1):
            add_cyl(mb, (x - w * 0.5, y, z + s * h * 0.5), (x + w * 0.5, y, z + s * h * 0.5), t * 0.5,
                    seg=8, band=band, bevel=t * 0.2)
        for s in (-1, 1):
            add_cyl(mb, (x + s * w * 0.5, y, z - h * 0.5), (x + s * w * 0.5, y, z + h * 0.5), t * 0.5,
                    seg=8, band=band, bevel=t * 0.2)


def sling_ring(mb, x, y, z, radius=10.0, tube=2.2, band="DARK", axis=(0, 0, 1)):
    add_torus(mb, (x, y, z), axis, radius, tube, band=band, seg=16, tube_seg=6)


def side_pins(mb, xs, y, z, r=3.6, h=2.2, band="STEEL"):
    """Rivet / pin heads on both sides of the receiver (z = half width)."""
    for x in xs:
        for s in (1, -1):
            add_screw(mb, (x, y, s * z), (0, 0, s), r=r, h=h, band=band)


def side_lever(mb, x, y, z, w, h, angle=0.0, band="STEEL", thick=4.0):
    add_box(mb, (x, y, z), (w, h, thick), bevel=1.6, band=band, rot=(0, 0, angle), crease=30.0)
