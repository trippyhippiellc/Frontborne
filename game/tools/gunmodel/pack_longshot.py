"""Gun builder for the Frontborne starter gun pack: longshot. Used by gen_pack.py.

Returns (MeshBuilder, muzzle_mm, eject_mm); units in millimetres, bore axis y = 0, z = 0.
Original design; sample only."""
from __future__ import annotations

from gunlib import MeshBuilder, add_box, add_cyl
import gunpack_lib as gp
from pack_markings import decal, cal_decal


def build_longshot():
    mb = MeshBuilder()
    # chassis bedding block + round receiver + bolt
    add_box(mb, (-20, -16, 0), (240, 34, 44), bevel=4, band="DARK")
    add_cyl(mb, (-130, 0, 0), (90, 0, 0), 17, seg=18, band="STEEL")         # receiver tube
    add_cyl(mb, (-130, 0, 0), (-152, 0, 0), 14, seg=16, band="DARK", bevel=2.0)   # bolt shroud
    add_cyl(mb, (-152, 0, 0), (-160, 0, 0), 8.5, seg=14, band="ACCENT", bevel=1.5)  # cocking indicator
    add_cyl(mb, (-96, 0, 14), (-96, -24, 46), 5.5, seg=12, band="STEEL")    # bolt handle arm
    add_cyl(mb, (-96, -24, 46), (-96, -28, 53), 8.5, seg=14, band="ACCENT", bevel=2.0)  # bolt knob
    gp.add_rail(mb, -110, 86, 18, width=22, band="STEEL")
    # barrel: shank, heavy taper, muzzle brake
    add_cyl(mb, (90, 0, 0), (180, 0, 0), 15, seg=18, band="STEEL")
    add_cyl(mb, (180, 0, 0), (740, 0, 0), 12.5, seg=18, band="STEEL", radius1=10.0)
    add_cyl(mb, (740, 0, 0), (796, 0, 0), 15.5, seg=18, band="STEEL", bevel=3.0)   # muzzle brake
    add_cyl(mb, (794, 0, 0), (802, 0, 0), 13.0, seg=18, band="DARK", bevel=1.5)    # crown
    for bx in (754, 770):
        add_box(mb, (bx, 12.5, 0), (8, 4, 16), band="DARK")
        add_box(mb, (bx, 0, 13.5), (8, 8, 4), band="DARK")
        add_box(mb, (bx, 0, -13.5), (8, 8, 4), band="DARK")
    # polymer stock: butt, cheek riser, pad, wrist, grip
    add_box(mb, (-330, -22, 0), (190, 86, 44), bevel=10, band="POLY", rot=(0, 0, 7))
    add_box(mb, (-318, 40, 0), (130, 20, 36), bevel=6, band="POLY", rot=(0, 0, 5))
    add_box(mb, (-320, 52, 0), (96, 6, 30), bevel=2.5, band="RUBBER", rot=(0, 0, 5))
    add_box(mb, (-424, -34, 0), (14, 112, 48), bevel=5, band="RUBBER", rot=(0, 0, 7))
    add_box(mb, (-205, -6, 0), (150, 46, 38), bevel=8, band="POLY", rot=(0, 0, 10))
    add_box(mb, (-186, -84, 0), (40, 104, 34), bevel=8, band="POLY", rot=(0, 0, -13))
    add_box(mb, (-193, -90, 0), (26, 74, 37.6), bevel=3, band="RUBBER", rot=(0, 0, -13))
    add_box(mb, (-204, -140, 0), (44, 10, 36), bevel=3, band="DARK", rot=(0, 0, -13))
    add_box(mb, (-360, -54, 0), (60, 16, 46), bevel=5, band="POLY", rot=(0, 0, 7))   # toe block
    # free-float polymer handguard with vents and top rail
    add_box(mb, (350, -12, 0), (300, 46, 48), bevel=9, band="POLY")
    gp.add_rail(mb, 200, 500, 12, width=22, band="STEEL")
    for sx in (250, 300, 350, 400, 450):
        add_box(mb, (sx, 2, 24.2), (26, 9, 1.6), band="DARK")
        add_box(mb, (sx, 2, -24.2), (26, 9, 1.6), band="DARK")
        add_box(mb, (sx, -35.2, 0), (26, 1.6, 10), band="DARK")
    add_box(mb, (450, -37, 0), (80, 6, 22), bevel=1.0, band="STEEL")        # short bottom rail (no bipod)
    for i in range(6):
        add_box(mb, (418 + i * 11.3, -42.5, 0), (6.5, 5, 20), band="STEEL")
    # detachable box magazine + release
    add_box(mb, (40, -56, 0), (78, 56, 38), bevel=5, band="DARK")
    add_box(mb, (38, -88, 0), (82, 12, 42), bevel=3, band="STEEL")
    add_box(mb, (40, -32, 0), (84, 10, 44), bevel=2.5, band="DARK")
    add_box(mb, (4, -48, 19.5), (14, 22, 5), bevel=2, band="STEEL", rot=(0, 0, 20))
    # trigger guard + trigger
    add_box(mb, (-112, -54, 0), (52, 5, 18), bevel=2, band="STEEL")
    add_box(mb, (-88, -40, 0), (5, 26, 18), bevel=2, band="STEEL")
    add_box(mb, (-108, -40, 0), (7, 22, 8), bevel=2, band="STEEL", rot=(0, 0, 10))
    # scope (sight line y = 88): base, rings, tube, bells, turrets
    add_box(mb, (40, 32, 0), (200, 14, 30), bevel=2.5, band="DARK")
    for rx in (0, 170):
        add_box(mb, (rx, 36, 0), (24, 22, 32), bevel=3, band="STEEL")
        add_box(mb, (rx, 56, 0), (18, 30, 42), bevel=5, band="STEEL")
        add_cyl(mb, (rx - 9, 88, 0), (rx + 9, 88, 0), 20.5, seg=18, band="STEEL", bevel=1.5)
    add_cyl(mb, (-70, 88, 0), (230, 88, 0), 16.5, seg=18, band="DARK")       # main tube
    add_cyl(mb, (-98, 88, 0), (-66, 88, 0), 22, seg=18, band="DARK", radius1=17, bevel=3)  # ocular bell
    add_cyl(mb, (-102, 88, 0), (-96, 88, 0), 23, seg=18, band="STEEL", bevel=2.0)  # eyepiece ring
    add_cyl(mb, (-104, 88, 0), (-102, 88, 0), 18, seg=18, band="STEEL")       # ocular lens
    add_cyl(mb, (230, 88, 0), (282, 88, 0), 17, seg=18, band="DARK", radius1=25, bevel=3)  # objective bell
    add_cyl(mb, (280, 88, 0), (286, 88, 0), 26, seg=18, band="STEEL", bevel=2.0)  # objective ring
    add_cyl(mb, (286, 88, 0), (288, 88, 0), 22, seg=18, band="STEEL")         # objective lens
    add_cyl(mb, (110, 104, 0), (110, 120, 0), 9.5, seg=14, band="DARK", bevel=2.0)  # elevation turret
    add_cyl(mb, (110, 120, 0), (110, 126, 0), 6.5, seg=12, band="STEEL", bevel=1.2)
    add_cyl(mb, (110, 88, 17), (110, 88, 34), 9.5, seg=14, band="DARK", bevel=2.0)  # windage turret
    add_cyl(mb, (110, 88, 34), (110, 88, 40), 6.5, seg=12, band="STEEL", bevel=1.2)
    add_cyl(mb, (110, 88, -17), (110, 88, -31), 8.5, seg=14, band="DARK", bevel=2.0)
    # sling studs
    add_cyl(mb, (-335, -22, 22), (-335, -22, 28), 5, seg=10, band="DARK", bevel=0.8)
    add_box(mb, (-335, -30, 25), (4, 16, 4), band="DARK")
    # markings on receiver right side and magazine
    decal(mb, -70, -6, -12, 8, 17.05, 4, 192)
    cal_decal(mb, 24, 56, -66, -58.1, 19.05)
    return mb, (802.0, 0.0, 0.0), (40.0, 0.0, 20.0)
