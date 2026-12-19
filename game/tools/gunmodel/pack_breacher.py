"""Gun builder for the Frontborne starter gun pack: breacher. Used by gen_pack.py.

Returns (MeshBuilder, muzzle_mm, eject_mm); units in millimetres, bore axis y = 0, z = 0.
Original design; sample only."""
from __future__ import annotations

from gunlib import MeshBuilder, add_box, add_cyl
import gunpack_lib as gp
from pack_markings import decal, cal_decal


def build_breacher():
    mb = MeshBuilder()
    # receiver
    add_box(mb, (0, 8, 0), (250, 64, 46), bevel=5, band="STEEL")
    add_box(mb, (-10, 42, 0), (214, 6, 28), bevel=1.5, band="STEEL")        # top rib
    add_box(mb, (30, 12, 23.0), (86, 20, 1.6), band="DARK")                 # ejection port mouth
    add_box(mb, (30, 12, 24.2), (70, 24, 2.0), bevel=0.8, band="STEEL")     # bolt
    add_box(mb, (80, 10, 24.5), (14, 16, 7), bevel=2.5, band="STEEL", rot=(0, 22, 0))
    add_cyl(mb, (-60, -18, 20), (-60, -18, 26), 6.5, seg=12, band="STEEL", bevel=1.0)
    add_cyl(mb, (70, -20, 20), (70, -20, 26), 6.5, seg=12, band="STEEL", bevel=1.0)
    add_cyl(mb, (-60, -18, -20), (-60, -18, -26), 6.5, seg=12, band="STEEL", bevel=1.0)
    add_cyl(mb, (70, -20, -20), (70, -20, -26), 6.5, seg=12, band="STEEL", bevel=1.0)
    # trigger and guard
    add_box(mb, (-32, -44, 0), (7, 42, 8), bevel=2, band="STEEL", rot=(0, 0, 14))
    add_box(mb, (-24, -78, 0), (70, 5, 18), bevel=2, band="STEEL")
    add_box(mb, (8, -52, 0), (5, 54, 18), bevel=2, band="STEEL")
    add_box(mb, (-88, -14, 24.5), (12, 8, 4), bevel=1.5, band="ACCENT")     # cross-bolt safety
    add_box(mb, (-88, -14, -24.5), (12, 8, 4), bevel=1.5, band="ACCENT")
    # barrel x 100..608
    add_cyl(mb, (100, 0, 0), (600, 0, 0), 11.5, seg=18, band="STEEL")
    add_cyl(mb, (598, 0, 0), (608, 0, 0), 12.5, seg=18, band="DARK", bevel=1.5)   # muzzle crown
    for bx in (150, 420):
        add_cyl(mb, (bx, 0, 0), (bx + 10, 0, 0), 12.8, seg=18, band="STEEL", bevel=1.2)
    add_box(mb, (330, 13.5, 0), (510, 4, 8), bevel=1.0, band="STEEL")       # vent rib
    # magazine tube under the barrel
    add_cyl(mb, (80, -25, 0), (560, -25, 0), 10, seg=16, band="STEEL")
    add_cyl(mb, (560, -25, 0), (574, -25, 0), 12, seg=16, band="DARK", bevel=1.8)  # magazine cap
    add_cyl(mb, (574, -25, 0), (578, -25, 0), 8, seg=12, band="DARK", bevel=1.0)
    add_box(mb, (540, -12, 0), (16, 44, 30), bevel=3, band="STEEL")         # barrel clamp
    add_cyl(mb, (548, -12, 15), (548, -12, 19), 5, seg=10, band="DARK", bevel=0.8)
    add_cyl(mb, (548, -12, -15), (548, -12, -19), 5, seg=10, band="DARK", bevel=0.8)
    # wood pump forend x 300..470 with grip ribs
    add_box(mb, (385, -22, 0), (170, 46, 46), bevel=9, band="POLY")
    for i in range(7):
        add_box(mb, (318 + i * 22, -22, 0), (7, 50, 50), bevel=2.5, band="POLY")
    add_box(mb, (215, -14, 15), (170, 6, 4), band="STEEL")                  # action bars
    add_box(mb, (215, -14, -15), (170, 6, 4), band="STEEL")
    # wood stock: wrist, butt, comb, rubber pad
    add_box(mb, (-195, -8, 0), (140, 44, 38), bevel=9, band="POLY", rot=(0, 0, 12))
    add_box(mb, (-305, -34, 0), (150, 104, 44), bevel=12, band="POLY", rot=(0, 0, 8))
    add_box(mb, (-306, 22, 0), (110, 16, 38), bevel=5, band="POLY", rot=(0, 0, 12))
    add_box(mb, (-380, -44, 0), (14, 108, 48), bevel=5, band="RUBBER", rot=(0, 0, 8))
    add_box(mb, (-354, -94, 0), (10, 8, 40), bevel=2.5, band="STEEL", rot=(0, 0, 8))   # grip cap
    # side saddle with 4 spare shells on the left of the receiver
    add_box(mb, (-25, 12, -25.2), (100, 10, 3), bevel=1.0, band="POLY")
    for i in range(4):
        sx = -62 + i * 22
        add_cyl(mb, (sx, -8, -27.5), (sx, 30, -27.5), 8.2, seg=12, band="DARK")              # hull
        add_cyl(mb, (sx, 30, -27.5), (sx, 37, -27.5), 8.6, seg=12, band="ACCENT", bevel=1.2)  # brass base
    # sights: ghost ring rear, brass bead front
    add_box(mb, (-70, 48, 0), (30, 8, 24), bevel=2, band="STEEL")
    add_box(mb, (-70, 60, 9), (10, 18, 5), bevel=1.2, band="STEEL")
    add_box(mb, (-70, 60, -9), (10, 18, 5), bevel=1.2, band="STEEL")
    add_cyl(mb, (-74, 63, 0), (-69, 63, 0), 7.0, seg=14, band="STEEL", bevel=0.8)
    add_cyl(mb, (-69.2, 63, 0), (-67.8, 63, 0), 3.4, seg=10, band="DARK")
    add_cyl(mb, (592, 17, 0), (592, 25, 0), 4.5, seg=12, band="STEEL", bevel=1.2)
    add_cyl(mb, (592, 25, 0), (592, 32, 0), 3.2, seg=12, band="ACCENT", bevel=1.0)
    # rear sling stud
    add_box(mb, (-330, 6, 24), (4, 22, 4), band="DARK")
    add_cyl(mb, (-330, 18, 22), (-330, 18, 27), 5, seg=10, band="DARK", bevel=0.8)
    # markings on the receiver right side
    decal(mb, -68, -8, -4, 12, 23.05, 4, 192)
    cal_decal(mb, -116, -72, -2, 6.8, 23.05)
    return mb, (608.0, 0.0, 0.0), (30.0, 12.0, 24.5)
