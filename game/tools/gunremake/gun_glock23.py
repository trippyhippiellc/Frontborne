"""Builder for the glock23 remake: one function returning (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm)."""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_TAG, MeshBuilder, add_box, add_cyl, add_disc, add_loft, add_rail,
                        add_recess, add_screw, add_side_rail, decal)
from remake_parts import curved_mag, side_pins, sling_loop



# ════════════════════════════════════════════════════════════════════════════════
# 6. Glock 23  (A002, "glock23"): 186 mm, polymer frame, slide with top rail
# ════════════════════════════════════════════════════════════════════════════════
GLOCK23_SIGHT_Y = 24.0


def build_glock23():
    mb = MeshBuilder()
    SIGHT_Y = GLOCK23_SIGHT_Y
    # ── body: polymer frame, dust cover, controls ─────────────────────────────
    mb.use("body")
    add_box(mb, (-8, -24, 0), (168, 24, 26), bevel=4, band="POLY")                # frame
    add_box(mb, (52, -25, 0), (70, 22, 26), bevel=4, band="POLY")                 # dust cover
    add_box(mb, (-22, -34, 0), (64, 12, 24), bevel=3, band="POLY")                # fairing
    add_box(mb, (-24, -12, 0), (136, 7, 22), bevel=2, band="STEEL")               # frame rails
    for sz in (1, -1):
        add_box(mb, (-16, -10, sz * 14.2), (34, 7, 3.5), bevel=1.2, band="STEEL")  # slide stop lever
        add_box(mb, (-32, -8, sz * 14.2), (8, 10, 3.5), bevel=1.2, band="STEEL")
        add_cyl(mb, (24, -14, sz * 13.0), (24, -14, sz * 17.0), 4.4, seg=12, band="STEEL", bevel=1.0)  # takedown lever
        add_cyl(mb, (-16, -18, sz * 12.6), (-16, -18, sz * 15.0), 3.0, seg=10, band="STEEL", bevel=0.8)  # trigger pin
        add_cyl(mb, (14, -13, sz * 12.6), (14, -13, sz * 15.0), 3.0, seg=10, band="STEEL", bevel=0.8)    # locking pin
        add_box(mb, (-38, -40, sz * 13.8), (10, 12, 4), bevel=2, band="STEEL")     # magazine release
    add_box(mb, (48, -36.0, 0), (58, 4, 20), bevel=1.2, band="DARK")              # accessory rail base
    add_box(mb, (-66, -38, 0), (30, 10, 28), bevel=3, band="POLY", rot=(0, 0, -16))  # beavertail
    add_box(mb, (70, -14, 0), (20, 18, 24), bevel=3, band="POLY")                 # dust cover nose
    add_box(mb, (-80, -18, 0), (20, 20, 26), bevel=3, band="POLY")                # rear frame tang

    # ── slide (the pistol's bolt): slide body, serrations, port frame, extractor ─
    mb.use("bolt")
    add_box(mb, (-1, 0, 0), (180, 24, 27), bevel=4, band="STEEL")                 # slide
    add_box(mb, (88.5, 0, 0), (9, 22, 25), bevel=3, band="STEEL")                 # nose taper
    add_box(mb, (-10, 12.6, 0), (116, 3.2, 12), bevel=1.2, band="STEEL")          # top rib
    for i in range(12):                                                           # rear serrations
        sx = -86 + i * 2.9
        for sz in (1, -1):
            add_box(mb, (sx, 0, sz * 13.9), (1.9, 20, 1.6), bevel=0.5, band="DARK", rot=(0, 0, 8))
    for i in range(4):                                                            # front serrations
        sx = 66 + i * 3.2
        for sz in (1, -1):
            add_box(mb, (sx, 0, sz * 13.9), (1.9, 18, 1.6), bevel=0.5, band="DARK", rot=(0, 0, -8))
    for sz in (1, -1):
        add_box(mb, (-46, 0, sz * 13.9), (52, 3.4, 1.2), bevel=0.5, band="DARK")  # slide side step lines
        add_box(mb, (2, -3.5, sz * 13.9), (28, 2.6, 1.2), bevel=0.5, band="DARK")  # slide side cuts
        add_box(mb, (2, 3.5, sz * 13.9), (28, 2.6, 1.2), bevel=0.5, band="DARK")
    for rx in (-50, -34, -18, -2):
        add_recess(mb, (rx, 14.0, 0), (7, 1.4, 8))                               # rib slots
    add_box(mb, (18, 9, 13.4), (36, 11, 2.0), bevel=0.8, band="DARK")             # ejection port
    add_recess(mb, (18, 9, 14.35), (30, 7, 0.6))
    add_box(mb, (-6, 5, 13.9), (22, 5, 1.8), bevel=0.6, band="STEEL")             # extractor
    add_cyl(mb, (-91, 5, 0), (-93, 5, 0), 7.0, seg=16, band="DARK", bevel=1.2)    # striker cap
    add_cyl(mb, (-90, -6, 0), (-92.5, -6, 0), 4.6, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (66, 5, 13.2), (30, 4, 1.6), bevel=0.6, band="DARK")              # front slide step
    add_box(mb, (18, -12.5, 0), (40, 1.4, 12), bevel=0.0, band="DARK")            # port shadow

    # ── barrel: barrel, chamber hood, crown, guide rod ────────────────────────
    mb.use("barrel")
    add_box(mb, (24, 5, 0), (42, 13, 18), bevel=2.2, band="STEEL")                # chamber / barrel hood
    add_box(mb, (24, 11.2, 0), (34, 1.4, 14), bevel=0.6, band="DARK")             # hood top groove
    add_cyl(mb, (60, 0, 0), (93, 0, 0), 8.2, seg=20, band="STEEL")                # barrel
    add_cyl(mb, (90, 0, 0), (93.2, 0, 0), 5.6, seg=16, band="DARK", bevel=1.0)    # crown / bore
    add_cyl(mb, (40, -9, 0), (88, -9, 0), 3.6, seg=12, band="DARK")               # guide rod
    add_cyl(mb, (86, -9, 0), (89.5, -9, 0), 4.6, seg=12, band="STEEL", bevel=0.8)  # guide rod tip

    # ── rail: compact top rail between the sights, accessory rail on the dust cover
    mb.use("rail")
    add_rail(mb, -58, 48, 13.4, width=17.0, base_h=4.6, tooth_h=4.4, pitch=8.6, tooth_len=5.0, band="STEEL")
    for i in range(6):                                                            # accessory rail teeth (underside)
        add_box(mb, (19 + i * 11.0, -37.6, 0), (7, 4.6, 20), bevel=1.0, band="DARK")

    # ── grip: polymer grip, finger grooves, stippled side panels, magwell lip ──
    mb.use("grip")
    add_box(mb, (-56, -62, 0), (44, 66, 28), bevel=7, band="POLY", rot=(0, 0, -14))
    add_box(mb, (-46, -32, 0), (50, 22, 27), bevel=5, band="POLY", rot=(0, 0, -14))
    for gy in (-44, -56, -68, -80):                                               # finger grooves (front strap)
        add_box(mb, (-31.5 - (gy + 62) * 0.285, gy, 0), (11, 4.6, 25), bevel=2.0, band="DARK", rot=(0, 0, -14))
    for sz in (1, -1):                                                            # stippled side panels
        add_box(mb, (-56, -62, sz * 14.2), (28, 48, 2.2), bevel=1.2, band="DARK", rot=(0, 0, -14))
        for i in range(5):
            for j in range(4):
                add_box(mb, (-63 - j * 5.6 - i * 1.0, -44 - i * 9.3, sz * 15.5), (3.2, 3.2, 1.3), bevel=0.5,
                        band="DARK", rot=(0, 0, -14))                              # stipple studs
    for i in range(4):                                                            # backstrap ribs
        add_box(mb, (-70 - i * 1.8, -44 - i * 9.3, 0), (10, 4.0, 22), bevel=1.6, band="DARK", rot=(0, 0, -14))
    add_box(mb, (-64, -90, 0), (46, 9, 28), bevel=3, band="POLY", rot=(0, 0, -14))  # magwell lip
    for sz in (1, -1):
        for i in range(3):
            add_screw(mb, (-47 - i * 5.5, -82 - i * 2.0, sz * 15.0), (0, 0, sz), r=2.6, h=1.2, band="DARK")

    # ── trigger: guard, trigger with blade safety ─────────────────────────────
    mb.use("trigger")
    add_box(mb, (0, -52, 0), (62, 5, 20), bevel=2, band="POLY")
    add_box(mb, (30, -42, 0), (6, 22, 20), bevel=2, band="POLY")
    add_box(mb, (2, -38, 0), (7, 26, 7), bevel=2, band="STEEL", rot=(0, 0, 10))
    add_box(mb, (5.4, -38, 0), (2.6, 20, 5.4), bevel=0.8, band="ACCENT", rot=(0, 0, 10))

    # ── magazine: body inside the grip + base plate and floor ribs ────────────
    mb.use("magazine")
    add_box(mb, (-56, -66, 0), (30, 50, 22), bevel=3, band="DARK", rot=(0, 0, -14))
    add_box(mb, (-68, -95, 0), (48, 9, 30), bevel=2.5, band="DARK", rot=(0, 0, -14))  # base plate
    add_box(mb, (-69, -99, 0), (42, 4, 24), bevel=1.6, band="STEEL", rot=(0, 0, -14))
    for i in range(5):
        add_recess(mb, (-50 - i * 3.4, -74 - i * 4.2, 11.6), (6, 2.2, 1.0), rot=(0, 0, -14))  # witness holes
    for i in range(3):
        add_box(mb, (-62 - i * 5.0, -94.0, 0), (2.4, 9, 31), bevel=0.8, band="DARK", rot=(0, 0, -14))  # base ribs

    # ── sights: fixed 3-dot: rear notch with two dots, front post with one dot ─
    mb.use("sights")
    add_box(mb, (-76, 16.5, 0), (16, 9, 24), bevel=1.6, band="STEEL")             # rear sight base
    for sz in (1, -1):
        add_box(mb, (-76, SIGHT_Y + 3.5, sz * 8.0), (12, 9, 6), bevel=1.2, band="STEEL")   # rear ears
        add_box(mb, (-82.4, SIGHT_Y + 3.5, sz * 6.0), (1.0, 3.2, 3.2), bevel=0.4, band="ACCENT")  # rear dots
    add_recess(mb, (-76, SIGHT_Y + 2.0, 0), (11, 6.0, 5.0))                       # notch shadow
    add_box(mb, (83, 14.5, 0), (10, 6, 8), bevel=1.2, band="STEEL")               # front sight base
    add_box(mb, (83, SIGHT_Y - 1.0, 0), (4, 14, 3.2), bevel=0.8, band="DARK")     # front post
    add_box(mb, (81.0, SIGHT_Y - 1.0, 0), (0.8, 3.4, 3.4), bevel=0.4, band="ACCENT")   # front dot
    for sz in (1, -1):
        add_box(mb, (83, SIGHT_Y - 1.0, sz * 5.2), (10, 12, 2.6), bevel=1.0, band="STEEL")  # post wings

    # markings: main plate right side of slide, calibre + tag left side of slide
    decal(mb, 30, 84, -9, 6, 13.58, DECAL_MAIN, facing=1)
    decal(mb, -50, 10, -9, -1, -13.58, DECAL_CAL, facing=-1)
    decal(mb, -24, 46, -34, -24, 13.12, DECAL_TAG, facing=1)                      # frame side, under the slide
    return mb, (93.0, 0.0, 0.0), (18.0, 9.0, 14.8), SIGHT_Y
