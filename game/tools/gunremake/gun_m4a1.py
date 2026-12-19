"""Builder for the m4a1 remake: one function returning (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm)."""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_TAG, MeshBuilder, add_box, add_cyl, add_disc, add_loft, add_rail,
                        add_recess, add_screw, add_side_rail, decal)
from remake_parts import curved_mag, side_pins, sling_loop



# ════════════════════════════════════════════════════════════════════════════════
# 2. M4A1  (A006, "m4a1"): 841 mm, flat-top rail, quad-rail handguard, telescoping stock
# ════════════════════════════════════════════════════════════════════════════════
M4A1_SIGHT_Y = 68.0


def build_m4a1():
    mb = MeshBuilder()
    SIGHT_Y = M4A1_SIGHT_Y
    # ── body: upper and lower receiver ────────────────────────────────────────
    mb.use("body")
    add_box(mb, (6, 16, 0), (240, 44, 42), bevel=5, band="STEEL")                 # upper receiver
    add_box(mb, (-22, -22, 0), (230, 36, 40), bevel=4, band="STEEL")              # lower receiver
    add_box(mb, (66, -60, 0), (62, 52, 42), bevel=4, band="STEEL")                # magwell
    add_box(mb, (66, -88, 0), (72, 10, 48), bevel=3, band="STEEL")                # magwell flare
    add_recess(mb, (66, -94, 0), (56, 2.4, 34))
    add_box(mb, (-122, 6, 0), (10, 50, 44), bevel=2, band="STEEL")                # receiver end plate
    add_box(mb, (20, 18, 21.4), (74, 28, 2.4), bevel=1.0, band="STEEL")           # port boss
    for cx, cy, sx, sy in ((20, 31.0, 64, 3), (20, 5.0, 64, 3), (53, 18, 3, 24), (-13, 18, 3, 24)):
        add_recess(mb, (cx, cy, 22.75), (sx, sy, 1.4))
    add_box(mb, (-24, 16, 23.4), (14, 20, 10), bevel=3, band="STEEL", rot=(0, 25, 0))  # brass deflector
    add_cyl(mb, (-42, 16, 21.0), (-42, 16, 32.0), 8.4, seg=16, band="STEEL", bevel=1.5)   # forward assist
    add_cyl(mb, (-42, 16, 31.4), (-42, 16, 36.6), 6.6, seg=14, band="DARK", bevel=1.2)
    add_box(mb, (-16, -14, -21.8), (34, 12, 4), bevel=1.5, band="STEEL")          # bolt catch (left)
    add_box(mb, (-33, -14, -24.4), (10, 20, 4), bevel=1.5, band="STEEL")
    add_cyl(mb, (40, -34, 20.5), (40, -34, 26.0), 8.2, seg=16, band="STEEL", bevel=1.2)   # mag release
    add_cyl(mb, (40, -34, 20.5), (40, -34, 23.0), 10.4, seg=16, band="DARK")      # mag release fence
    for px, py in ((84, -30), (-58, -28)):
        add_cyl(mb, (px, py, -21.6), (px, py, 21.6), 4.4, seg=12, band="STEEL", bevel=1.0)  # takedown pins
    side_pins(mb, (-8, -40), -32, 20.2, r=3.0)                                    # trigger pins
    add_box(mb, (-70, -24, 0), (10, 14, 44), bevel=2.0, band="DARK")              # selector channel
    for sz in (1, -1):                                                            # selector lever both sides
        add_cyl(mb, (-70, -24, sz * 20.0), (-70, -24, sz * 25.6), 6.6, seg=14, band="STEEL", bevel=1.2)
        add_box(mb, (-55, -24, sz * 26.6), (34, 8, 4), bevel=1.5, band="STEEL", rot=(0, 0, -18))
        add_box(mb, (-40, -33, sz * 26.9), (10, 8, 4.2), bevel=1.2, band="ACCENT", rot=(0, 0, -18))
    add_box(mb, (-90, -30, 0), (26, 18, 36), bevel=3, band="STEEL")               # front of grip block
    add_box(mb, (-134, 8, 0), (26, 26, 30), bevel=4, band="DARK")                 # buffer tube collar ring

    # ── rail: receiver top rail, handguard top, side and bottom rails ─────────
    mb.use("rail")
    add_rail(mb, -104, 120, 41.5, width=21.2, base_h=7.0, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    for cx in (-90, -20, 50, 110):
        add_recess(mb, (cx, 37.6, 0), (7, 2.4, 12))                               # cross slots between teeth
    add_rail(mb, 152, 360, 34.5, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    add_side_rail(mb, 160, 300, z=22.0, y=6, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8,
                  band="STEEL", side=1)
    add_side_rail(mb, 160, 300, z=-22.0, y=6, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8,
                  band="STEEL", side=-1)
    add_box(mb, (230, -26.0, 0), (106, 6.5, 21.2), bevel=1.2, band="STEEL")       # bottom rail base
    for i in range(10):
        add_box(mb, (182.0 + i * 10.4, -31.4, 0), (5.8, 5.0, 19.0), bevel=0.9, band="STEEL")

    # ── handguard: free-float quad rail tube ──────────────────────────────────
    mb.use("handguard")
    add_cyl(mb, (126, 0, 0), (146, 0, 0), 17.5, seg=20, band="DARK", bevel=2.0)   # barrel nut / delta ring
    add_cyl(mb, (132, 0, 0), (140, 0, 0), 19.5, seg=20, band="STEEL", bevel=1.4)
    add_cyl(mb, (142, 0, 0), (150, 0, 0), 19.5, seg=20, band="STEEL", bevel=1.4)
    add_box(mb, (256, 4, 0), (212, 52, 44), bevel=11, band="STEEL")               # handguard body
    add_box(mb, (366, 4, 0), (10, 50, 42), bevel=3, band="STEEL")                 # front cap
    for hx in (180, 216, 252, 288, 324):                                          # vents / slots
        for sz in (1, -1):
            add_recess(mb, (hx, 4, sz * 22.2), (26, 10, 1.6))
        add_recess(mb, (hx, -22.2, 0), (26, 1.6, 14))
    for rx in (192, 228, 264, 300, 336):                                          # top slots under the rail
        add_recess(mb, (rx, 30.2, 0), (14, 1.6, 12))
    add_box(mb, (256, 38, 0), (200, 3.2, 14), bevel=1.0, band="STEEL")            # top cover strip

    # ── barrel: barrel, gas block, gas tube, flash hider, bayonet lug ─────────
    mb.use("barrel")
    add_cyl(mb, (140, 0, 0), (404, 0, 0), 9.0, seg=20, band="STEEL")
    add_cyl(mb, (356, 17, 0), (388, 17, 0), 3.4, seg=10, band="STEEL")            # gas tube
    add_box(mb, (382, 2, 0), (24, 42, 30), bevel=3, band="STEEL")                 # gas block
    add_box(mb, (382, -24, 0), (14, 14, 10), bevel=2, band="STEEL")               # bayonet lug
    add_cyl(mb, (382, 2, -16.0), (382, 2, 16.0), 3.4, seg=10, band="DARK")
    add_cyl(mb, (402, 0, 0), (424, 0, 0), 8.2, seg=20, band="STEEL")
    add_cyl(mb, (417, 0, 0), (423, 0, 0), 13.0, seg=20, band="DARK", bevel=1.4)   # crush washer
    add_cyl(mb, (422, 0, 0), (440, 0, 0), 11.6, seg=20, band="STEEL", bevel=2.2)  # birdcage flash hider
    add_recess(mb, (430.5, 0, 0), (17, 4.6, 24.4))
    add_recess(mb, (430.5, 0, 0), (17, 24.4, 4.6))
    add_cyl(mb, (437, 0, 0), (440, 0, 0), 12.4, seg=20, band="DARK", bevel=1.0)   # crown ring

    # ── stock: buffer tube, collapsible stock, butt pad ───────────────────────
    mb.use("stock")
    add_cyl(mb, (-292, 8, 0), (-128, 8, 0), 15.0, seg=20, band="STEEL")           # buffer tube
    add_cyl(mb, (-288, 8, 0), (-280, 8, 0), 16.4, seg=20, band="DARK", bevel=1.6)
    for i in range(6):                                                            # position holes
        add_recess(mb, (-176 - i * 14, 8, 0), (6, 3, 31))
    add_cyl(mb, (-136, 8, 0), (-122, 8, 0), 20.0, seg=20, band="STEEL", bevel=2.0)  # castle nut
    for i in range(3):
        add_recess(mb, (-129, 8, 0), (4, 5, 42), rot=(0, 0, 20 + i * 60))
    add_box(mb, (-326, 0, 0), (150, 74, 42), bevel=9, band="POLY", rot=(0, 0, -1))  # stock body
    add_box(mb, (-322, 33, 0), (126, 18, 36), bevel=6, band="POLY")               # cheek riser
    add_box(mb, (-394, -4, 0), (10, 86, 44), bevel=4, band="DARK")                # butt pad
    for i in range(5):
        add_box(mb, (-400.0, -38 + i * 17, 0), (1.8, 6, 38), bevel=0.6, band="DARK")
    add_box(mb, (-270, -40, 0), (42, 10, 14), bevel=2.5, band="STEEL", rot=(0, 0, -12))  # adjust lever
    add_cyl(mb, (-268, 8, 20.0), (-268, 8, 26.5), 7.0, seg=14, band="STEEL", bevel=1.2)  # QD socket
    add_cyl(mb, (-332, -16, 20.0), (-332, -16, 26.0), 5.2, seg=12, band="STEEL", bevel=1.0)
    for sz in (1, -1):
        add_recess(mb, (-332, 10, sz * 21.2), (44, 6, 1.6))                       # stock slots
        add_recess(mb, (-262, -22, sz * 21.2), (20, 5, 1.6))
    sling_loop(mb, -382, -68, -23.0, h=20.0, w=14.0, band="DARK")
    decal(mb, -356, -288, 8, 28, 21.12, DECAL_TAG, facing=1)

    # ── grip: polymer pistol grip with rubber panels ──────────────────────────
    mb.use("grip")
    add_box(mb, (-104, -100, 0), (44, 116, 34), bevel=8, band="POLY", rot=(0, 0, -18))
    add_box(mb, (-82, -44, 0), (32, 14, 28), bevel=4, band="POLY", rot=(0, 0, -8))   # beavertail
    for sz in (1, -1):
        add_box(mb, (-108, -104, sz * 15.4), (28, 78, 3), bevel=2, band="DARK", rot=(0, 0, -18))
        for gy in (-76, -100, -124):
            add_box(mb, (-97 - (gy + 104) * 0.325, gy, sz * 17.0), (22, 6, 1.8), bevel=0.7, band="DARK", rot=(0, 0, -18))
    add_box(mb, (-120, -158, 0), (44, 8, 34), bevel=2, band="DARK", rot=(0, 0, -18))
    add_cyl(mb, (-120, -164, 0), (-120, -156, 0), 5.0, seg=12, band="STEEL", bevel=1.0)  # grip screw

    # ── trigger: guard and trigger ────────────────────────────────────────────
    mb.use("trigger")
    add_box(mb, (-12, -76, 0), (84, 5, 20), bevel=2, band="STEEL")
    add_box(mb, (28, -58, 0), (5, 36, 20), bevel=2, band="STEEL")
    add_box(mb, (2, -58, 0), (7, 30, 7), bevel=2, band="STEEL", rot=(0, 0, 8))
    add_recess(mb, (-12, -73.2, 0), (40, 1.2, 8))

    # ── magazine: 30-round curved STANAG box ──────────────────────────────────
    mb.use("magazine")
    curved_mag(mb, 64.0, -92.0, 290.0, 166.0, 31.0, 12.5, n=13, band="POLY", bevel=4.5,
               floor_size=(66, 10, 29), ribs=(3, 6, 9, 11), spine=True)
    add_box(mb, (64, -97, 0), (64, 10, 27), bevel=2, band="STEEL")                # top collar
    add_box(mb, (64, -104, 0), (50, 5, 22), bevel=1.4, band="DARK")               # mag catch lug

    # ── bolt: charging handle, bolt carrier, dust cover ───────────────────────
    mb.use("bolt")
    add_cyl(mb, (-112, 36, 0), (-150, 36, 0), 4.6, seg=12, band="STEEL")
    add_box(mb, (-157, 36, 0), (10, 10, 58), bevel=2.5, band="STEEL")             # T-handle
    add_box(mb, (-161, 36, -30), (12, 8, 12), bevel=2, band="DARK")               # latch
    add_box(mb, (20, 18, 22.2), (54, 14, 3.6), bevel=0.9, band="STEEL")           # bolt carrier
    add_recess(mb, (20, 18, 24.2), (36, 4, 0.8))
    add_box(mb, (44, 20, 24.0), (10, 6, 1.2), bevel=0.5, band="DARK")
    add_cyl(mb, (20, 4, 21.0), (20, 4, 23.4), 3.6, seg=12, band="STEEL")          # dust cover hinge
    add_box(mb, (20, -13, 24.8), (62, 26, 2.2), bevel=1.0, band="STEEL", rot=(0, 0, -8))  # open dust cover

    # ── sights: flip-up rear aperture on the rail, A-frame front post ─────────
    mb.use("sights")
    add_box(mb, (-86, 51, 0), (34, 10, 26), bevel=2.5, band="STEEL")              # rear clamp
    add_box(mb, (-86, 60, 0), (16, 14, 22), bevel=2.0, band="STEEL")              # rear tower
    add_cyl(mb, (-86, 52, 14.0), (-86, 52, 20.0), 5.0, seg=12, band="STEEL", bevel=1.0)   # windage knob
    add_cyl(mb, (-99, SIGHT_Y, 0), (-93, SIGHT_Y, 0), 9.6, seg=18, band="STEEL", bevel=1.2)  # aperture disc
    add_cyl(mb, (-100.5, SIGHT_Y, 0), (-91.5, SIGHT_Y, 0), 4.0, seg=12, band="DARK")          # aperture hole
    for sz in (1, -1):
        add_box(mb, (-87, SIGHT_Y, sz * 11.0), (12, 24, 4), bevel=1.2, band="STEEL")          # protective ears
    add_box(mb, (382, 28, 0), (28, 14, 30), bevel=3, band="STEEL")                # front sight base
    add_box(mb, (382, 38, 0), (22, 6, 28), bevel=2.0, band="STEEL")
    for sz in (1, -1):
        add_box(mb, (382, SIGHT_Y - 4.0, sz * 9.0), (12, 44, 6), bevel=1.5, band="STEEL")    # A-frame ears
    add_box(mb, (382, SIGHT_Y + 20.0, 0), (12, 4, 23), bevel=1.2, band="STEEL")   # ear bridge
    add_box(mb, (382, SIGHT_Y, 0), (4, 38, 3.2), bevel=0.8, band="DARK")          # front post
    add_cyl(mb, (382, 2, -17.0), (382, 2, 17.0), 3.8, seg=12, band="STEEL", bevel=1.0)   # gas block cross bolt

    # markings: main plate on the upper receiver right side, calibre + tag on the left
    decal(mb, -112, -34, 4, 27, 21.12, DECAL_MAIN, facing=1)
    decal(mb, 40, 90, -80, -68, 21.12, DECAL_CAL, facing=1)
    decal(mb, -105, -25, -20, 18, -21.12, DECAL_TAG, facing=-1)
    return mb, (440.0, 0.0, 0.0), (20.0, 18.0, 24.4), SIGHT_Y
