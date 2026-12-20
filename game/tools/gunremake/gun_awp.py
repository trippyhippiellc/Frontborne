"""AWP (B301): rebuilt with an olive thumbhole chassis, long heavy fluted barrel,
bolt action, detachable box magazine, top rail and a large scope with glass lenses.

Axes: X forward (muzzle +X), Y up, Z right of the shooter.  Bore axis y = 0, z = 0.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_SMALL, DECAL_TAG, MeshBuilder, add_box, add_cyl,
                        add_ellipsoid, add_extrude, add_loft_x, add_rail, add_recess, add_screw,
                        add_sweep_xy, add_torus, add_tube_x, decal)
from remake_parts import side_lever, side_pins, sling_loop, sling_ring

AWP_SIGHT_Y = 62.0


def build_awp():
    mb = MeshBuilder()
    SY = AWP_SIGHT_Y

    # ── body: round action, bedding block, shroud, recoil lug, ejection port ───
    mb.use("body")
    add_tube_x(mb, [(-190, -1.5, 0, 16.0, 16.0), (-176, -1.5, 0, 17.4, 17.4), (-80, -1.5, 0, 17.4, 17.4),
                    (80, -1.5, 0, 17.4, 17.4), (138, -1.5, 0, 17.4, 17.4), (154, -1.5, 0, 16.0, 16.0)],
               band="STEEL", seg=24, crease=70.0)
    # bedding block / lower action flat, runs into the fore-end and trigger housing
    add_loft_x(mb, [(-188, -18.0, 0, 9.0, 18.0, 4.0),
                    (-176, -19.0, 0, 11.0, 20.5, 5.0),
                    (120, -19.0, 0, 11.0, 20.5, 5.0),
                    (158, -17.5, 0, 9.5, 18.5, 4.5)], band="STEEL", nc=4, crease=34.0)
    # bolt shroud and cocking indicator at the rear of the action
    add_tube_x(mb, [(-218, -1.5, 0, 11.5, 11.5), (-214, -1.5, 0, 14.6, 14.6), (-198, -1.5, 0, 15.4, 15.4),
                    (-188, -1.5, 0, 14.4, 14.4)], band="DARK", seg=22, crease=68.0)
    add_tube_x(mb, [(-225, -1.5, 0, 6.2, 6.2), (-220, -1.5, 0, 7.4, 7.4), (-216, -1.5, 0, 6.0, 6.0)],
               band="ACCENT", seg=14, crease=64.0)
    # recoil lug and barrel clamp collar
    add_loft_x(mb, [(146, -9.0, 0, 22.0, 16.0, 5.0), (154, -9.0, 0, 25.0, 18.0, 6.0),
                    (165, -9.0, 0, 25.0, 18.0, 6.0), (172, -8.0, 0, 21.0, 15.5, 5.0)], band="STEEL", nc=4, crease=36.0)
    # ejection port on the right side of the action, with dark opening
    add_box(mb, (10, 1.0, 16.2), (86, 25, 3.0), bevel=1.4, band="STEEL", crease=30.0)
    add_box(mb, (10, 1.0, 17.7), (70, 16, 1.6), bevel=0.8, band="DARK", crease=24.0)
    # action screws
    for cx in (-130, -60, 30, 110):
        add_screw(mb, (cx, -30.0, 0), (0, -1, 0), r=4.2, h=2.6)
    # lower magazine housing / trigger housing
    add_loft_x(mb, [(-190, -35.0, 0, 15.0, 19.0, 6.0),
                    (-172, -38.0, 0, 17.0, 21.0, 7.0),
                    (-40, -38.0, 0, 17.0, 21.0, 7.0),
                    (-10, -34.0, 0, 13.0, 19.0, 5.5)], band="POLY", nc=4, crease=40.0)
    side_pins(mb, (-155, -112, 40, 112), -15.0, 17.8, r=3.0, h=2.2)

    # ── rail: flat-top Picatinny on the action, level for the scope rings ───────
    mb.use("rail")
    add_rail(mb, -176, 148, 23.0, width=21.2, base_h=7.0, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    for cx in (-150, -90, -20, 50, 118):
        add_screw(mb, (cx, 19.0, 10.6), (0, -1, 0), r=2.8, h=2.2)
    # short accessory rail under the fore-end
    add_rail(mb, 172, 276, -39.5, width=19.0, base_h=5.5, tooth_h=4.4, pitch=9.5, tooth_len=5.4, band="STEEL")

    # ── barrel: heavy free-floating barrel, flutes, muzzle brake and crown ─────
    mb.use("barrel")
    add_tube_x(mb, [(166, 0, 0, 14.0, 14.0), (182, 0, 0, 15.8, 15.8), (210, 0, 0, 15.4, 15.4),
                    (300, 0, 0, 14.2, 14.2), (430, 0, 0, 12.8, 12.8), (552, 0, 0, 11.6, 11.6)],
               band="STEEL", seg=24, crease=70.0)
    # shallow flutes: dark recessed strips along the heavy barrel between x=240 and 480
    for i in range(6):
        ang = i * math.pi / 3.0 + math.pi / 6.0
        zoff, yoff = math.cos(ang), math.sin(ang)
        for x0, x1 in ((250, 350), (366, 470)):
            add_tube_x(mb, [(x0, yoff * 13.8, zoff * 13.8, 0.9, 0.9),
                            ((x0 + x1) * 0.5, yoff * 13.3, zoff * 13.3, 1.5, 1.5),
                            (x1, yoff * 13.8, zoff * 13.8, 0.9, 0.9)], band="DARK", seg=6, crease=60.0)
    # muzzle brake: collar, expansion chamber, ports, crown
    add_tube_x(mb, [(548, 0, 0, 12.2, 12.2), (557, 0, 0, 15.4, 15.4), (566, 0, 0, 16.0, 16.0),
                    (575, 0, 0, 13.4, 13.4), (581, 0, 0, 16.0, 16.0), (592, 0, 0, 15.8, 15.8),
                    (597, 0, 0, 14.6, 14.6), (600, 0, 0, 12.4, 12.4)], band="STEEL", seg=24, crease=66.0)
    add_tube_x(mb, [(552, 0, 0, 13.0, 13.0), (558, 0, 0, 14.2, 14.2)], band="DARK", seg=20, crease=62.0)
    for bx in (571, 586):
        add_box(mb, (bx, 14.2, 0), (6.0, 5.5, 16.0), bevel=1.4, band="DARK", crease=26.0)
        add_box(mb, (bx, -14.2, 0), (6.0, 5.5, 16.0), bevel=1.4, band="DARK", crease=26.0)
        for sz in (1, -1):
            add_box(mb, (bx, 0, sz * 14.4), (6.0, 14.0, 4.4), bevel=1.4, band="DARK", crease=26.0)
    add_cyl(mb, (600.1, 0, 0), (600.6, 0, 0), 6.0, seg=16, band="DARK")

    # ── handguard / fore-end: olive stock fore-end around the barrel ───────────
    mb.use("handguard")
    add_loft_x(mb, [(158, -15.0, 0, 21.0, 21.0, 11.0),
                    (174, -18.0, 0, 26.0, 25.0, 14.0),
                    (218, -18.0, 0, 27.0, 25.5, 15.0),
                    (266, -17.0, 0, 25.0, 24.0, 13.5),
                    (296, -14.0, 0, 21.0, 22.0, 11.0),
                    (308, -12.0, 0, 18.0, 20.0, 9.0)], band="POLY", nc=5, crease=46.0)
    # steel front tip and barrel channel
    add_loft_x(mb, [(304, -12.0, 0, 17.5, 19.5, 8.0), (310, -12.0, 0, 18.0, 20.0, 8.5),
                    (316, -11.0, 0, 16.0, 18.0, 7.5)], band="STEEL", nc=4, crease=36.0)
    for gx in (180, 198, 216, 234, 252, 270):
        for sz in (1, -1):
            add_box(mb, (gx, -18.0, sz * 24.4), (9.0, 26.0, 3.0), bevel=1.4, band="DARK", crease=30.0)
    # sling stud under the fore-end
    add_cyl(mb, (248, -45.0, 0), (248, -54.0, 0), 4.6, seg=12, band="STEEL", bevel=1.0)
    sling_ring(mb, 248, -58.0, 0, radius=10.0, tube=2.4, band="DARK", axis=(0, 0, 1))

    # ── stock: olive thumbhole chassis, cheek rest, spacers, rubber recoil pad ──
    mb.use("stock")
    # upper beam from butt to receiver (top of the thumbhole)
    add_loft_x(mb, [(-552, 3.0, 0, 24.0, 20.0, 9.0),
                    (-500, 7.0, 0, 25.0, 20.5, 10.0),
                    (-400, 8.0, 0, 26.0, 20.5, 10.0),
                    (-280, 7.0, 0, 25.0, 20.0, 9.5),
                    (-200, 5.0, 0, 24.0, 19.5, 9.0),
                    (-150, 3.0, 0, 24.0, 19.0, 8.5)], band="POLY", nc=5, crease=46.0)
    # lower beam from butt to the pistol grip (bottom of the thumbhole)
    add_loft_x(mb, [(-552, -71.0, 0, 27.0, 20.0, 10.0),
                    (-500, -73.0, 0, 28.0, 20.5, 11.0),
                    (-410, -68.0, 0, 26.0, 20.0, 10.0),
                    (-320, -59.0, 0, 23.0, 18.5, 9.0),
                    (-250, -49.0, 0, 18.0, 17.0, 8.0),
                    (-204, -36.0, 0, 14.0, 16.0, 7.0)], band="POLY", nc=5, crease=46.0)
    # rear vertical butt pillar joins both beams, leaving a deep thumbhole open
    add_loft_x(mb, [(-556, -32.0, 0, 69.0, 20.5, 11.0),
                    (-540, -32.0, 0, 71.0, 21.0, 12.0),
                    (-516, -32.0, 0, 71.0, 21.0, 12.0)], band="POLY", nc=5, crease=46.0)
    # cheek rest (rubber-topped), sits on the upper beam
    add_loft_x(mb, [(-486, 31.0, 0, 9.0, 18.0, 6.0),
                    (-472, 35.0, 0, 12.0, 19.5, 8.0),
                    (-360, 36.0, 0, 12.5, 20.0, 8.5),
                    (-336, 33.0, 0, 10.0, 18.5, 7.0)], band="RUBBER", nc=4, crease=46.0)
    for cx in (-452, -420, -388, -356):
        add_box(mb, (cx, 47.0, 0), (20, 3.0, 26), bevel=1.2, band="DARK", crease=26.0)
    # butt spacers and rubber recoil pad
    add_loft_x(mb, [(-558, -32.0, 0, 73.0, 21.0, 10.0), (-553, -32.0, 0, 74.0, 21.5, 10.5)],
               band="STEEL", nc=4, crease=36.0)
    add_loft_x(mb, [(-570, -32.0, 0, 71.0, 20.0, 9.5),
                    (-566, -32.0, 0, 75.0, 21.5, 11.0),
                    (-558, -32.0, 0, 75.0, 21.5, 11.0)], band="RUBBER", nc=4, crease=46.0)
    for i in range(8):
        add_box(mb, (-568.8, -88.0 + i * 16.0, 0), (2.4, 5.0, 34.0), bevel=0.8, band="DARK", crease=24.0)
    # side sling loop and QD socket on the stock
    sling_loop(mb, -505, -88, -21.5, h=21.0, w=17.0, t=3.4, band="DARK")
    add_cyl(mb, (-372, -16, 20.0), (-372, -16, 24.5), 5.4, seg=14, band="STEEL", bevel=1.2)
    # flat marking plate on the lower beam side and a small safety plate
    add_box(mb, (-410, -66.0, 20.2), (166, 44, 1.6), bevel=1.0, band="DARK", crease=28.0)
    decal(mb, -486, -334, -86, -46, 21.15, DECAL_MAIN, facing=1)
    decal(mb, -264, -214, -52, -32, 21.15, DECAL_SMALL, facing=1)

    # ── grip: raked thumbhole pistol grip with palm swell and base cap ──────────
    mb.use("grip")
    g_top = (-184.0, -34.0)
    g_bot = (-224.0, -166.0)
    ga = math.atan2(g_bot[1] - g_top[1], g_bot[0] - g_top[0])
    gst = []
    for i in range(7):
        t = i / 6.0
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 23.0 + 5.0 * math.sin(math.pi * t) - 2.0 * t
        hw = 15.5 + 2.0 * math.sin(math.pi * t) - 0.5 * t
        gst.append((cx, cy, ga, hd, hw, 9.0))
    add_sweep_xy(mb, gst, band="POLY", nc=4, crease=48.0)
    ex = g_bot[0] + math.cos(ga) * 13.0
    ey = g_bot[1] + math.sin(ga) * 13.0
    add_box(mb, (ex, ey, 0), (28, 9, 31), bevel=2.6, band="DARK",
            rot=(0, 0, math.degrees(ga) - 90.0), crease=32.0)
    for t in (0.26, 0.52, 0.78):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t - 1.0
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * 16.6), (22.0, 5.5, 2.4), bevel=1.4, band="DARK",
                    rot=(0, 0, math.degrees(ga) - 90.0), crease=28.0)

    # ── trigger: rounded guard loop, curved trigger blade, safety lever ─────────
    mb.use("trigger")
    add_loft_x(mb, [(-150, -64.0, 0, 4.0, 8.5, 3.0),
                    (-142, -68.0, 0, 4.2, 8.5, 3.0),
                    (-88, -68.0, 0, 4.2, 8.5, 3.0),
                    (-76, -64.0, 0, 4.0, 8.5, 3.0),
                    (-70, -53.0, 0, 6.0, 8.5, 3.0),
                    (-68, -40.0, 0, 9.0, 8.5, 3.0)], band="STEEL", nc=3, crease=38.0)
    add_loft_x(mb, [(-154, -50.0, 0, 8.0, 8.0, 3.0), (-150, -60.0, 0, 5.0, 8.0, 3.0)],
               band="STEEL", nc=3, crease=36.0)
    trig = [(-130, -38), (-124, -39), (-123, -49), (-128, -63), (-135, -73), (-140, -73),
            (-135, -61), (-130, -49)]
    add_extrude(mb, trig, 0.0, 4.6, bevel=1.6, band="STEEL", crease=38.0)
    # safety lever on the right side of the trigger housing, with a small red accent
    add_cyl(mb, (-168, -31, 18.0), (-168, -31, 23.8), 6.6, seg=16, band="STEEL", bevel=1.6)
    side_lever(mb, -154, -27, 23.0, 30, 8, angle=-22, band="STEEL", thick=4.0)
    add_box(mb, (-140, -32, 25.2), (10, 8, 4.2), bevel=1.2, band="ACCENT", rot=(0, 0, -22), crease=26.0)

    # ── magazine: 5-round detachable steel box with base plate and ribs ─────────
    mb.use("magazine")
    add_loft_x(mb, [(6, -57.0, 0, 28.0, 25.0, 6.0),
                    (16, -58.0, 0, 30.0, 26.0, 7.0),
                    (74, -58.0, 0, 30.0, 26.0, 7.0),
                    (86, -56.0, 0, 27.0, 24.5, 6.0)], band="STEEL", nc=4, crease=40.0)
    add_loft_x(mb, [(4, -88.0, 0, 6.0, 28.0, 4.0),
                    (10, -90.0, 0, 7.0, 29.0, 4.5),
                    (80, -90.0, 0, 7.0, 29.0, 4.5),
                    (88, -88.0, 0, 6.0, 27.0, 4.0)], band="DARK", nc=4, crease=36.0)
    for sz in (1, -1):
        add_box(mb, (46, -68.0, sz * 26.3), (62, 5.0, 2.2), bevel=1.0, band="DARK", crease=28.0)
        add_box(mb, (46, -82.0, sz * 26.3), (62, 4.0, 2.0), bevel=0.9, band="DARK", crease=28.0)
    add_box(mb, (42, -29.0, 0), (44, 8, 30), bevel=2.0, band="STEEL", crease=30.0)   # top collar
    add_box(mb, (86, -38.0, 20.0), (14, 18, 8), bevel=2.0, band="ACCENT", crease=28.0)  # mag release
    decal(mb, 12, 82, -84, -47, 26.15, DECAL_CAL, facing=1)
    decal(mb, 12, 82, -46, -32, 26.15, DECAL_TAG, facing=1)

    # ── bolt: bolt body, extractor, right-side handle with round knob, shroud ring
    mb.use("bolt")
    add_loft_x(mb, [(-46, 1.0, 15.8, 10.0, 3.6, 2.8),
                    (0, 1.0, 16.2, 10.0, 3.8, 2.8),
                    (46, 1.0, 15.8, 9.5, 3.4, 2.6)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (10, 1.0, 19.9), (40, 5.0, 1.5), bevel=1.0, band="DARK", crease=26.0)
    # bolt handle: arm sweeps from the action down/back/out to the right, with a round knob
    add_tube_x(mb, [(-92, -2.0, 14.0, 5.2, 5.2), (-100, -8.0, 27.0, 5.0, 5.0),
                    (-110, -18.0, 41.0, 4.8, 4.8), (-118, -27.0, 51.0, 4.8, 4.8)],
               band="STEEL", seg=14, crease=66.0)
    add_ellipsoid(mb, (-128, -36.0, 56.0), 13.0, 12.0, 12.0, band="DARK", seg=18, rings=9, crease=78.0)
    add_ellipsoid(mb, (-128, -36.0, 55.0), 7.5, 12.6, 12.6, band="STEEL", seg=16, rings=8, crease=78.0)
    add_tube_x(mb, [(-202, -1.5, 0, 15.0, 15.0), (-196, -1.5, 0, 15.8, 15.8),
                    (-190, -1.5, 0, 15.2, 15.2)], band="STEEL", seg=20, crease=64.0)

    # ── sights: large scope on rings at y=62 (glass lenses), plus backup irons ──
    mb.use("sights")
    # scope main tube and mounts on the rail
    add_tube_x(mb, [(-142, SY, 0, 15.8, 15.8), (-140, SY, 0, 16.2, 16.2), (162, SY, 0, 16.2, 16.2),
                    (166, SY, 0, 15.6, 15.6)], band="DARK", seg=24, crease=70.0)
    # scope rings: clamp around the tube and a base that reaches the rail at y=26..35
    for rx in (-76, 76):
        add_torus(mb, (rx, SY, 0), (1, 0, 0), 17.6, 4.8, band="STEEL", seg=22, tube_seg=8)
        add_box(mb, (rx, 43.0, 0), (15.0, 22.0, 23.0), bevel=2.4, band="STEEL", crease=30.0)
        add_box(mb, (rx, 33.0, 0), (21.0, 7.0, 27.0), bevel=2.0, band="DARK", crease=28.0)
        for sz in (1, -1):
            add_cyl(mb, (rx, 32.5, sz * 12.5), (rx, 32.5, sz * 17.0), 4.2, seg=12, band="STEEL", bevel=1.0)
    # elevation and windage turrets at the middle of the scope
    add_tube_x(mb, [(0, SY, 0, 17.2, 17.2), (18, SY, 0, 17.2, 17.2)], band="STEEL", seg=20, crease=62.0)
    add_cyl(mb, (9, SY + 13.0, 0), (9, SY + 29.0, 0), 9.6, seg=18, band="DARK", bevel=2.0)
    add_cyl(mb, (9, SY + 27.0, 0), (9, SY + 32.0, 0), 7.2, seg=16, band="STEEL", bevel=1.4)
    add_cyl(mb, (9, SY, 13.0), (9, SY, 27.0), 9.0, seg=18, band="DARK", bevel=2.0)
    add_cyl(mb, (9, SY, 25.0), (9, SY, 30.0), 6.6, seg=16, band="STEEL", bevel=1.4)
    # objective bell at the front, with hood and a dark glass lens
    add_tube_x(mb, [(160, SY, 0, 16.0, 16.0), (174, SY, 0, 19.0, 19.0), (190, SY, 0, 24.5, 24.5),
                    (214, SY, 0, 29.0, 29.0), (252, SY, 0, 29.0, 29.0), (260, SY, 0, 27.8, 27.8),
                    (264, SY, 0, 26.4, 26.4)], band="DARK", seg=28, crease=70.0)
    add_tube_x(mb, [(250, SY, 0, 29.4, 29.4), (263, SY, 0, 29.4, 29.4), (265, SY, 0, 28.0, 28.0),
                    (266, SY, 0, 26.8, 26.8)], band="STEEL", seg=28, crease=66.0)
    # front glass: thin lens just inside the objective hood
    add_tube_x(mb, [(266.2, SY, 0, 25.0, 25.0), (266.8, SY, 0, 25.0, 25.0), (267.4, SY, 0, 25.0, 25.0)],
               band="GLASS", seg=28, crease=60.0)
    # ocular bell at the rear, eyepiece ring and rear glass
    add_tube_x(mb, [(-234, SY, 0, 20.5, 20.5), (-230, SY, 0, 23.6, 23.6), (-216, SY, 0, 24.0, 24.0),
                    (-198, SY, 0, 21.0, 21.0), (-180, SY, 0, 18.0, 18.0), (-150, SY, 0, 16.0, 16.0)],
               band="DARK", seg=26, crease=70.0)
    add_tube_x(mb, [(-237, SY, 0, 20.2, 20.2), (-234, SY, 0, 21.8, 21.8), (-229, SY, 0, 21.8, 21.8),
                    (-227, SY, 0, 20.0, 20.0)], band="STEEL", seg=24, crease=66.0)
    add_tube_x(mb, [(-238.8, SY, 0, 19.0, 19.0), (-238.2, SY, 0, 19.0, 19.0), (-237.6, SY, 0, 19.0, 19.0)],
               band="GLASS", seg=26, crease=60.0)
    # scope ring throws / brand band
    add_tube_x(mb, [(198, SY, 0, 29.1, 29.1), (206, SY, 0, 29.1, 29.1)], band="STEEL", seg=26, crease=62.0)
    add_tube_x(mb, [(-204, SY, 0, 21.2, 21.2), (-198, SY, 0, 21.8, 21.8)], band="STEEL", seg=24, crease=62.0)
    # back-up iron sights: front hooded post on the barrel band, rear small aperture on the action
    add_loft_x(mb, [(312, 8.0, 0, 15.0, 13.0, 5.0), (320, 13.0, 0, 23.0, 12.5, 5.0),
                    (328, 26.0, 0, 25.0, 11.0, 4.5), (334, 43.0, 0, 16.0, 10.0, 4.0),
                    (338, 42.0, 0, 13.0, 9.0, 3.5)], band="STEEL", nc=4, crease=40.0)
    for sz in (1, -1):
        add_box(mb, (332, 54.0, sz * 8.5), (11.0, 22.0, 4.2), bevel=1.6, band="STEEL", crease=30.0)
    add_box(mb, (332, 66.5, 0), (11.0, 4.4, 21.0), bevel=1.5, band="STEEL", crease=28.0)
    add_box(mb, (332, 53.0, 0), (4.8, 30.0, 3.4), bevel=1.0, band="DARK", crease=24.0)
    add_box(mb, (334.0, SY, 0), (1.2, 4.0, 4.0), bevel=0.4, band="ACCENT", crease=20.0)
    add_cyl(mb, (321, 12.0, -13.5), (321, 12.0, 13.5), 4.0, seg=12, band="STEEL", bevel=1.0)
    # rear backup sight base on the action rear, with aperture ears at the sight line
    add_box(mb, (-172, 44.0, 0), (18, 18, 22), bevel=2.2, band="STEEL", crease=30.0)
    for sz in (1, -1):
        add_box(mb, (-172, SY, sz * 7.5), (11, 16, 4.0), bevel=1.4, band="STEEL", crease=28.0)
    add_box(mb, (-172, SY, 0), (3.0, 13.0, 5.0), bevel=0.8, band="DARK", crease=24.0)

    # ── markings: receiver tag, calibre on magazine, small plate already on stock ─
    # receiver right side: flat dark plate under the ejection port
    add_box(mb, (-108, -12.0, 21.3), (120, 18, 1.8), bevel=1.0, band="DARK", crease=28.0)
    decal(mb, -166, -50, -20, -4, 22.25, DECAL_TAG, facing=1)
    decal(mb, -166, -50, -35, -22, 22.25, DECAL_CAL, facing=1)

    return mb, (600.0, 0.0, 0.0), (10.0, 1.0, 17.8), SY
