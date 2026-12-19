"""Builder for the m870 remake: one function returning (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm)."""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_TAG, MeshBuilder, add_box, add_cyl, add_disc, add_loft, add_rail,
                        add_recess, add_screw, add_side_rail, decal)
from remake_parts import curved_mag, side_pins, sling_loop



# ════════════════════════════════════════════════════════════════════════════════
# 5. Remington M870  (A022, "m870"): 978 mm, pump shotgun, walnut furniture
# ════════════════════════════════════════════════════════════════════════════════
M870_SIGHT_Y = 48.0


def build_m870():
    mb = MeshBuilder()
    SIGHT_Y = M870_SIGHT_Y
    # ── body: receiver, loading/ejection ports, trigger plate, cross-bolt safety ─
    mb.use("body")
    add_box(mb, (-35, 2, 0), (270, 56, 42), bevel=5, band="STEEL")                # receiver
    add_box(mb, (-35, 27, 0), (262, 14, 36), bevel=6, band="STEEL")               # rounded top
    add_recess(mb, (-10, -27.4, 0), (70, 2.4, 22))                                # loading port
    add_box(mb, (0, 6, 21.4), (78, 28, 2.4), bevel=1.0, band="STEEL")             # ejection port boss
    for cx, cy, sx, sy in ((0, 20.0, 68, 3), (0, -8.0, 68, 3), (35, 6, 3, 25), (-35, 6, 3, 25)):
        add_recess(mb, (cx, cy, 22.75), (sx, sy, 1.4))
    add_box(mb, (-70, -34, 0), (110, 12, 34), bevel=3, band="STEEL")              # trigger plate
    add_box(mb, (-8, -30, 0), (64, 8, 18), bevel=2, band="DARK")                  # shell lifter
    add_box(mb, (-20, -30, -21.0), (32, 10, 4), bevel=1.5, band="STEEL")          # bolt release (left)
    add_cyl(mb, (-108, -36, -20.0), (-108, -36, 20.0), 5.0, seg=14, band="STEEL", bevel=1.2)  # cross-bolt safety
    add_cyl(mb, (-108, -36, -23.4), (-108, -36, -19.0), 6.6, seg=14, band="ACCENT", bevel=1.0)
    for sx in (-155, -120, -84, 70):
        side_pins(mb, (sx,), 12, 21.0, r=3.4)
    side_pins(mb, (-40, 20), -30, 17.0, r=3.0)
    add_box(mb, (-166, 0, 0), (12, 52, 40), bevel=3, band="STEEL")                # stock socket
    add_recess(mb, (-35, 30.2, 0), (200, 1.6, 16))                                # top groove
    for sx in (-146, -110, 58):
        for sz in (1, -1):
            add_recess(mb, (sx, -2, sz * 21.2), (12, 6, 1.4))                     # receiver side slots
    add_box(mb, (-96, -8, -25.0), (110, 46, 6), bevel=2.5, band="DARK")           # side-saddle shell plate (left)
    for i in range(5):                                                            # spare 12-gauge shells
        sx = -138 + i * 23
        add_cyl(mb, (sx, 10, -30.0), (sx, -24, -30.0), 6.0, seg=12, band="ACCENT", bevel=1.0)
        add_cyl(mb, (sx, -24, -30.0), (sx, -33, -30.0), 6.7, seg=12, band="STEEL", bevel=1.0)
        add_cyl(mb, (sx, 10, -30.0), (sx, 15, -30.0), 5.2, seg=12, band="DARK", bevel=1.0)

    # ── rail: low top rail on the receiver for an optic or ghost-ring sight ───
    mb.use("rail")
    add_rail(mb, -152, 56, 36.0, width=21.2, base_h=6.0, tooth_h=4.6, pitch=9.5, tooth_len=5.4, band="STEEL")
    for cx in (-140, -80, -10, 40):
        add_screw(mb, (cx, 34.0, 10.0), (0, -1, 0), r=2.8, h=2.2)

    # ── barrel: barrel, chamber ring, barrel band, bead ramp base ─────────────
    mb.use("barrel")
    add_cyl(mb, (100, 0, 0), (488, 0, 0), 11.6, seg=24, band="STEEL")
    add_cyl(mb, (100, 0, 0), (130, 0, 0), 14.2, seg=24, band="STEEL", bevel=2.0)  # chamber ring
    add_box(mb, (418, -14, 0), (12, 68, 30), bevel=3, band="STEEL")               # barrel / tube clamp
    add_cyl(mb, (418, -30, -17.0), (418, -30, 17.0), 4.0, seg=12, band="DARK", bevel=0.8)
    add_box(mb, (462, 22, 0), (34, 22, 22), bevel=4, band="STEEL", rot=(0, 0, -10))  # front sight ramp
    add_box(mb, (468, 34, 0), (16, 24, 18), bevel=3, band="STEEL")                # front sight tower
    add_box(mb, (294, 17.0, 0), (320, 6, 12), bevel=1.2, band="STEEL")            # ventilated top rib
    for i in range(11):
        add_box(mb, (150.0 + i * 28.6, 13.0, 0), (12, 14, 8), bevel=1.0, band="STEEL")  # rib posts

    # ── magazine: tubular magazine under the barrel with knurled cap ──────────
    mb.use("magazine")
    add_cyl(mb, (100, -30, 0), (440, -30, 0), 12.0, seg=20, band="STEEL")         # magazine tube
    add_cyl(mb, (438, -30, 0), (456, -30, 0), 13.6, seg=20, band="STEEL", bevel=2.6)  # magazine cap
    for i in range(4):
        add_cyl(mb, (442 + i * 3.2, -30, 0), (444 + i * 3.2, -30, 0), 14.6, seg=20, band="DARK")
    add_cyl(mb, (452, -30, 0), (456, -30, 0), 9.0, seg=16, band="DARK", bevel=1.0)
    add_box(mb, (152, -30, 0), (10, 30, 29), bevel=1.6, band="DARK")              # tube coupling ring

    # ── handguard: corncob pump fore-end and action bars ──────────────────────
    mb.use("handguard")
    add_box(mb, (265, -26, 0), (170, 52, 54), bevel=15, band="WOOD")
    add_box(mb, (265, -8, 0), (160, 30, 46), bevel=10, band="WOOD")
    for rx in (187, 205, 230, 255, 280, 305, 330, 343):
        add_box(mb, (rx, -26, 0), (9, 52, 57), bevel=6.0, band="WOOD")            # corncob ribs
    for gx in (196.0, 217.5, 242.5, 267.5, 292.5, 317.5, 336.5):
        add_box(mb, (gx, -26, 0), (4.6, 48, 58.2), bevel=0.0, band="DARK")        # grooves
    for sz in (1, -1):
        add_box(mb, (134, -12, sz * 21.0), (84, 8, 5), bevel=1.5, band="STEEL")   # action bars
        add_box(mb, (92, -12, sz * 21.0), (12, 12, 7), bevel=2.0, band="STEEL")

    # ── stock: walnut stock, wrist, comb, butt plate and recoil pad ───────────
    mb.use("stock")
    add_box(mb, (-385, -34, 0), (190, 112, 42), bevel=11, band="WOOD", rot=(0, 0, -2))   # stock body
    add_box(mb, (-226, -14, 0), (120, 56, 36), bevel=9, band="WOOD", rot=(0, 0, 10))     # wrist
    add_box(mb, (-360, 24, 0), (140, 22, 36), bevel=7, band="WOOD", rot=(0, 0, -3))      # comb
    add_box(mb, (-392, -84, 0), (156, 42, 40), bevel=9, band="WOOD", rot=(0, 0, -4))     # toe
    add_box(mb, (-479, -36, 0), (4, 122, 43), bevel=1.0, band="STEEL")                   # butt plate
    add_box(mb, (-484, -36, 0), (12, 126, 45), bevel=4.0, band="DARK")                   # recoil pad
    for i in range(6):
        add_box(mb, (-490.2, -80 + i * 18, 0), (1.8, 7, 40), bevel=0.6, band="DARK")
    for i in range(3):
        for sz in (1, -1):
            add_recess(mb, (-386 + i * 34, -44, sz * 21.2), (22, 5, 1.2), rot=(0, 0, -2))
    sling_loop(mb, -430, -92, -23.0, h=22.0, w=16.0, band="DARK")
    sling_loop(mb, -262, -52, 19.0, h=16.0, w=12.0, band="DARK")

    # ── trigger: guard, trigger, slide release ────────────────────────────────
    mb.use("trigger")
    add_box(mb, (-66, -64, 0), (72, 5, 20), bevel=2, band="STEEL")
    add_box(mb, (-30, -47, 0), (5, 34, 20), bevel=2, band="STEEL")
    add_box(mb, (-58, -48, 0), (7, 28, 7), bevel=2, band="STEEL", rot=(0, 0, 10))
    add_box(mb, (-64, -30, -22.6), (24, 8, 4), bevel=1.4, band="STEEL")           # slide release (left)

    # ── bolt: breech bolt in the port and extractor ───────────────────────────
    mb.use("bolt")
    add_box(mb, (2, 6, 22.0), (58, 16, 3.0), bevel=0.9, band="STEEL")
    add_recess(mb, (2, 6, 23.65), (40, 4, 0.8))
    add_box(mb, (22, 13, 23.5), (24, 5, 1.4), bevel=0.6, band="DARK")             # extractor
    add_cyl(mb, (40, -2, 22.0), (40, -2, 24.6), 3.6, seg=12, band="STEEL")

    # ── sights: ghost-ring rear on the rail + ramped bead front, at SIGHT_Y ───
    mb.use("sights")
    add_box(mb, (-120, 45.0, 0), (30, 8, 26), bevel=2, band="STEEL")              # rear clamp
    add_cyl(mb, (-126, SIGHT_Y, 0), (-120, SIGHT_Y, 0), 10.4, seg=20, band="STEEL", bevel=1.4)  # ghost ring
    add_cyl(mb, (-127.6, SIGHT_Y, 0), (-118.4, SIGHT_Y, 0), 4.8, seg=14, band="DARK")           # ring opening
    for sz in (1, -1):
        add_box(mb, (-122, SIGHT_Y, sz * 11.0), (10, 22, 4), bevel=1.2, band="STEEL")           # ears
        add_cyl(mb, (-120, 44, sz * 12.0), (-120, 44, sz * 17.0), 4.6, seg=12, band="STEEL", bevel=1.0)
    for sz in (1, -1):
        add_box(mb, (468, SIGHT_Y - 1.0, sz * 8.5), (10, 26, 4), bevel=1.2, band="STEEL")       # front ears
    add_box(mb, (468, SIGHT_Y + 14.0, 0), (10, 4, 20), bevel=1.2, band="STEEL")   # front ear bridge
    add_cyl(mb, (465, SIGHT_Y, 0), (471, SIGHT_Y, 0), 3.4, seg=12, band="ACCENT", bevel=1.0)    # brass bead

    # markings: main + calibre plates on the receiver right side
    decal(mb, -160, -62, 2, 31, 21.12, DECAL_MAIN, facing=1)
    decal(mb, -160, -80, -22, -10, 21.12, DECAL_CAL, facing=1)
    decal(mb, -158, -40, 0, 26, -21.12, DECAL_TAG, facing=-1)
    return mb, (488.0, 0.0, 0.0), (2.0, 6.0, 23.7), SIGHT_Y
