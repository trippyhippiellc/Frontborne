"""Gun builder for the Frontborne starter gun pack: bulwark. Used by gen_pack.py.

Returns (MeshBuilder, muzzle_mm, eject_mm); units in millimetres, bore axis y = 0, z = 0.
Original design; sample only."""
from __future__ import annotations

from gunlib import MeshBuilder, add_box, add_cyl
import gunpack_lib as gp
from pack_markings import decal, cal_decal


def build_bulwark():
    mb = MeshBuilder()
    # receiver group
    add_box(mb, (0, 6, 0), (340, 70, 56), bevel=6, band="STEEL")
    add_box(mb, (10, 46, 0), (190, 16, 54), bevel=3, band="DARK")           # feed cover
    add_box(mb, (10, 56, 0), (150, 8, 46), bevel=2, band="POLY")            # cover top pad
    add_box(mb, (100, 46, 0), (16, 16, 58), bevel=2.5, band="STEEL")        # cover hinge
    add_box(mb, (-82, 30, 28.5), (60, 14, 3), bevel=1.0, band="STEEL")      # feed tray latch
    add_box(mb, (15, -14, 28.3), (110, 22, 1.6), band="DARK")               # ejection port mouth
    add_box(mb, (10, -14, 29.4), (100, 16, 2.2), bevel=0.8, band="STEEL")   # bolt carrier
    gp.add_rail(mb, -160, -86, 41, width=20, band="STEEL")
    # rear sight
    add_box(mb, (-128, 55, 0), (34, 12, 26), bevel=2, band="STEEL")
    add_box(mb, (-128, 70, 9), (10, 20, 5), bevel=1.2, band="STEEL")
    add_box(mb, (-128, 70, -9), (10, 20, 5), bevel=1.2, band="STEEL")
    add_cyl(mb, (-132, 73, 0), (-127, 73, 0), 7.5, seg=14, band="STEEL", bevel=0.8)
    add_cyl(mb, (-127.2, 73, 0), (-125.8, 73, 0), 3.6, seg=10, band="DARK")
    # carry handle: two posts, tube, rubber grip sleeve
    add_box(mb, (-96, 70, 0), (14, 30, 20), bevel=3, band="DARK")
    add_box(mb, (56, 70, 0), (14, 30, 20), bevel=3, band="DARK")
    add_cyl(mb, (-118, 88, 0), (78, 88, 0), 7.5, seg=16, band="STEEL")
    add_cyl(mb, (-58, 88, 0), (20, 88, 0), 10, seg=16, band="RUBBER", bevel=2.0)
    for rx in (-44, -26, 4):
        add_cyl(mb, (rx, 88, 0), (rx + 6, 88, 0), 10.8, seg=16, band="DARK", bevel=1.0)
    # barrel, flash hider, gas tube, gas block, front sight
    add_cyl(mb, (170, 0, 0), (612, 0, 0), 12, seg=18, band="STEEL")
    add_cyl(mb, (610, 0, 0), (650, 0, 0), 15, seg=18, band="STEEL", bevel=3.0)   # flash hider
    for bx in (620, 632):
        add_box(mb, (bx, 0, 13.5), (8, 8, 4), band="DARK")
        add_box(mb, (bx, 0, -13.5), (8, 8, 4), band="DARK")
        add_box(mb, (bx, 13.5, 0), (8, 4, 14), band="DARK")
    add_cyl(mb, (648, 0, 0), (656, 0, 0), 11.5, seg=18, band="DARK", bevel=1.5)
    add_cyl(mb, (170, 23, 0), (500, 23, 0), 6.5, seg=14, band="STEEL")      # gas tube
    add_box(mb, (500, 10, 0), (34, 44, 28), bevel=4, band="DARK")           # gas block
    add_cyl(mb, (500, -14, 0), (500, -32, 0), 5, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (560, 24, 0), (26, 30, 20), bevel=3, band="STEEL")          # front sight base
    add_box(mb, (560, 46, 7.5), (10, 16, 4.5), bevel=1.2, band="STEEL")
    add_box(mb, (560, 46, -7.5), (10, 16, 4.5), bevel=1.2, band="STEEL")
    add_box(mb, (560, 42, 0), (4, 14, 4), bevel=0.8, band="DARK")           # front post
    # handguard x 210..390 (tan polymer) with vents
    add_box(mb, (300, 0, 0), (180, 54, 52), bevel=10, band="POLY")
    for sx in (246, 282, 318, 354):
        add_box(mb, (sx, -6, 26.2), (24, 18, 1.6), bevel=1.0, band="DARK")
        add_box(mb, (sx, -6, -26.2), (24, 18, 1.6), bevel=1.0, band="DARK")
        add_box(mb, (sx, -27.2, 0), (24, 1.6, 22), bevel=1.0, band="DARK")
    # bipod under the barrel
    add_box(mb, (522, -22, 0), (34, 20, 34), bevel=3, band="DARK")
    add_cyl(mb, (522, -22, -18), (522, -22, 18), 5, seg=12, band="STEEL", bevel=1.0)
    for sz in (-1, 1):
        add_cyl(mb, (522, -28, sz * 12), (470, -150, sz * 78), 5.2, seg=12, band="STEEL")
        add_cyl(mb, (470, -150, sz * 78), (464, -162, sz * 85), 8.5, seg=14, band="RUBBER", bevel=2.0)
        add_cyl(mb, (534, -92, sz * 46), (506, -148, sz * 76), 3.6, seg=10, band="DARK")
    add_box(mb, (497, -92, 0), (10, 8, 56), bevel=2, band="STEEL")          # leg cross brace
    # box magazine (tan polymer) with adapter, base rim, ribs, latch
    add_box(mb, (16, -82, 0), (166, 96, 92), bevel=9, band="POLY")
    add_box(mb, (16, -32, 0), (140, 14, 74), bevel=3, band="DARK")
    add_box(mb, (16, -132, 0), (172, 12, 96), bevel=4, band="DARK")
    for mx in (-36, 0, 36):
        add_box(mb, (mx, -82, 46.6), (14, 74, 2.4), bevel=1.5, band="POLY")
        add_box(mb, (mx, -82, -46.6), (14, 74, 2.4), bevel=1.5, band="POLY")
    add_box(mb, (-66, -60, 30), (10, 26, 12), bevel=2.5, band="STEEL")
    # ammo belt on the left: brass rounds + steel links
    for i in range(6):
        bx = -54 + i * 15
        by = 18 - i * 2.2
        add_cyl(mb, (bx, by, -29), (bx, by, -66), 6.8, seg=12, band="ACCENT", bevel=1.2)
        add_box(mb, (bx + 6.5, by, -48), (5, 12, 26), bevel=1.2, band="DARK")
    # pistol grip, trigger, guard, selector
    add_box(mb, (-128, -84, 0), (42, 108, 36), bevel=8, band="POLY", rot=(0, 0, -16))
    add_box(mb, (-136, -92, 0), (28, 76, 39.6), bevel=3, band="RUBBER", rot=(0, 0, -16))
    add_box(mb, (-146, -144, 0), (46, 10, 38), bevel=3, band="DARK", rot=(0, 0, -16))
    add_box(mb, (-96, -56, 0), (7, 48, 8), bevel=2, band="STEEL", rot=(0, 0, 12))
    add_box(mb, (-88, -86, 0), (64, 5, 18), bevel=2, band="STEEL")
    add_box(mb, (-58, -58, 0), (5, 56, 18), bevel=2, band="STEEL")
    add_box(mb, (-100, -34, 29.3), (10, 8, 4), bevel=1.5, band="ACCENT")
    add_box(mb, (-100, -34, -29.3), (10, 8, 4), bevel=1.5, band="ACCENT")
    # fixed polymer stock
    add_box(mb, (-182, 4, 0), (24, 66, 50), bevel=4, band="STEEL")          # hinge block
    add_box(mb, (-262, 2, 0), (150, 62, 44), bevel=9, band="POLY")
    add_box(mb, (-262, 34, 0), (110, 16, 36), bevel=5, band="POLY")
    add_box(mb, (-262, 43, 0), (80, 5, 30), bevel=2, band="RUBBER")
    add_box(mb, (-350, -6, 0), (14, 104, 46), bevel=5, band="RUBBER")
    add_box(mb, (-268, -36, 0), (70, 14, 30), bevel=4, band="POLY")
    add_cyl(mb, (-230, 4, 22), (-230, 4, 29), 7, seg=12, band="STEEL", bevel=1.0)  # QD socket
    add_cyl(mb, (-250, -42, 0), (-250, -56, 0), 4.5, seg=10, band="DARK", bevel=1.0)  # sling swivel
    add_box(mb, (-250, -60, 0), (14, 4.5, 16), bevel=1.5, band="DARK")
    # markings on receiver right side and the magazine box
    decal(mb, -164, -104, -21, -1, 28.05, 4, 192)
    cal_decal(mb, 50, 90, -62, -49.2, 46.05)
    return mb, (656.0, 0.0, 0.0), (15.0, -14.0, 30.5)
