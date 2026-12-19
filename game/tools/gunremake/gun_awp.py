"""Builder for the awp remake: one function returning (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm)."""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_TAG, MeshBuilder, add_box, add_cyl, add_disc, add_loft, add_rail,
                        add_recess, add_screw, add_side_rail, decal)
from remake_parts import curved_mag, side_pins, sling_loop



# ════════════════════════════════════════════════════════════════════════════════
# 4. AWP  (B301, "awp"): 1170 mm, olive thumbhole chassis, heavy barrel, bolt action
# ════════════════════════════════════════════════════════════════════════════════
AWP_SIGHT_Y = 62.0


def build_awp():
    mb = MeshBuilder()
    SIGHT_Y = AWP_SIGHT_Y
    # ── body: round action tube, bedding block, shroud, recoil lug ────────────
    mb.use("body")
    add_cyl(mb, (-170, -2, 0), (160, -2, 0), 17.0, seg=24, band="STEEL")          # action tube
    add_box(mb, (-10, -23, 0), (300, 24, 40), bevel=4, band="STEEL")              # chassis bedding block
    add_cyl(mb, (-202, -2, 0), (-168, -2, 0), 14.4, seg=20, band="DARK", bevel=2.0)  # bolt shroud
    add_cyl(mb, (-208, -2, 0), (-202, -2, 0), 7.0, seg=14, band="ACCENT", bevel=1.2)  # cocking indicator
    add_box(mb, (140, -16, 0), (16, 34, 44), bevel=3, band="STEEL")               # recoil lug
    add_box(mb, (14, 0, 17.6), (84, 24, 2.4), bevel=1.0, band="STEEL")            # ejection port boss (right)
    for cx, cy, sx, sy in ((14, 12.0, 74, 3), (14, -12.0, 74, 3), (52, 0, 3, 21), (-24, 0, 3, 21)):
        add_recess(mb, (cx, cy, 18.95), (sx, sy, 1.4))
    for sx in (-150, -112, 96, 126):
        side_pins(mb, (sx,), -22, 20.0, r=3.4)
    for cx in (-120, -40, 40, 120):
        add_screw(mb, (cx, -35.0, 0), (0, -1, 0), r=4.0, h=2.6)                   # action screws
    add_box(mb, (150, -6, 0), (14, 24, 30), bevel=2.4, band="DARK")               # barrel clamp sleeve

    # ── rail: top rail on the action, straight and level for any optic ────────
    mb.use("rail")
    add_rail(mb, -152, 132, 20.5, width=21.2, base_h=7.0, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    for cx in (-130, -70, 0, 70, 110):
        add_screw(mb, (cx, 17.0, 10.5), (0, -1, 0), r=3.0, h=2.6)
    add_recess(mb, (-10, 24.2, 0), (260, 1.2, 4.0))

    # ── barrel: heavy free-floating barrel, shoulder, muzzle crown, ports ─────
    mb.use("barrel")
    add_cyl(mb, (150, 0, 0), (558, 0, 0), 13.0, seg=24, band="STEEL", radius1=10.6)
    add_cyl(mb, (150, 0, 0), (176, 0, 0), 16.2, seg=24, band="DARK", bevel=2.0)   # barrel shoulder
    for i in range(6):                                                            # flutes
        ang = i * math.pi / 3.0
        fx, fy = 0.0, 10.2
        add_recess(mb, (340, 0.0 + math.sin(ang) * 10.0, math.cos(ang) * 10.0), (330, 3.0, 3.0),
                   rot=(math.degrees(ang), 0, 0))
    add_cyl(mb, (552, 0, 0), (578, 0, 0), 13.6, seg=20, band="STEEL", bevel=2.2)  # muzzle brake body
    add_cyl(mb, (574, 0, 0), (585, 0, 0), 14.4, seg=20, band="DARK", bevel=1.4)   # crown ring
    for bx in (560, 570):
        add_recess(mb, (bx, 0, 0), (7, 6, 28.4))
        add_recess(mb, (bx, 13.0, 0), (7, 3, 12))

    # ── handguard / fore-end: olive polymer with vents and sling stud ─────────
    mb.use("handguard")
    add_box(mb, (215, -14, 0), (150, 46, 50), bevel=12, band="POLY")              # fore-end
    add_box(mb, (215, 6, 0), (140, 12, 40), bevel=6, band="POLY")
    for hx in (168, 198, 228, 258):
        for sz in (1, -1):
            add_recess(mb, (hx, -14, sz * 25.2), (18, 9, 1.6))                    # vents
    add_box(mb, (290, -14, 0), (8, 44, 48), bevel=3, band="STEEL")                # fore-end tip
    for hx in (183, 213, 243, 273):
        for sz in (1, -1):
            add_recess(mb, (hx, -2, sz * 25.2), (12, 6, 1.6))                     # upper vents
    add_box(mb, (215, -38.0, 0), (90, 5.0, 19.0), bevel=1.2, band="STEEL")        # fore-end accessory rail
    for i in range(8):
        add_box(mb, (176.0 + i * 11.0, -42.4, 0), (5.8, 5.0, 17.0), bevel=0.9, band="STEEL")
    add_cyl(mb, (250, -40, 0), (250, -40, 0.1), 0.1, seg=4, band="STEEL")
    add_cyl(mb, (252, -38, 0), (252, -46, 0), 5.0, seg=12, band="STEEL", bevel=1.0)  # sling stud
    sling_loop(mb, 252, -56, 0, h=16.0, w=12.0, band="DARK")

    # ── stock: thumbhole chassis (upper beam, lower beam, butt, cheek) ────────
    mb.use("stock")
    add_box(mb, (-366, 2, 0), (420, 44, 44), bevel=12, band="POLY", rot=(0, 0, -3))   # upper beam
    add_box(mb, (-352, -72, 0), (430, 34, 42), bevel=10, band="POLY", rot=(0, 0, 4))  # lower beam
    add_box(mb, (-548, -22, 0), (36, 130, 46), bevel=10, band="POLY")             # butt block
    add_box(mb, (-420, 34, 0), (180, 22, 40), bevel=7, band="DARK")               # cheek pad
    for cx in (-480, -440, -400, -360):
        add_recess(mb, (cx, 45.2, 0), (22, 1.6, 28))                              # cheek pad ribs
    add_box(mb, (-566, -24, 0), (4, 128, 45), bevel=1.0, band="STEEL")            # butt spacer 1    add_box(mb, (-561, -24, 0), (4, 128, 45), bevel=1.0, band="DARK")             # spacer 2
    add_box(mb, (-577, -24, 0), (16, 136, 48), bevel=4.0, band="DARK")            # recoil pad
    for i in range(6):
        add_box(mb, (-584.6, -78 + i * 22, 0), (1.8, 8, 42), bevel=0.6, band="DARK")
    add_box(mb, (-176, -46, 0), (36, 12, 22), bevel=3, band="STEEL")              # thumbhole reinforcement
    for cx in (-520, -480, -440, -400):
        for sz in (1, -1):
            add_recess(mb, (cx, -62, sz * 21.2), (26, 6, 1.4))                    # lower beam side slots
            add_recess(mb, (cx + 10, -4, sz * 22.2), (30, 6, 1.4))                # upper beam side slots
    sling_loop(mb, -540, -96, -25.0, h=22.0, w=16.0, band="DARK")
    add_cyl(mb, (-500, -10, 23.0), (-500, -10, 29.0), 6.4, seg=14, band="STEEL", bevel=1.2)  # QD socket
    decal(mb, -470, -330, -10, 32, 22.12, DECAL_MAIN, facing=1)
    decal(mb, 160, 250, -24, -13, 25.12, DECAL_TAG, facing=1)

    # ── grip: thumbhole pistol grip ───────────────────────────────────────────
    mb.use("grip")
    add_box(mb, (-138, -92, 0), (46, 110, 36), bevel=9, band="POLY", rot=(0, 0, -14))
    add_box(mb, (-118, -46, 0), (44, 24, 32), bevel=7, band="POLY", rot=(0, 0, -8))
    add_box(mb, (-152, -148, 0), (48, 8, 38), bevel=2.2, band="DARK", rot=(0, 0, -14))
    for gy in (-70, -94, -118):
        for sz in (1, -1):
            add_box(mb, (-138 - (gy + 92) * -0.249, gy, sz * 18.5), (24, 6, 3.0), bevel=1.4, band="DARK", rot=(0, 0, -14))
    add_cyl(mb, (-152, -154, 0), (-152, -146, 0), 5.0, seg=12, band="STEEL", bevel=1.0)

    # ── trigger: guard, trigger, magazine release ─────────────────────────────
    mb.use("trigger")
    add_box(mb, (-70, -84, 0), (78, 5, 20), bevel=2, band="STEEL")
    add_box(mb, (-31, -66, 0), (5, 34, 20), bevel=2, band="STEEL")
    add_box(mb, (-62, -68, 0), (7, 30, 7), bevel=2, band="STEEL", rot=(0, 0, 10))
    add_box(mb, (88, -44, 0), (14, 20, 30), bevel=2.4, band="STEEL")              # magazine release
    add_box(mb, (94, -56, 0), (18, 8, 12), bevel=2.0, band="ACCENT")

    # ── magazine: 10-round detachable box magazine ────────────────────────────
    mb.use("magazine")
    add_box(mb, (30, -62, 0), (96, 68, 58), bevel=5, band="STEEL")
    add_box(mb, (30, -99, 0), (102, 10, 62), bevel=3.0, band="DARK")              # base plate
    for sz in (1, -1):
        add_box(mb, (30, -70, sz * 29.6), (72, 6, 2.0), bevel=0.8, band="DARK")   # side ribs
        add_box(mb, (30, -86, sz * 29.6), (72, 6, 2.0), bevel=0.8, band="DARK")
    add_box(mb, (30, -30, 0), (92, 6, 60), bevel=2.0, band="DARK")                # top collar
    add_box(mb, (30, -20, 0), (44, 8, 28), bevel=1.6, band="STEEL")               # mag catch
    decal(mb, -10, 74, -82, -56, 29.16, DECAL_MAIN, facing=1)
    decal(mb, -112, -36, -41, -28, 20.12, DECAL_CAL, facing=1)

    # ── bolt: bolt body in the port, handle on the right, shroud cap ──────────
    mb.use("bolt")
    add_box(mb, (14, 0, 18.8), (58, 18, 3.0), bevel=0.9, band="STEEL")
    add_recess(mb, (14, 0, 20.45), (40, 5, 0.8))
    add_box(mb, (-8, 4, 20.3), (10, 8, 1.2), bevel=0.5, band="DARK")              # extractor
    add_cyl(mb, (-66, -2, 14.0), (-66, -34, 50.0), 5.6, seg=14, band="STEEL", bevel=1.2)  # bolt handle arm
    add_cyl(mb, (-66, -34, 49.0), (-66, -43, 65.0), 9.2, seg=16, band="STEEL", bevel=2.6)  # bolt knob
    add_cyl(mb, (-66, -42.0, 63.5), (-66, -45.0, 68.6), 5.4, seg=12, band="DARK", bevel=1.0)
    add_cyl(mb, (-196, -2, 0), (-190, -2, 0), 11.0, seg=18, band="STEEL", bevel=1.4)      # shroud ring

    # ── sights: back-up aperture on the rail + hooded front post ──────────────
    mb.use("sights")
    add_box(mb, (-110, 31, 0), (30, 10, 26), bevel=2, band="STEEL")               # rear clamp
    add_box(mb, (-110, 44, 0), (14, 18, 22), bevel=2.0, band="STEEL")             # rear tower
    add_cyl(mb, (-114, SIGHT_Y, 0), (-108, SIGHT_Y, 0), 9.6, seg=18, band="STEEL", bevel=1.2)
    add_cyl(mb, (-115.5, SIGHT_Y, 0), (-106.5, SIGHT_Y, 0), 4.0, seg=12, band="DARK")
    for sz in (1, -1):
        add_box(mb, (-110, SIGHT_Y, sz * 10.5), (12, 24, 4), bevel=1.2, band="STEEL")
        add_cyl(mb, (-110, 32, sz * 12.0), (-110, 32, sz * 17.0), 4.6, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (300, -4, 0), (26, 30, 30), bevel=4, band="STEEL")                # front barrel clamp
    add_cyl(mb, (300, -4, -17.0), (300, -4, 17.0), 4.0, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (300, 26, 0), (16, 42, 18), bevel=3, band="STEEL")                # front tower
    for sz in (1, -1):
        add_box(mb, (300, SIGHT_Y - 6.0, sz * 9.5), (10, 38, 4), bevel=1.2, band="STEEL")   # hood ears
    add_box(mb, (300, SIGHT_Y + 13.0, 0), (10, 4, 20), bevel=1.2, band="STEEL")   # hood bridge
    add_box(mb, (300, SIGHT_Y, 0), (4, 32, 3.2), bevel=0.8, band="DARK")          # front post
    return mb, (585.0, 0.0, 0.0), (14.0, 0.0, 20.3), SIGHT_Y
