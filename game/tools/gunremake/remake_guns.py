"""Procedural high-detail remakes of the six most-used original Frontborne weapons.

Each builder returns (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm).  Units are millimetres at
2.33 mm per native game unit, so every gun keeps its real-world length in the game (0.233 cm per
unit): AK-74 943 mm, M4A1 841 mm, MP5 680 mm, AWP 1170 mm, M870 978 mm, Glock 23 186 mm.

Axes: X forward along the barrel (muzzle at +X), Y up, Z right of the shooter.  Bore axis is
y = 0, z = 0 in the middle of the gun.  `sight_y` is the height of the iron-sight line above the
bore; front and rear sights are both built around it and the first-person preview camera sits on
it, so the sight line is at screen centre.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_TAG, MeshBuilder, add_box, add_cyl, add_disc, add_loft,
                        add_rail, add_recess, add_screw, add_side_rail, decal)


# ── shared detail helpers ───────────────────────────────────────────────────────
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


# ════════════════════════════════════════════════════════════════════════════════
# 1. AK-74  (A013, "ak74"): 943 mm, fixed wood stock, 30-round curved magazine
# ════════════════════════════════════════════════════════════════════════════════
AK74_SIGHT_Y = 64.0


def build_ak74():
    mb = MeshBuilder()
    SIGHT_Y = AK74_SIGHT_Y
    # ── body: stamped receiver, dust cover, trunnions ─────────────────────────
    mb.use("body")
    add_box(mb, (-45, -4, 0), (310, 44, 42), bevel=4, band="STEEL")              # receiver shell
    add_box(mb, (-40, 26, 0), (296, 34, 40), bevel=7, band="STEEL")              # dust cover
    for rx, rw in ((-132, 104), (-42, 104), (44, 84)):                           # dust cover stiffening ribs
        add_box(mb, (rx, 44.0, 0), (rw, 3.4, 13), bevel=1.2, band="STEEL")
    add_box(mb, (-188, 38, 0), (16, 10, 30), bevel=2.5, band="STEEL")            # cover rear latch
    add_cyl(mb, (-196, 36, 0), (-196, 36, 10), 4.0, seg=10, band="STEEL", bevel=1.0)
    add_box(mb, (122, 4, 0), (30, 56, 44), bevel=4, band="STEEL")                # front trunnion
    add_box(mb, (-208, -2, 0), (20, 52, 40), bevel=3, band="STEEL")              # rear trunnion
    add_box(mb, (88, -25, 0), (54, 14, 38), bevel=2.5, band="STEEL")             # magwell lip
    add_recess(mb, (88, -33, 0), (40, 2.4, 28))
    add_box(mb, (156, 26, 0), (40, 26, 34), bevel=3, band="STEEL")               # rear sight block
    add_box(mb, (156, 42, 0), (34, 8, 28), bevel=2.5, band="STEEL")
    add_box(mb, (-24, 0, -22.6), (128, 18, 5), bevel=1.5, band="STEEL")          # side scope dovetail (left)
    add_box(mb, (-24, 9, -25.2), (120, 4, 3), bevel=1.0, band="STEEL")
    add_box(mb, (68, 8, 21.6), (76, 30, 2.6), bevel=1.0, band="STEEL")           # ejection port boss (right)
    for cx, cy, sx, sy in ((68, 21.0, 66, 3), (68, -5.0, 66, 3), (102, 8, 3, 26), (34, 8, 3, 26)):
        add_recess(mb, (cx, cy, 23.1), (sx, sy, 1.6))
    for sx in (-170, -112, -54, 4, 62, 116):
        side_pins(mb, (sx,), -18, 21.0)
    side_pins(mb, (18, 58, 132), -8, 21.0, r=4.2)
    add_box(mb, (-45, -27, 0), (250, 4, 30), bevel=1.2, band="DARK")             # bottom seam plate
    add_box(mb, (-206, -26, 0), (16, 12, 30), bevel=2, band="STEEL")             # rear tang

    # ── rail: optic-ready top rail on the dust cover + left handguard side rail ─
    mb.use("rail")
    add_rail(mb, -162, 96, 47.0, width=20.0, base_h=7.0, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    for cx in (-130, -40, 56):                                                   # clamp bolts under the rail
        add_cyl(mb, (cx, 42.0, -11.5), (cx, 42.0, 11.5), 3.2, seg=10, band="DARK")
    add_side_rail(mb, 182, 300, z=-25.5, y=6, width=19.0, base_h=6.0, tooth_h=4.6, pitch=9.5, tooth_len=5.4,
                  band="STEEL", side=-1)

    # ── barrel: barrel, gas tube, gas block, cleaning rod, muzzle brake ───────
    mb.use("barrel")
    add_cyl(mb, (132, 0, 0), (466, 0, 0), 8.6, seg=20, band="STEEL")
    add_cyl(mb, (160, 0, 0), (172, 0, 0), 11.4, seg=20, band="STEEL", bevel=1.4)  # handguard cap seat
    add_cyl(mb, (176, 38, 0), (404, 38, 0), 10.6, seg=18, band="STEEL")           # gas tube
    add_cyl(mb, (396, 38, 0), (410, 38, 0), 12.2, seg=18, band="DARK", bevel=1.4)
    add_box(mb, (414, 16, 0), (32, 46, 30), bevel=4, band="STEEL")                # gas block
    add_box(mb, (414, -19, 0), (16, 12, 10), bevel=2, band="STEEL")               # bayonet lug
    add_cyl(mb, (316, -16, 0), (464, -16, 0), 3.6, seg=10, band="STEEL")          # cleaning rod
    add_cyl(mb, (464, -16, 0), (470, -16, 0), 5.2, seg=10, band="STEEL", bevel=1.0)
    add_cyl(mb, (462, 0, 0), (474, 0, 0), 10.6, seg=20, band="DARK", bevel=1.2)   # brake thread collar
    add_cyl(mb, (474, 0, 0), (506, 0, 0), 12.6, seg=20, band="STEEL", bevel=2.6)  # muzzle brake
    add_cyl(mb, (501, 0, 0), (506, 0, 0), 13.4, seg=20, band="DARK", bevel=1.0)   # crown ring
    for bx in (482, 494):                                                         # brake ports
        add_recess(mb, (bx, 0, 0), (6, 9, 26.4))
        add_recess(mb, (bx, 11.6, 0), (6, 3, 12))
    for i in range(4):                                                            # brake knurl rings
        add_cyl(mb, (476 + i * 3.2, 0, 0), (478 + i * 3.2, 0, 0), 13.2, seg=20, band="DARK")
    sling_loop(mb, 414, -31, -8, h=20.0, w=14.0, band="STEEL")

    # ── handguard: wood lower + upper handguard, retainer bands ───────────────
    mb.use("handguard")
    add_box(mb, (240, -9, 0), (176, 44, 44), bevel=11, band="WOOD")               # lower handguard
    add_box(mb, (240, -11, 0), (116, 48, 48), bevel=13, band="WOOD")              # palm swell
    add_box(mb, (248, 34, 0), (150, 22, 36), bevel=8, band="WOOD")                # upper handguard
    for rx in (196, 226, 256, 286):
        for sz in (1, -1):
            add_box(mb, (rx, -8, sz * 25.4), (9, 34, 4.2), bevel=2.0, band="WOOD")  # grip ribs
    add_box(mb, (248, 46.5, 0), (120, 3.2, 14), bevel=1.2, band="WOOD")           # upper handguard rib
    add_box(mb, (332, 4, 0), (10, 54, 48), bevel=2.5, band="STEEL")               # front retainer band
    add_box(mb, (150, 2, 0), (8, 46, 46), bevel=2.0, band="STEEL")                # rear retainer band
    for sz in (1, -1):
        add_recess(mb, (332, 4, sz * 24.4), (4, 16, 1.6))                          # band sling slot
    for vx in (188, 216, 244, 272, 300):                                           # lower vents
        for sz in (1, -1):
            add_recess(mb, (vx, 4, sz * 22.6), (14, 5, 1.6))

    # ── stock: fixed wood stock, butt plate, sling swivel ─────────────────────
    mb.use("stock")
    add_box(mb, (-340, -34, 0), (180, 124, 40), bevel=10, band="WOOD", rot=(0, 0, -2))   # stock body
    add_box(mb, (-234, -8, 0), (136, 62, 36), bevel=9, band="WOOD", rot=(0, 0, 8))       # wrist
    add_box(mb, (-304, 15, 0), (152, 22, 34), bevel=7, band="WOOD", rot=(0, 0, -2.5))    # comb
    add_box(mb, (-350, -85, 0), (146, 40, 38), bevel=8, band="WOOD", rot=(0, 0, -3))     # toe
    add_box(mb, (-428, -38, 0), (3.6, 138, 41), bevel=1.0, band="STEEL")                 # butt plate
    add_box(mb, (-433, -38, 0), (8, 140, 42), bevel=3.0, band="DARK")                    # butt pad
    for i in range(5):                                                                    # pad ribs
        add_box(mb, (-437.0, -84 + i * 23, 0), (1.8, 8, 36), bevel=0.6, band="DARK")
    for i in range(3):                                                                    # stock side flutes
        for sz in (1, -1):
            add_recess(mb, (-338 + i * 30, -40, sz * 20.2), (22, 5, 1.2), rot=(0, 0, -2))
    sling_loop(mb, -396, -90, -23.0, h=22.0, w=16.0, band="DARK")
    sling_loop(mb, -310, -30, 21.5, h=16.0, w=12.0, band="DARK")
    decal(mb, -404, -268, -60, -20, 20.16, DECAL_MAIN, facing=1)                          # stock marking plate

    # ── grip: bakelite pistol grip with base cap ──────────────────────────────
    mb.use("grip")
    add_box(mb, (-122, -86, 0), (42, 108, 34), bevel=9, band="WOOD", rot=(0, 0, -14))
    add_box(mb, (-104, -48, 0), (34, 26, 30), bevel=7, band="WOOD", rot=(0, 0, -14))     # neck
    add_box(mb, (-136, -142, 0), (46, 10, 36), bevel=2.5, band="STEEL", rot=(0, 0, -14))
    for gy in (-64, -88, -112):
        for sz in (1, -1):
            add_box(mb, (-119 - (gy + 86) * -0.25, gy, sz * 17.6), (34, 6, 3.2), bevel=1.5, band="WOOD", rot=(0, 0, -14))
    for gy in (-76, -124):
        for sz in (1, -1):
            add_screw(mb, (-116 - (gy + 86) * -0.25, gy, sz * 17.4), (0, 0, sz), r=3.6, h=1.8)

    # ── trigger: guard, trigger, mag release, selector lever ──────────────────
    mb.use("trigger")
    add_box(mb, (-52, -66, 0), (86, 6, 22), bevel=2.5, band="STEEL")
    add_box(mb, (-12, -52, 0), (6, 30, 22), bevel=2.0, band="STEEL")
    add_box(mb, (-38, -53, 0), (8, 32, 7), bevel=2.2, band="STEEL", rot=(0, 0, 10))
    add_box(mb, (-2, -42, 0), (6, 30, 10), bevel=2.2, band="STEEL", rot=(0, 0, -12))     # mag release paddle
    add_box(mb, (-30, 0, 23.0), (92, 12, 3.6), bevel=1.5, band="STEEL", rot=(0, 0, -4))  # selector lever (right)
    add_box(mb, (-77, 8, 25.6), (10, 20, 3.6), bevel=1.5, band="STEEL")
    add_cyl(mb, (-2, -2, 21.0), (-2, -2, 26.0), 6.4, seg=14, band="STEEL", bevel=1.2)
    add_recess(mb, (0, 12, 25.2), (5, 4, 1.0), rot=(0, 0, -20))                          # selector stops
    add_recess(mb, (12, 4, 25.2), (5, 4, 1.0), rot=(0, 0, -10))

    # ── magazine: curved 30-round steel/plum magazine ─────────────────────────
    mb.use("magazine")
    curved_mag(mb, 88.0, -34.0, 280.0, 186.0, 31.0, 12.6, n=14, band="POLY", bevel=4.5,
               floor_size=(66, 11, 30), ribs=(3, 6, 9, 11), spine=True)
    for sz in (1, -1):                                                                    # feed lips
        add_box(mb, (58, -37, sz * 8.5), (24, 7, 5), bevel=1.6, band="DARK")
    add_box(mb, (88, -36, 0), (62, 5, 28), bevel=1.2, band="DARK")                        # mag catch lug

    # ── bolt: bolt carrier in the port + right-side charging handle ───────────
    mb.use("bolt")
    add_box(mb, (68, 8, 22.2), (56, 16, 3.0), bevel=0.9, band="STEEL")
    add_recess(mb, (68, 8, 23.85), (38, 4, 0.8))
    add_box(mb, (58, 8, 23.8), (10, 9, 1.2), bevel=0.5, band="DARK")
    add_cyl(mb, (88, 14, 21.0), (88, 14, 34.0), 5.2, seg=12, band="STEEL", bevel=1.2)
    add_cyl(mb, (88, 14, 33.0), (88, 14, 42.0), 7.2, seg=14, band="STEEL", bevel=2.0)
    add_cyl(mb, (88, 14, 41.5), (88, 14, 43.5), 4.0, seg=10, band="DARK", bevel=0.8)

    # ── sights: rear notch leaf + hooded front post, both at SIGHT_Y ──────────
    mb.use("sights")
    add_box(mb, (156, 47, 0), (34, 8, 24), bevel=1.6, band="STEEL")                        # leaf base
    add_box(mb, (150, 61, 0), (66, 5, 16), bevel=1.2, band="STEEL", rot=(0, 0, 3))        # sight leaf
    add_box(mb, (150, 56.5, 0), (14, 12, 18), bevel=1.5, band="DARK")                     # slider
    for sz in (1, -1):                                                                    # rear notch ears
        add_box(mb, (120, SIGHT_Y + 5.0, sz * 7.0), (9, 14, 6), bevel=1.2, band="STEEL")
        add_cyl(mb, (156, 48, sz * 12.0), (156, 48, sz * 17.5), 5.0, seg=12, band="STEEL", bevel=1.0)
    add_recess(mb, (119.2, SIGHT_Y + 3.0, 0), (0.8, 6, 5.6))                              # notch shadow face
    add_cyl(mb, (150, 64, 0), (150, 64, 0.1), 0.1, seg=4, band="STEEL")
    add_box(mb, (452, 16, 0), (28, 38, 26), bevel=4, band="STEEL")                        # front sight base
    add_box(mb, (452, 37, 0), (24, 8, 30), bevel=2.0, band="STEEL")
    for sz in (1, -1):                                                                    # hood ears
        add_box(mb, (452, SIGHT_Y - 6.0, sz * 11.5), (10, 30, 4), bevel=1.2, band="STEEL")
    add_box(mb, (452, SIGHT_Y + 11.5, 0), (10, 4, 27), bevel=1.2, band="STEEL")            # hood bridge
    add_box(mb, (452, SIGHT_Y, 0), (4, 28, 3.2), bevel=0.8, band="DARK")                  # front post
    add_cyl(mb, (452, 2, -15.0), (452, 2, 15.0), 4.2, seg=12, band="STEEL", bevel=1.0)    # base cross screw

    # calibre + tag decals on the receiver right side (rear) and left side
    decal(mb, -196, -136, -22, -12, 21.14, DECAL_CAL, facing=1)
    decal(mb, -190, -100, 6, 20, 21.14, DECAL_TAG, facing=1)
    decal(mb, -180, -30, -20, 24, -21.14, DECAL_MAIN, facing=-1)
    return mb, (506.0, 0.0, 0.0), (68.0, 8.0, 23.9), SIGHT_Y
