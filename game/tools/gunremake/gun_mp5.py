"""Builder for the mp5 remake: one function returning (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm)."""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_TAG, MeshBuilder, add_box, add_cyl, add_disc, add_loft, add_rail,
                        add_recess, add_screw, add_side_rail, decal)
from remake_parts import curved_mag, side_pins, sling_loop



# ════════════════════════════════════════════════════════════════════════════════
# 3. MP5  (A004, "mp5"): 680 mm, roller-delayed SMG, hooded front ring sight
# ════════════════════════════════════════════════════════════════════════════════
MP5_SIGHT_Y = 54.0


def build_mp5():
    mb = MeshBuilder()
    SIGHT_Y = MP5_SIGHT_Y
    # ── body: stamped receiver, trunnion, lower trigger housing ───────────────
    mb.use("body")
    add_box(mb, (-20, 4, 0), (260, 52, 40), bevel=6, band="STEEL")                # receiver
    add_box(mb, (-140, 4, 0), (14, 50, 40), bevel=3, band="STEEL")                # rear cap
    add_box(mb, (128, 4, 0), (28, 48, 38), bevel=3, band="STEEL")                 # front trunnion
    for ry in (24.0, 28.5):                                                       # top stiffening ribs
        add_box(mb, (-20, ry, 0), (232, 3.2, 26), bevel=1.2, band="STEEL")
    for cx, cy, sx, sy in ((60, 22.0, 50, 3), (60, 6.0, 50, 3), (86, 14, 3, 19), (34, 14, 3, 19)):
        add_recess(mb, (cx, cy, 20.35), (sx, sy, 1.4))
    add_box(mb, (60, 14, 19.6), (64, 28, 2.4), bevel=1.0, band="STEEL")           # ejection port boss
    add_box(mb, (-45, -36, 0), (190, 30, 38), bevel=5, band="POLY")               # trigger housing
    add_box(mb, (25, -40, 0), (60, 36, 34), bevel=4, band="POLY")                 # magwell
    add_recess(mb, (25, -57, 0), (44, 2.4, 26))
    add_box(mb, (-20, -52, 0), (92, 4, 24), bevel=1.2, band="DARK")               # housing seam
    for sx in (-132, -88, -40, 4, 46):
        side_pins(mb, (sx,), -8, 20.0, r=3.4)
    side_pins(mb, (-118, -70), -37, 19.0, r=3.0)
    add_box(mb, (-152, 6, 0), (10, 44, 42), bevel=3, band="STEEL")                # stock mount block
    add_box(mb, (150, 0, 0), (10, 40, 34), bevel=3, band="STEEL")                 # front handguard stop
    add_box(mb, (-20, 4, -21.4), (236, 12, 2.4), bevel=1.2, band="STEEL")         # receiver bulge (left)

    # ── rail: optic rail on the receiver, accessory rail under the handguard ──
    mb.use("rail")
    add_rail(mb, -74, 52, 34.0, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    for cx in (-60, -10, 40):
        add_screw(mb, (cx, 32.0, 9.0), (0, -1, 0), r=3.2, h=2.4)
    add_box(mb, (188, -36.4, 0), (112, 6.0, 21.2), bevel=1.2, band="STEEL")       # fore-end bottom rail
    for i in range(10):
        add_box(mb, (138.0 + i * 10.6, -41.4, 0), (5.8, 5.0, 19.0), bevel=0.9, band="STEEL")
    add_side_rail(mb, 140, 246, z=26.0, y=-4, width=19.0, base_h=6.0, tooth_h=4.6, pitch=9.5, tooth_len=5.4,
                  band="STEEL", side=1)

    # ── barrel: barrel, cocking tube, thread protector ────────────────────────
    mb.use("barrel")
    add_cyl(mb, (110, 0, 0), (330, 0, 0), 8.6, seg=20, band="STEEL")
    add_cyl(mb, (110, 0, 0), (124, 0, 0), 11.6, seg=20, band="STEEL", bevel=1.4)  # barrel shoulder
    add_cyl(mb, (326, 0, 0), (345, 0, 0), 10.6, seg=20, band="STEEL", bevel=2.0)  # thread protector
    add_cyl(mb, (341, 0, 0), (345, 0, 0), 8.2, seg=16, band="DARK", bevel=1.0)    # crown
    for i in range(3):
        add_cyl(mb, (331 + i * 3.0, 0, 0), (333 + i * 3.0, 0, 0), 11.4, seg=20, band="DARK")
    add_cyl(mb, (64, 30, 0), (320, 30, 0), 10.6, seg=18, band="STEEL")            # cocking tube
    add_cyl(mb, (56, 30, 0), (66, 30, 0), 12.4, seg=18, band="DARK", bevel=1.6)   # cocking tube cap
    add_box(mb, (86, 24, 0), (36, 12, 26), bevel=3, band="STEEL")                 # tube front support
    add_recess(mb, (170, 30, -11.0), (120, 5, 1.4))                               # cocking slot (left)
    add_box(mb, (300, 40, 0), (26, 22, 22), bevel=3, band="STEEL")                # front sight tower
    add_cyl(mb, (296, SIGHT_Y, 0), (314, SIGHT_Y, 0), 13.0, seg=20, band="STEEL", bevel=1.8)  # hood ring
    add_cyl(mb, (294.2, SIGHT_Y, 0), (315.8, SIGHT_Y, 0), 8.6, seg=16, band="DARK")            # hood opening

    # ── handguard: wide polymer fore-end ──────────────────────────────────────
    mb.use("handguard")
    add_box(mb, (192, -6, 0), (164, 50, 52), bevel=14, band="POLY")
    add_box(mb, (192, 12, 0), (150, 20, 40), bevel=8, band="POLY")
    for hx in (140, 170, 200, 230, 260):
        for sz in (1, -1):
            add_recess(mb, (hx, -8, sz * 26.3), (10, 24, 1.6))                    # finger grooves
    add_box(mb, (268, -6, 0), (10, 48, 50), bevel=3, band="STEEL")                # handguard front cap
    add_box(mb, (114, -6, 0), (10, 46, 48), bevel=3, band="STEEL")                 # handguard rear cap

    # ── stock: retractable twin-strut stock ───────────────────────────────────
    mb.use("stock")
    add_box(mb, (-160, 6, 0), (16, 44, 44), bevel=3, band="STEEL")                # stock hinge block
    for sz in (1, -1):
        add_box(mb, (-240, 6, sz * 23.0), (180, 14, 8), bevel=2.0, band="STEEL")  # stock strut
        add_recess(mb, (-240, 6, sz * 27.2), (146, 4, 1.2))
    add_box(mb, (-190, 24, 0), (30, 10, 24), bevel=2.5, band="STEEL")             # locking latch
    add_cyl(mb, (-190, 24, -16.0), (-190, 24, 16.0), 4.0, seg=12, band="DARK")
    add_box(mb, (-324, 2, 0), (10, 104, 46), bevel=3.5, band="STEEL")             # butt plate
    add_box(mb, (-329, 2, 0), (12, 110, 50), bevel=4.0, band="DARK")              # butt pad
    for i in range(5):
        add_box(mb, (-335.2, -36 + i * 19, 0), (1.8, 7, 44), bevel=0.6, band="DARK")
    sling_loop(mb, -312, -58, -27.0, h=20.0, w=14.0, band="DARK")
    add_cyl(mb, (-206, 6, 27.0), (-206, 6, 33.0), 6.4, seg=14, band="STEEL", bevel=1.2)  # QD socket

    # ── grip: polymer pistol grip ─────────────────────────────────────────────
    mb.use("grip")
    add_box(mb, (-118, -98, 0), (44, 108, 34), bevel=8, band="POLY", rot=(0, 0, -16))
    add_box(mb, (-100, -56, 0), (38, 22, 30), bevel=6, band="POLY", rot=(0, 0, -16))
    add_box(mb, (-132, -152, 0), (46, 8, 36), bevel=2.2, band="DARK", rot=(0, 0, -16))
    for gy in (-76, -100, -124):
        for sz in (1, -1):
            add_box(mb, (-118 - (gy + 98) * -0.287, gy, sz * 17.5), (22, 6, 3.0), bevel=1.4, band="DARK", rot=(0, 0, -16))
    add_cyl(mb, (-132, -158, 0), (-132, -150, 0), 5.0, seg=12, band="STEEL", bevel=1.0)

    # ── trigger: guard, trigger, selector with fire-mode marks ────────────────
    mb.use("trigger")
    add_box(mb, (-52, -68, 0), (80, 6, 22), bevel=2.5, band="POLY")
    add_box(mb, (-14, -54, 0), (6, 28, 22), bevel=2.0, band="POLY")
    add_box(mb, (-40, -54, 0), (8, 30, 7), bevel=2.2, band="STEEL", rot=(0, 0, 10))
    for sz in (1, -1):                                                            # selector lever + marks
        add_cyl(mb, (-90, -36, sz * 18.0), (-90, -36, sz * 23.6), 6.8, seg=14, band="STEEL", bevel=1.2)
        add_box(mb, (-76, -36, sz * 24.4), (32, 8, 4), bevel=1.5, band="STEEL", rot=(0, 0, 16))
        add_box(mb, (-62, -30, sz * 24.8), (9, 7, 4.2), bevel=1.0, band="ACCENT", rot=(0, 0, 16))
    for mx, my in ((-118, -30), (-124, -42), (-112, -42)):                        # pictogram marks
        add_recess(mb, (mx, my, -19.4), (5, 5, 1.0))

    # ── magazine: curved 30-round 9 mm stick magazine ─────────────────────────
    mb.use("magazine")
    curved_mag(mb, 25.0, -58.0, 250.0, 172.0, 17.0, 13.0, n=13, band="DARK", bevel=3.5,
               floor_size=(42, 10, 32), ribs=(3, 6, 9), rib_band="STEEL", spine=False)
    add_box(mb, (25, -62, 0), (38, 10, 30), bevel=2.0, band="STEEL")              # top collar
    add_box(mb, (25, -68, 0), (24, 6, 14), bevel=1.6, band="STEEL")               # mag catch lug
    for i in range(4):                                                            # witness holes
        add_recess(mb, (23.0 + i * 1.8, -84 - i * 26, 13.4), (4, 8, 1.2))

    # ── bolt: bolt carrier in the port + cocking handle on the left (-- end) ──
    mb.use("bolt")
    add_box(mb, (60, 14, 20.4), (54, 17, 2.8), bevel=0.9, band="STEEL")
    add_recess(mb, (60, 14, 22.0), (38, 4, 0.8))
    add_box(mb, (42, 18, 21.9), (10, 6, 1.2), bevel=0.5, band="DARK")
    add_cyl(mb, (226, 30, -10.0), (226, 30, -26.0), 5.4, seg=12, band="STEEL", bevel=1.2)   # cocking handle
    add_cyl(mb, (226, 30, -25.0), (226, 30, -37.0), 8.2, seg=16, band="STEEL", bevel=2.4)   # knob
    add_cyl(mb, (226, 30, -36.6), (226, 30, -39.0), 4.6, seg=10, band="DARK", bevel=0.8)

    # ── sights: rotary rear drum + hooded ring front with post, at SIGHT_Y ────
    mb.use("sights")
    add_box(mb, (-100, 35, 0), (44, 12, 30), bevel=3, band="STEEL")               # drum base
    add_cyl(mb, (-100, 39, -17.0), (-100, 39, 17.0), 12.6, seg=20, band="STEEL", bevel=2.0)  # rotary drum
    for sz in (1, -1):
        add_cyl(mb, (-100, 39, sz * 16.5), (-100, 39, sz * 20.0), 7.0, seg=14, band="DARK", bevel=1.2)
        add_box(mb, (-100, SIGHT_Y + 3.0, sz * 6.0), (18, 12, 5), bevel=1.2, band="STEEL")   # notch ears
    add_recess(mb, (-109.4, SIGHT_Y + 3.0, 0), (0.8, 6, 5.6))
    add_cyl(mb, (-100, 39, 0), (-100, 39, 0.1), 0.1, seg=4, band="STEEL")
    add_cyl(mb, (-100, 28, 0), (-100, 24, 0), 5.0, seg=12, band="STEEL", bevel=0.8)   # drum detent
    add_box(mb, (306, SIGHT_Y, 0), (4, 16, 3.2), bevel=0.8, band="DARK")          # front post
    add_cyl(mb, (304, SIGHT_Y, 0), (308, SIGHT_Y, 0), 3.6, seg=10, band="ACCENT", bevel=0.8)  # post tip mark

    # markings
    decal(mb, -132, -60, -12, 9, 20.12, DECAL_MAIN, facing=1)
    decal(mb, -132, -76, 10, 20, -20.12, DECAL_CAL, facing=-1)
    decal(mb, -52, 24, 8, 22, -20.12, DECAL_TAG, facing=-1)
    return mb, (345.0, 0.0, 0.0), (60.0, 14.0, 22.2), SIGHT_Y
