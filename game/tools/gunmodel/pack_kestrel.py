"""Gun builder for the Frontborne starter gun pack: kestrel. Used by gen_pack.py.

Returns (MeshBuilder, muzzle_mm, eject_mm); units in millimetres, bore axis y = 0, z = 0.
Original design; sample only."""
from __future__ import annotations

import math

from gunlib import MeshBuilder, add_box, add_cyl, add_loft
import gunpack_lib as gp
from pack_markings import decal, cal_decal


def build_kestrel():
    mb = MeshBuilder()
    # main body x -290..190
    add_box(mb, (-50, 4, 0), (480, 72, 52), bevel=10, band="POLY")
    add_box(mb, (-270, 2, 0), (16, 98, 48), bevel=5, band="RUBBER")         # butt pad
    add_box(mb, (-214, 46, 0), (124, 18, 44), bevel=6, band="POLY")         # cheek rest
    add_box(mb, (-214, 54, 0), (92, 5, 36), bevel=2, band="RUBBER")         # cheek pad
    add_box(mb, (-200, -38, 0), (150, 16, 40), bevel=4, band="POLY")        # lower rear
    gp.add_rail(mb, -248, 178, 42, width=22, band="STEEL")
    # ejection port right rear (bullpup) and charging handle left
    add_box(mb, (-112, 12, 26.3), (66, 20, 1.6), band="DARK")
    add_box(mb, (-112, 12, 27.9), (58, 16, 2.2), bevel=0.9, band="STEEL")   # bolt
    add_box(mb, (-70, 8, 28), (14, 16, 7), bevel=2.5, band="POLY", rot=(0, 22, 0))  # deflector
    add_box(mb, (-150, 20, -28.5), (40, 9, 4), band="STEEL")
    add_cyl(mb, (-134, 20, -28), (-134, 20, -40), 5, seg=12, band="DARK", bevel=1.5)
    add_box(mb, (40, -18, -26.8), (28, 10, 5), bevel=1.5, band="STEEL")     # bolt release (left)
    # magazine well behind the grip + curved magazine (9-station loft) + base plate + ribs
    add_box(mb, (14, -42, 0), (62, 36, 46), bevel=4, band="DARK")
    add_box(mb, (14, -62, 0), (68, 8, 50), bevel=2.5, band="DARK")
    R, pivot_x, pivot_y, arc, n_st = 330.0, 14.0 + 330.0, -62.0, 172.0, 9
    stations = []
    for i in range(n_st):
        s = arc * i / (n_st - 1)
        phi = s / R
        cx = pivot_x - R * math.cos(phi)
        cy = pivot_y - R * math.sin(phi)
        stations.append((cx, cy, phi - math.pi * 0.5, 30.0, 15.0))
    add_loft(mb, stations, band="DARK", bevel=4.0)
    end = stations[-1]
    tang = (math.cos(end[2]), math.sin(end[2]))
    add_box(mb, (end[0] + tang[0] * 3.0, end[1] + tang[1] * 3.0, 0), (11, 66, 35), bevel=3,
            band="STEEL", rot=(0, 0, math.degrees(end[2])))
    mid = stations[4]
    for dz in (15.5, -15.5):
        add_box(mb, (mid[0], mid[1], dz), (5, 24, 1.6), band="STEEL", rot=(0, 0, math.degrees(mid[2])))
    rib = stations[2]
    add_box(mb, (rib[0] - math.cos(rib[2]) * 30.0, rib[1] - math.sin(rib[2]) * 30.0, 0), (4, 70, 12),
            bevel=1.5, band="STEEL", rot=(0, 0, math.degrees(rib[2])))
    # pistol grip + large trigger guard loop ahead of the magazine
    add_box(mb, (112, -70, 0), (42, 100, 34), bevel=8, band="POLY", rot=(0, 0, -12))
    add_box(mb, (107, -76, 0), (28, 72, 37.6), bevel=3, band="RUBBER", rot=(0, 0, -12))
    add_box(mb, (99, -124, 0), (46, 10, 36), bevel=3, band="DARK", rot=(0, 0, -12))
    add_box(mb, (136, -128, 0), (100, 6, 22), bevel=2.5, band="POLY")       # guard bottom
    add_box(mb, (184, -80, 0), (7, 98, 22), bevel=2.5, band="POLY")         # guard front
    add_box(mb, (88, -80, 0), (9, 98, 22), bevel=2.5, band="POLY")          # guard rear
    add_box(mb, (140, -56, 0), (7, 50, 8), bevel=2, band="STEEL", rot=(0, 0, 14))   # trigger
    add_box(mb, (150, -44, 26.2), (10, 8, 4), bevel=1.5, band="ACCENT")     # selector
    add_box(mb, (150, -44, -26.2), (10, 8, 4), bevel=1.5, band="ACCENT")
    # handguard x 190..322 (camo polymer) with vents and short side rail
    add_box(mb, (256, 2, 0), (132, 56, 50), bevel=10, band="POLY")
    gp.add_rail(mb, 190, 320, 32, width=22, band="STEEL")
    for sx in (222, 256, 290):
        add_box(mb, (sx, -2, 25.2), (24, 12, 1.6), band="DARK")
        add_box(mb, (sx, -2, -25.2), (24, 12, 1.6), band="DARK")
        add_box(mb, (sx, -27.2, 0), (24, 1.6, 14), band="DARK")
    add_box(mb, (264, 2, -27.0), (56, 10, 6), bevel=1.0, band="STEEL")
    for sx in (244, 256, 268, 280, 292):
        add_box(mb, (sx, 9, -27.0), (7, 5, 8), band="STEEL")
    # barrel, gas collar, slotted flash hider
    add_cyl(mb, (190, 0, 0), (366, 0, 0), 9.5, seg=16, band="STEEL")
    add_cyl(mb, (326, 0, 0), (336, 0, 0), 12.5, seg=16, band="DARK", bevel=1.5)
    add_cyl(mb, (366, 0, 0), (432, 0, 0), 14, seg=18, band="STEEL", bevel=3.0)
    for fx in (380, 396, 412):
        add_box(mb, (fx, 12.5, 0), (8, 4, 14), band="DARK")
        add_box(mb, (fx, 0, 12.5), (8, 8, 4), band="DARK")
        add_box(mb, (fx, 0, -12.5), (8, 8, 4), band="DARK")
    add_cyl(mb, (430, 0, 0), (438, 0, 0), 12, seg=18, band="DARK", bevel=1.5)
    # compact reflex sight on the body rail + folded back-up sights
    add_box(mb, (32, 51, 0), (64, 10, 30), bevel=2.5, band="DARK")
    add_box(mb, (32, 57, 0), (58, 5, 28), bevel=1.5, band="DARK")
    add_box(mb, (32, 88, 0), (58, 6, 38), bevel=2, band="DARK")
    add_box(mb, (32, 70, 16), (58, 30, 5), bevel=2, band="DARK")
    add_box(mb, (32, 70, -16), (58, 30, 5), bevel=2, band="DARK")
    add_box(mb, (38, 73, 0), (2, 7, 7), bevel=0.6, band="ACCENT")           # reticle dot
    add_box(mb, (-20, 53, 0), (18, 9, 24), bevel=2, band="DARK")            # rear back-up sight
    add_box(mb, (296, 45, 0), (20, 10, 22), bevel=2, band="DARK")           # front back-up sight
    # sling loop
    add_box(mb, (-236, -46, 0), (18, 4, 4.5), band="DARK")
    add_box(mb, (-236, -64, 0), (18, 4, 4.5), band="DARK")
    add_box(mb, (-228, -55, 0), (4, 22, 4.5), band="DARK")
    add_box(mb, (-244, -55, 0), (4, 22, 4.5), band="DARK")
    # markings on the body right side and the magazine well
    decal(mb, -246, -170, -4, 16.2, 26.05, 4, 192)
    cal_decal(mb, -2, 28, -52, -44.8, 23.05)
    return mb, (438.0, 0.0, 0.0), (-112.0, 12.0, 29.0)
