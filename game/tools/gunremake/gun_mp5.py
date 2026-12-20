"""MP5 (A004): slim stamped receiver, cocking tube, wide polymer fore-end, curved
9 mm stick magazine and retractable twin-strut stock.

Axes: X forward (muzzle +X), Y up, Z right of the shooter.  Bore axis y = 0, z = 0.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_SMALL, DECAL_TAG, MeshBuilder, add_box, add_cyl,
                        add_extrude, add_loft_x, add_rail, add_recess, add_side_rail, add_screw,
                        add_sweep_xy, add_torus, add_tube_x, decal)
from remake_parts import curved_mag, side_pins, sling_loop

MP5_SIGHT_Y = 54.0


def build_mp5():
    mb = MeshBuilder()
    SY = MP5_SIGHT_Y

    # ── body: slim stamped receiver with a rounded top, trunnions and polymer lower ─
    mb.use("body")
    add_loft_x(mb, [(-150, 4.0, 0, 23.0, 17.5, 7.5),
                    (-138, 5.0, 0, 25.0, 19.0, 9.0),
                    (-40, 5.0, 0, 26.0, 19.0, 9.0),
                    (76, 4.0, 0, 25.0, 19.0, 9.0),
                    (112, 2.0, 0, 23.0, 18.0, 8.0),
                    (122, 1.0, 0, 20.5, 17.0, 7.0)], band="STEEL", nc=5, crease=42.0)
    # stamped reinforcing ribs along the receiver shoulders
    for ry in (26.5, 19.0):
        add_loft_x(mb, [(-130, ry, 0, 2.6, 9.0, 2.2),
                        (70, ry, 0, 2.6, 9.0, 2.2)], band="STEEL", nc=3, crease=40.0)
    # rear end cap / stock mount and front trunnion
    add_loft_x(mb, [(-156, 5.0, 0, 24.0, 19.5, 8.0),
                    (-149, 5.0, 0, 25.5, 20.0, 8.5),
                    (-143, 5.0, 0, 24.0, 19.5, 8.0)], band="STEEL", nc=4, crease=36.0)
    add_loft_x(mb, [(106, 2.0, 0, 25.0, 19.5, 8.0),
                    (119, 1.0, 0, 25.0, 19.0, 8.0)], band="STEEL", nc=4, crease=36.0)
    # right-side ejection port frame and dark opening
    add_box(mb, (34, 14.0, 18.4), (66, 25.0, 2.6), bevel=1.6, band="STEEL", crease=30.0)
    add_box(mb, (34, 14.0, 19.9), (52, 17.5, 1.5), bevel=0.8, band="DARK", crease=24.0)
    # polymer trigger housing and flared magazine well
    add_loft_x(mb, [(-116, -33.0, 0, 19.0, 17.0, 7.0),
                    (-104, -37.0, 0, 21.0, 19.0, 8.5),
                    (-24, -38.0, 0, 21.0, 19.5, 8.5),
                    (14, -37.0, 0, 20.0, 19.0, 8.0),
                    (36, -33.0, 0, 18.0, 18.0, 7.0)], band="POLY", nc=5, crease=44.0)
    add_loft_x(mb, [(0, -55.0, 0, 12.0, 17.0, 5.0),
                    (10, -58.0, 0, 14.5, 20.0, 6.5),
                    (44, -58.0, 0, 14.5, 20.0, 6.5),
                    (54, -54.0, 0, 11.5, 17.5, 5.0)], band="POLY", nc=4, crease=40.0)
    add_box(mb, (27, -70.0, 0), (40, 3.0, 28), bevel=1.2, band="DARK", crease=26.0)
    # housing cross pins, receiver rivets and the curved seam
    side_pins(mb, (-128, -96, -30, 34, 88), 0.0, 18.8, r=2.8, h=1.9)
    side_pins(mb, (-94, -28, 8), -37.0, 19.5, r=3.3, h=2.1)
    for sx in (-4, 8):
        add_cyl(mb, (sx, -30.0, -20.2), (sx, -30.0, 20.2), 3.2, seg=12, band="STEEL", bevel=0.8)
    # cocking tube support block at the receiver front
    add_loft_x(mb, [(106, 27.0, 0, 14.0, 14.0, 7.0),
                    (122, 29.0, 0, 13.0, 13.0, 7.0),
                    (134, 30.0, 0, 11.5, 12.0, 6.5)], band="STEEL", nc=4, crease=40.0)

    # ── rail: clamp-on top rail, fore-end bottom rail and right-side accessory rail ─
    mb.use("rail")
    add_rail(mb, -78, 66, 32.5, width=21.2, base_h=6.0, tooth_h=4.8, pitch=9.5, tooth_len=5.4, band="STEEL")
    for cx in (-62, -18, 28, 52):
        add_screw(mb, (cx, 29.0, 9.5), (0, -1, 0), r=2.8, h=2.0, band="DARK")
    add_loft_x(mb, [(138, -42.0, 0, 3.5, 10.5, 1.8),
                    (246, -42.0, 0, 3.5, 10.5, 1.8)], band="STEEL", nc=3, crease=32.0)
    for i in range(10):
        tx = 146.0 + i * 10.4
        add_box(mb, (tx, -46.5, 0), (5.6, 4.8, 19.0), bevel=1.0, band="STEEL", crease=28.0)
    add_side_rail(mb, 146, 238, z=25.5, y=-4.0, width=17.0, base_h=5.4, tooth_h=4.2, pitch=9.2, tooth_len=5.2,
                  band="STEEL", side=1)

    # ── barrel: barrel, front sight support sleeve, 3-lug / thread protector and crown ─
    mb.use("barrel")
    add_tube_x(mb, [(116, 0, 0, 10.2, 10.2), (126, 0, 0, 9.8, 9.8), (250, 0, 0, 9.0, 9.0),
                    (330, 0, 0, 8.6, 8.6), (342, 0, 0, 8.4, 8.4)], band="STEEL", seg=20, crease=70.0)
    add_tube_x(mb, [(116, 0, 0, 12.6, 12.6), (124, 0, 0, 13.4, 13.4), (134, 0, 0, 13.4, 13.4),
                    (140, 0, 0, 11.2, 11.2)], band="STEEL", seg=20, crease=66.0)
    # cocking tube above the barrel (runs from the receiver front into the front sight tower)
    add_tube_x(mb, [(116, 30.0, 0, 10.8, 10.8), (130, 30.0, 0, 11.2, 11.2), (286, 30.0, 0, 10.8, 10.8),
                    (326, 30.0, 0, 10.2, 10.2)], band="STEEL", seg=18, crease=70.0)
    add_tube_x(mb, [(114, 30.0, 0, 12.4, 12.4), (124, 30.0, 0, 12.4, 12.4)], band="DARK", seg=18, crease=64.0)
    add_box(mb, (198, 30.0, -10.4), (142, 4.8, 1.8), bevel=1.0, band="DARK", crease=26.0)  # cocking slot (left)
    # barrel support / front trunnion under the sight tower
    add_loft_x(mb, [(280, 13.0, 0, 18.0, 13.0, 6.0),
                    (292, 20.0, 0, 26.0, 12.5, 6.0),
                    (316, 23.0, 0, 28.0, 11.5, 5.5),
                    (326, 18.0, 0, 22.0, 10.5, 5.0)], band="STEEL", nc=4, crease=42.0)
    # threaded muzzle / 3-lug protector with grooves and a dark crown
    add_tube_x(mb, [(334, 0, 0, 9.6, 9.6), (338, 0, 0, 12.2, 12.2), (344, 0, 0, 12.6, 12.6),
                    (347, 0, 0, 11.2, 11.2), (351, 0, 0, 11.6, 11.6), (356, 0, 0, 10.8, 10.8)],
               band="STEEL", seg=22, crease=66.0)
    add_cyl(mb, (356.05, 0, 0), (356.35, 0, 0), 5.4, seg=16, band="DARK")
    add_box(mb, (345.5, 0, 0), (5.0, 6.0, 26.0), bevel=1.4, band="DARK", crease=26.0)      # 3-lug cross slot

    # ── handguard: wide rounded polymer fore-end with finger grooves and front cap ──
    mb.use("handguard")
    add_loft_x(mb, [(118, -4.0, 0, 24.0, 22.0, 11.0),
                    (132, -6.0, 0, 30.0, 26.5, 15.0),
                    (180, -8.0, 0, 33.0, 29.5, 18.0),
                    (232, -6.5, 0, 30.0, 27.0, 16.0),
                    (252, -4.0, 0, 24.0, 22.5, 12.0),
                    (262, -3.0, 0, 20.0, 20.0, 10.0)], band="POLY", nc=5, crease=48.0)
    # recessed finger grooves on both sides
    for gx in (146, 168, 190, 212, 234):
        for sz in (1, -1):
            add_box(mb, (gx, -10.0, sz * 27.6), (10.0, 25.0, 3.4), bevel=2.2, band="DARK", crease=32.0)
    add_loft_x(mb, [(250, -3.0, 0, 22.5, 22.5, 8.0),
                    (257, -3.0, 0, 23.5, 23.5, 8.5),
                    (264, -3.0, 0, 22.0, 22.0, 8.0)], band="STEEL", nc=4, crease=34.0)
    add_loft_x(mb, [(114, -4.0, 0, 25.0, 23.0, 8.0),
                    (119, -4.0, 0, 26.0, 24.0, 8.5),
                    (124, -4.0, 0, 25.0, 23.0, 8.0)], band="DARK", nc=4, crease=34.0)
    # top cover strips either side of the cocking tube
    for sz in (1, -1):
        add_loft_x(mb, [(132, 20.0, sz * 9.0, 3.0, 9.0, 2.2),
                        (246, 20.0, sz * 9.0, 3.0, 9.0, 2.2)], band="POLY", nc=3, crease=38.0)

    # ── stock: retractable twin-strut stock, butt plate and rubber recoil pad ──────
    mb.use("stock")
    add_loft_x(mb, [(-324, 3.0, 0, 12.0, 21.5, 8.0),
                    (-319, 3.0, 0, 22.0, 22.0, 10.0),
                    (-313, 3.0, 0, 44.0, 21.5, 11.0),
                    (-300, 3.0, 0, 47.0, 20.5, 11.0)], band="DARK", nc=5, crease=44.0)
    add_loft_x(mb, [(-308, 3.0, 0, 45.0, 20.0, 9.0),
                    (-304, 3.0, 0, 46.0, 20.5, 9.5),
                    (-298, 3.0, 0, 45.0, 20.0, 9.0)], band="RUBBER", nc=4, crease=38.0)
    for i in range(6):
        add_box(mb, (-322.6, -30 + i * 13.0, 0), (2.0, 5.0, 34.0), bevel=0.8, band="RUBBER", crease=26.0)
    # twin side struts from the butt plate into the receiver end cap
    for sz in (1, -1):
        add_loft_x(mb, [(-313, 5.0, sz * 21.0, 8.0, 4.4, 3.0),
                        (-292, 5.0, sz * 21.0, 8.0, 4.4, 3.0),
                        (-176, 5.0, sz * 21.0, 7.2, 4.2, 3.0),
                        (-145, 5.0, sz * 21.0, 7.2, 4.2, 3.0)], band="STEEL", nc=4, crease=52.0)
        add_box(mb, (-248, 5.0, sz * 25.4), (93, 4.0, 1.8), bevel=0.8, band="DARK", crease=26.0)
    # locking latch under the left strut and the stock guide rods at the receiver
    add_loft_x(mb, [(-215, 16.0, 0, 7.0, 10.0, 3.0),
                    (-199, 19.0, 0, 9.0, 12.0, 4.0),
                    (-180, 17.0, 0, 7.0, 10.0, 3.0)], band="STEEL", nc=3, crease=34.0)
    add_cyl(mb, (-205, 16.0, -15.0), (-205, 16.0, 15.0), 4.0, seg=12, band="DARK", bevel=0.8)
    add_box(mb, (-300, 38.0, 0), (12, 14, 26), bevel=3.0, band="STEEL", crease=30.0)
    sling_loop(mb, -306, -54, -22.5, h=20.0, w=14.0, t=3.0, band="DARK")
    add_cyl(mb, (-292, 5.0, 26.5), (-292, 5.0, 32.5), 5.4, seg=14, band="STEEL", bevel=1.2)

    # ── grip: slim raked polymer pistol grip with stippled side panels ─────────────
    mb.use("grip")
    g_top = (-68.0, -44.0)
    g_bot = (-99.0, -139.0)
    ga = math.atan2(g_bot[1] - g_top[1], g_bot[0] - g_top[0])
    gst = []
    for i in range(7):
        t = i / 6.0
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 18.5 + 4.0 * math.sin(math.pi * t) - 1.0 * t
        hw = 14.2 + 1.8 * math.sin(math.pi * t) - 0.4 * t
        gst.append((cx, cy, ga, hd, hw, 8.0))
    add_sweep_xy(mb, gst, band="POLY", nc=4, crease=48.0)
    ex = g_bot[0] + math.cos(ga) * 10.0
    ey = g_bot[1] + math.sin(ga) * 10.0
    add_box(mb, (ex, ey, 0), (25.0, 8.5, 28.0), bevel=2.4, band="DARK",
            rot=(0, 0, math.degrees(ga) - 90.0), crease=32.0)
    for t in (0.28, 0.52, 0.76):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * 15.7), (17.0, 22.0, 1.8), bevel=1.0, band="DARK",
                    rot=(0, 0, math.degrees(ga) - 90.0), crease=28.0)

    # ── trigger: rounded guard loop, curved trigger blade and selector with pictograms ──
    mb.use("trigger")
    add_loft_x(mb, [(-54, -61.0, 0, 3.6, 7.8, 2.8),
                    (-46, -64.0, 0, 3.8, 7.8, 2.8),
                    (-6, -64.0, 0, 3.8, 7.8, 2.8),
                    (3, -60.0, 0, 3.6, 7.8, 2.8),
                    (7, -50.0, 0, 4.8, 7.8, 2.8),
                    (8, -40.0, 0, 6.0, 7.8, 2.8)], band="POLY", nc=3, crease=38.0)
    trig = [(-24, -39), (-18, -40), (-17, -50), (-21, -63), (-27, -72), (-32, -72),
            (-28, -61), (-24, -50)]
    add_extrude(mb, trig, 0.0, 4.2, bevel=1.5, band="STEEL", crease=38.0)
    # selector axle and lever on both sides
    for sz in (1, -1):
        add_cyl(mb, (-76, -36.0, sz * 18.6), (-76, -36.0, sz * 23.2), 6.4, seg=14, band="STEEL", bevel=1.4)
        add_box(mb, (-62, -36.0, sz * 23.8), (25.0, 6.2, 3.6), bevel=1.5, band="STEEL",
                rot=(0, 0, 14), crease=30.0)
        add_box(mb, (-51, -32.0, sz * 24.1), (8.0, 6.0, 4.0), bevel=1.2, band="ACCENT",
                rot=(0, 0, 14), crease=28.0)
        # selector pictogram marks (three small dark blocks) on the housing
        for mx, my in ((-98, -31), (-104, -40), (-94, -43)):
            add_box(mb, (mx, my, sz * 20.0), (4.8, 4.8, 1.4), bevel=1.0, band="DARK", crease=24.0)

    # ── magazine: gently curved 30-round 9 mm stick magazine ──────────────────────
    mb.use("magazine")
    stations = curved_mag(mb, 27.0, -70.0, 420.0, 186.0, 17.5, 13.0, n=14, band="STEEL", bevel=4.0,
                          floor_size=(44.0, 8.0, 31.0), floor_band="DARK", ribs=(3, 7, 10),
                          rib_band="DARK", spine=False, curve_sign=1.0, corner=5.5, floor_thick=8.0)
    # top collar tucked into the magazine well
    add_loft_x(mb, [(11, -70.0, 0, 11.0, 16.5, 4.5),
                    (18, -66.0, 0, 13.0, 17.5, 5.0),
                    (38, -66.0, 0, 13.0, 17.5, 5.0),
                    (43, -70.0, 0, 11.0, 16.5, 4.5)], band="DARK", nc=3, crease=34.0)
    # stamped reinforcing ribs and witness holes on the right side
    for i in range(2, 13):
        cx, cy, ang = stations[i]
        nx, ny = -math.sin(ang), math.cos(ang)
        for sz in (1, -1):
            add_box(mb, (cx - nx * 17.2, cy - ny * 17.2, sz * 13.5), (4.0, 18.0, 2.0), bevel=0.9,
                    band="DARK", rot=(0, 0, math.degrees(ang)), crease=26.0)
    for i in range(4, 11):
        cx, cy, ang = stations[i]
        add_box(mb, (cx, cy, 13.4), (4.6, 8.0, 1.6), bevel=1.0, band="DARK",
                rot=(0, 0, math.degrees(ang)), crease=24.0)
    decal(mb, 20, 58, -113, -104, 13.62, DECAL_CAL, facing=1)

    # ── bolt: bolt carrier in the ejection port and the left-side cocking handle ────
    mb.use("bolt")
    add_loft_x(mb, [(8, 14.0, 18.2, 9.0, 3.4, 2.4),
                    (34, 14.0, 18.6, 9.0, 3.8, 2.6),
                    (62, 14.0, 18.2, 8.5, 3.2, 2.4)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (34, 14.0, 21.6), (34, 4.2, 1.4), bevel=0.9, band="DARK", crease=26.0)
    # cocking handle on the LEFT (-Z) at the slot in the cocking tube
    add_cyl(mb, (172, 30.0, -10.0), (172, 30.0, -32.0), 5.2, seg=14, band="STEEL", bevel=1.4)
    add_cyl(mb, (172, 30.0, -30.0), (172, 30.0, -40.0), 8.2, seg=16, band="STEEL", bevel=2.6)
    add_cyl(mb, (172, 30.0, -39.0), (172, 30.0, -43.5), 5.6, seg=12, band="DARK", bevel=1.2)

    # ── sights: rotary rear drum at y=54 and hooded front ring with post at y=54 ───
    mb.use("sights")
    add_loft_x(mb, [(-104, 34.5, 0, 6.0, 12.0, 3.0),
                    (-88, 35.5, 0, 7.5, 14.0, 3.5),
                    (-72, 34.5, 0, 6.0, 12.0, 3.0)], band="STEEL", nc=3, crease=34.0)
    add_cyl(mb, (-88, 42.0, -15.5), (-88, 42.0, 15.5), 12.0, seg=22, band="STEEL", bevel=2.0)
    for sz in (1, -1):
        add_cyl(mb, (-88, 42.0, sz * 15.0), (-88, 42.0, sz * 18.5), 6.4, seg=16, band="DARK", bevel=1.2)
    # rear notch ears and the dark notch face on the centreline (crosses y=54)
    for sz in (1, -1):
        add_box(mb, (-88, 52.0, sz * 6.0), (16.0, 13.0, 4.6), bevel=1.5, band="STEEL", crease=30.0)
    add_box(mb, (-88, 52.0, 0.0), (4.0, 13.0, 4.4), bevel=0.8, band="DARK", crease=24.0)
    add_box(mb, (-88, 54.0, 0.0), (1.0, 3.8, 4.0), bevel=0.4, band="ACCENT", crease=20.0)
    # front sight tower and hooded ring (torus + supporting tower)
    add_loft_x(mb, [(296, 39.0, 0, 13.0, 10.0, 4.5),
                    (304, 42.0, 0, 17.0, 10.0, 4.5),
                    (318, 42.0, 0, 17.0, 9.5, 4.5),
                    (326, 37.0, 0, 12.0, 8.5, 4.0)], band="STEEL", nc=4, crease=40.0)
    add_torus(mb, (311, SY, 0.0), (1, 0, 0), 13.0, 1.9, band="STEEL", seg=24, tube_seg=8)
    add_loft_x(mb, [(303, 24.0, 0, 8.0, 8.0, 3.0),
                    (319, 24.0, 0, 8.0, 8.0, 3.0)], band="STEEL", nc=3, crease=36.0)
    add_box(mb, (311, 51.0, 0.0), (4.2, 30.0, 3.4), bevel=1.0, band="DARK", crease=24.0)
    add_box(mb, (312.6, 55.0, 0.0), (1.2, 4.0, 4.0), bevel=0.4, band="ACCENT", crease=20.0)
    # elevation adjustment knob on the right side of the rear drum
    add_cyl(mb, (-88, 42.0, 18.0), (-88, 42.0, 23.0), 7.0, seg=16, band="STEEL", bevel=1.5)
    add_cyl(mb, (-88, 42.0, 22.0), (-88, 42.0, 25.0), 3.6, seg=10, band="DARK", bevel=0.8)

    # ── markings on the right receiver side, mag, left receiver and selector ────────
    decal(mb, -136, -72, -23, 16, 19.12, DECAL_MAIN, facing=1)
    decal(mb, -66, -10, -29, -12, 19.12, DECAL_CAL, facing=1)
    decal(mb, -130, -78, -28, -6, 19.12, DECAL_SMALL, facing=1)
    decal(mb, -136, -76, -18, 20, -19.12, DECAL_TAG, facing=-1)

    return mb, (356.0, 0.0, 0.0), (34.0, 14.0, 21.6), SY
