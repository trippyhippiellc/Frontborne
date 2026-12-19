"""Gun builder for the Frontborne starter gun pack: pocket. Used by gen_pack.py.

Returns (MeshBuilder, muzzle_mm, eject_mm); units in millimetres, bore axis y = 0, z = 0.
Original design; sample only."""
from __future__ import annotations

from gunlib import MeshBuilder, add_box, add_cyl
import gunpack_lib as gp
from pack_markings import decal, cal_decal


def build_pocket():
    mb = MeshBuilder()
    # slide x -80..96
    add_box(mb, (8, 5, 0), (176, 32, 28), bevel=4, band="STEEL")
    add_box(mb, (-73, 5, 0), (14, 26, 29.0), bevel=4, band="STEEL")         # rear slide cap
    add_cyl(mb, (-82, 5, 0), (-80, 5, 0), 8.5, seg=14, band="DARK", bevel=1.0)  # striker cap
    for i in range(6):                                                      # rear serrations
        sx = -66 + i * 5.5
        add_box(mb, (sx, 5, 14.4), (3.0, 24, 1.4), band="DARK")
        add_box(mb, (sx, 5, -14.4), (3.0, 24, 1.4), band="DARK")
    for i in range(3):                                                      # front serrations
        sx = 80 + i * 4.5
        add_box(mb, (sx, 5, 14.4), (2.6, 22, 1.4), band="DARK")
        add_box(mb, (sx, 5, -14.4), (2.6, 22, 1.4), band="DARK")
    add_box(mb, (10, 21.8, 0), (132, 3.0, 8), bevel=1.0, band="DARK")       # slide top rib
    add_box(mb, (-82, 17, 0), (8, 12, 16), bevel=2, band="DARK")            # striker housing
    for i in range(4):                                                      # extra serration grooves
        sx = -34 + i * 5.5
        add_box(mb, (sx, 5, 14.4), (2.4, 22, 1.2), band="DARK")
        add_box(mb, (sx, 5, -14.4), (2.4, 22, 1.2), band="DARK")
    add_box(mb, (34, 20.4, 8.5), (32, 1.6, 9), band="DARK")                 # ejection port (top right)
    add_box(mb, (34, 20.2, 8.5), (26, 2.0, 7), bevel=0.8, band="STEEL")     # barrel hood
    add_box(mb, (8, 6, 14.6), (44, 4, 1.6), bevel=0.6, band="DARK")         # extractor line
    # barrel through the slide, crown at the muzzle
    add_cyl(mb, (20, 0, 0), (98, 0, 0), 7.8, seg=16, band="STEEL")
    add_cyl(mb, (96, 0, 0), (102, 0, 0), 6.2, seg=16, band="DARK", bevel=1.2)
    add_box(mb, (97, 5, 0), (4, 22, 20), bevel=2, band="STEEL")             # slide nose bushing
    # sights: front post + rear notch, three accent dots
    add_box(mb, (78, 24, 0), (9, 8, 7), bevel=1.5, band="DARK")
    add_box(mb, (82.8, 24.6, 0), (1.4, 4, 4), band="ACCENT")
    add_box(mb, (-66, 25, 0), (12, 9, 24), bevel=1.5, band="DARK")
    add_box(mb, (-66, 29, 8), (4, 5, 5), bevel=0.8, band="ACCENT")
    add_box(mb, (-66, 29, -8), (4, 5, 5), bevel=0.8, band="ACCENT")
    add_box(mb, (-60, 30.5, 0), (8, 3, 4), band="DARK")                     # rear notch shadow
    # polymer frame and dust cover
    add_box(mb, (4, -18, 0), (160, 24, 26), bevel=4, band="POLY")
    add_box(mb, (60, -19, 0), (48, 22, 28), bevel=4, band="POLY")
    add_box(mb, (-8, -31, 0), (124, 8, 24), bevel=3, band="POLY")
    for i in range(3):
        add_box(mb, (44 + i * 12, -30.5, 0), (7, 4.5, 22), band="DARK")     # accessory rail teeth
    # controls
    add_box(mb, (6, -14, 14.0), (34, 6, 3.5), bevel=1.2, band="STEEL")      # slide stop (right)
    add_box(mb, (6, -14, -14.0), (34, 6, 3.5), bevel=1.2, band="STEEL")     # slide stop (left)
    add_cyl(mb, (40, -16, 13), (40, -16, 17.5), 4.5, seg=12, band="STEEL", bevel=1.0)  # takedown pin
    add_cyl(mb, (-22, -16, 14), (-22, -16, 17), 4.5, seg=12, band="DARK", bevel=1.0)   # trigger pin
    add_box(mb, (-12, -34, 15.6), (10, 12, 4), bevel=2, band="STEEL")       # magazine release
    add_box(mb, (-12, -34, -15.6), (10, 12, 4), bevel=2, band="STEEL")
    # trigger guard and trigger
    add_box(mb, (20, -46, 0), (66, 6, 20), bevel=2.5, band="POLY")
    add_box(mb, (52, -34, 0), (8, 26, 20), bevel=2.5, band="POLY")
    add_box(mb, (22, -34, 0), (7, 26, 7), bevel=2.0, band="ACCENT", rot=(0, 0, 12))
    # grip, stipple panels, backstrap, front strap ribs, floor plate
    add_box(mb, (-40, -70, 0), (52, 100, 30), bevel=7, band="POLY", rot=(0, 0, -13))
    add_box(mb, (-45, -76, 15.4), (32, 70, 2.6), bevel=2.5, band="RUBBER", rot=(0, 0, -13))
    add_box(mb, (-45, -76, -15.4), (32, 70, 2.6), bevel=2.5, band="RUBBER", rot=(0, 0, -13))
    for i in range(4):
        add_box(mb, (-38 - i * 3.2, -54 - i * 16, 16.9), (26, 5, 1.4), bevel=1.0, band="RUBBER", rot=(0, 0, -13))
        add_box(mb, (-38 - i * 3.2, -54 - i * 16, -16.9), (26, 5, 1.4), bevel=1.0, band="RUBBER", rot=(0, 0, -13))
    add_box(mb, (-58, -52, 0), (12, 66, 22), bevel=4, band="RUBBER", rot=(0, 0, -13))  # backstrap pad
    add_box(mb, (-60, -128, 0), (56, 12, 30), bevel=3, band="DARK", rot=(0, 0, -13))   # floor plate
    add_box(mb, (-65, -137, 0), (60, 8, 34), bevel=3, band="DARK", rot=(0, 0, -13))    # extended base pad
    add_box(mb, (-52, -110, 0), (50, 10, 33), bevel=3, band="POLY", rot=(0, 0, -13))   # magwell flare
    add_box(mb, (-34, -36, 14.2), (36, 14, 3), bevel=2, band="POLY", rot=(0, 0, -13))  # beavertail
    add_box(mb, (-80, -52, 0), (4, 10, 14), band="DARK")                    # lanyard loop
    for i in range(3):                                                      # front strap ribs
        add_box(mb, (-21.5 + i * 6.6, -101 + i * 25.2, 0), (4, 9, 20), bevel=1.2, band="RUBBER", rot=(0, 0, -13))
    for sz in (1, -1):                                                      # grip screws
        add_cyl(mb, (-42, -52, sz * 16.5), (-42, -52, sz * 18.2), 4.2, seg=10, band="STEEL", bevel=0.8)
        add_cyl(mb, (-48, -98, sz * 16.5), (-48, -98, sz * 18.2), 4.2, seg=10, band="STEEL", bevel=0.8)
    # markings on the slide right side and the dust cover
    decal(mb, 8, 68, -3, 13, 14.05, 4, 192)
    cal_decal(mb, 48, 72, -25, -19.2, 14.05)
    return mb, (102.0, 0.0, 0.0), (34.0, 12.0, 14.5)
