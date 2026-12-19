"""Gun builder for the Frontborne starter gun pack: viper. Used by gen_pack.py.

Returns (MeshBuilder, muzzle_mm, eject_mm); units in millimetres, bore axis y = 0, z = 0.
Original design; sample only."""
from __future__ import annotations

from gunlib import MeshBuilder, add_box, add_cyl
import gunpack_lib as gp
from pack_markings import decal, cal_decal


def build_viper():
    mb = MeshBuilder()
    # receiver group
    add_box(mb, (0, 8, 0), (286, 54, 44), bevel=5, band="POLY")             # upper receiver
    add_box(mb, (-18, -28, 0), (196, 44, 40), bevel=4, band="POLY")         # lower receiver
    add_box(mb, (58, -56, 0), (52, 44, 44), bevel=3, band="POLY")           # magwell
    add_box(mb, (58, -80, 0), (60, 10, 48), bevel=2.5, band="POLY")         # magwell flare
    add_box(mb, (28, 14, 22.3), (56, 18, 1.6), band="DARK")                 # ejection port mouth
    add_box(mb, (28, 14, 23.9), (62, 24, 2.4), bevel=0.9, band="STEEL")     # dust cover
    add_box(mb, (66, 10, 24), (14, 18, 8), bevel=2.5, band="POLY", rot=(0, 22, 0))  # brass deflector
    add_cyl(mb, (-96, 22, -22), (-96, 22, -38), 4.5, seg=10, band="STEEL", bevel=1.0)  # charging handle
    add_box(mb, (-96, 22, -40), (10, 14, 10), bevel=2.5, band="DARK")       # charging knob
    add_box(mb, (-8, -22, -22.4), (30, 9, 4), bevel=1.5, band="STEEL")      # bolt catch (left)
    add_cyl(mb, (40, -44, -20), (40, -44, 20), 4.2, seg=10, band="STEEL")   # takedown pin (front)
    add_cyl(mb, (-100, -34, -20), (-100, -34, 20), 4.2, seg=10, band="STEEL")  # takedown pin (rear)
    add_cyl(mb, (20, -38, 20), (20, -38, 27), 7.5, seg=12, band="STEEL", bevel=1.0)   # mag release
    add_cyl(mb, (20, -38, -20), (20, -38, -27), 7.5, seg=12, band="STEEL", bevel=1.0)
    add_cyl(mb, (-52, -36, 20), (-52, -36, 24), 6, seg=12, band="STEEL", bevel=1.0)   # selector
    add_box(mb, (-40, -36, 25.2), (26, 7, 5), bevel=1.5, band="ACCENT", rot=(0, 0, 16))
    add_cyl(mb, (-52, -36, -20), (-52, -36, -24), 6, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (-40, -36, -25.2), (26, 7, 5), bevel=1.5, band="ACCENT", rot=(0, 0, 16))
    add_box(mb, (-26, -58, 0), (7, 40, 8), bevel=2, band="STEEL", rot=(0, 0, 12))    # trigger
    add_box(mb, (-20, -82, 0), (66, 5, 18), bevel=2, band="STEEL")          # trigger guard bottom
    add_box(mb, (11, -60, 0), (5, 42, 18), bevel=2, band="STEEL")           # trigger guard front
    gp.add_rail(mb, -128, 116, 38, width=22, band="STEEL")
    # handguard x 143..245
    add_box(mb, (194, 6, 0), (102, 46, 44), bevel=8, band="POLY")
    gp.add_rail(mb, 143, 240, 33, width=22, band="STEEL")
    for sx in (166, 194, 222):
        add_box(mb, (sx, 4, 22.2), (20, 8, 1.6), band="DARK")
        add_box(mb, (sx, 4, -22.2), (20, 8, 1.6), band="DARK")
        add_box(mb, (sx, -17.2, 0), (20, 1.6, 10), band="DARK")
    add_box(mb, (180, 6, -24.5), (44, 10, 6), bevel=1.0, band="STEEL")      # short side rail (left)
    for sx in (166, 178, 190, 202):
        add_box(mb, (sx, 13, -24.5), (7, 5, 8), band="STEEL")
    # barrel and suppressor
    add_cyl(mb, (143, 0, 0), (248, 0, 0), 8.5, seg=16, band="STEEL")
    add_cyl(mb, (236, 0, 0), (246, 0, 0), 15, seg=16, band="DARK", bevel=1.5)      # thread collar
    add_cyl(mb, (246, 0, 0), (330, 0, 0), 16.5, seg=18, band="STEEL", bevel=3.0)   # suppressor body
    for gx in (262, 286, 310):
        add_cyl(mb, (gx, 0, 0), (gx + 5, 0, 0), 17.6, seg=18, band="DARK", bevel=1.0)  # baffle rings
    add_cyl(mb, (328, 0, 0), (336, 0, 0), 14.5, seg=18, band="DARK", bevel=1.5)    # end cap
    # straight 9 mm stick magazine
    add_box(mb, (58, -148, 0), (30, 132, 26), bevel=3, band="DARK", rot=(0, 0, -4))
    add_box(mb, (52, -218, 0), (38, 10, 30), bevel=2.5, band="DARK", rot=(0, 0, -4))
    for i in range(3):
        add_box(mb, (72.8 - i * 1.1, -122 - i * 28, 0), (2.8, 14, 14), band="STEEL", rot=(0, 0, -4))
    # pistol grip
    add_box(mb, (-68, -90, 0), (40, 106, 32), bevel=7, band="POLY", rot=(0, 0, -14))
    add_box(mb, (-74, -96, 0), (26, 74, 35.6), bevel=3, band="RUBBER", rot=(0, 0, -14))
    add_box(mb, (-84, -144, 0), (44, 10, 34), bevel=3, band="DARK", rot=(0, 0, -14))
    # side-folding skeleton stock
    add_cyl(mb, (-146, 8, -24), (-146, 8, 24), 9.5, seg=14, band="STEEL", bevel=1.5)   # hinge knuckle
    add_box(mb, (-151, 8, 0), (12, 34, 34), bevel=3, band="STEEL")
    add_box(mb, (-206, 28, 0), (112, 11, 22), bevel=2.5, band="STEEL", rot=(0, 0, -3))  # top strut
    add_box(mb, (-210, -10, 0), (104, 10, 18), bevel=2.5, band="STEEL", rot=(0, 0, 7))  # lower strut
    add_box(mb, (-252, 36, 0), (30, 12, 20), bevel=2.5, band="STEEL", rot=(0, 0, 14))
    add_box(mb, (-262, 6, 0), (12, 96, 34), bevel=4, band="RUBBER")         # butt pad
    add_box(mb, (-252, 52, 0), (20, 16, 26), bevel=3, band="STEEL")         # cheek pad
    add_box(mb, (-196, -46, 0), (34, 8, 12), bevel=2, band="STEEL", rot=(0, 0, 10))  # brace
    add_box(mb, (-132, 8, -23.5), (24, 18, 6), bevel=2, band="STEEL")       # folding latch (left)
    add_cyl(mb, (-124, 8, -24), (-124, 8, -32), 5, seg=10, band="DARK", bevel=1.0)
    # sights (sight line y = 61)
    add_box(mb, (-104, 45, 0), (30, 10, 24), bevel=2, band="STEEL")
    add_box(mb, (-104, 58, 8.5), (10, 18, 5), bevel=1.2, band="STEEL")
    add_box(mb, (-104, 58, -8.5), (10, 18, 5), bevel=1.2, band="STEEL")
    add_cyl(mb, (-108, 61, 0), (-103, 61, 0), 7.5, seg=14, band="STEEL", bevel=0.8)
    add_cyl(mb, (-103.2, 61, 0), (-101.8, 61, 0), 3.6, seg=10, band="DARK")
    add_box(mb, (224, 42, 0), (22, 10, 22), bevel=2, band="STEEL")
    add_box(mb, (224, 58, 8), (9, 24, 4), bevel=1.2, band="STEEL")
    add_box(mb, (224, 58, -8), (9, 24, 4), bevel=1.2, band="STEEL")
    add_box(mb, (224, 70.5, 0), (9, 4, 20), bevel=1.2, band="STEEL")
    add_box(mb, (224, 54, 0), (4, 16, 4), bevel=0.8, band="DARK")
    # front sling loop
    add_box(mb, (-124, -8, -22), (18, 4, 4.5), band="DARK")
    add_box(mb, (-124, -26, -22), (18, 4, 4.5), band="DARK")
    add_box(mb, (-116, -17, -22), (4, 22, 4.5), band="DARK")
    add_box(mb, (-132, -17, -22), (4, 22, 4.5), band="DARK")
    # markings
    decal(mb, -58, 18, -2, 18, 22.05, 4, 192)
    cal_decal(mb, 46, 70, -69, -61.4, 22.05)
    return mb, (336.0, 0.0, 0.0), (28.0, 14.0, 24.0)
