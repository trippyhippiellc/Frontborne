"""AK-74 (A013): rebuilt with rounded lofts, a drop wood stock, plum curved magazine and
the distinctive AK-74 muzzle brake and front sight block.

Axes: X forward (muzzle +X), Y up, Z right of the shooter.  Bore axis y = 0, z = 0.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_SMALL, DECAL_TAG, MeshBuilder, add_box, add_cyl,
                        add_extrude, add_loft_x, add_recess, add_rail, add_screw, add_sweep_xy,
                        add_tube_x, decal)
from remake_parts import curved_mag, side_lever, side_pins, sling_loop

AK74_SIGHT_Y = 64.0


def build_ak74():
    mb = MeshBuilder()
    SY = AK74_SIGHT_Y
    BODY_W = 21.5

    # ── body: stamped receiver, domed dust cover, trunnions, mag well ───────────
    mb.use("body")
    add_loft_x(mb, [(-198, 0, 0, 21.0, 20.5, 4.5),
                    (-188, 0, 0, 22.0, 21.5, 5.0),
                    (98, 0, 0, 22.0, 21.5, 5.0),
                    (126, 0, 0, 21.0, 20.5, 4.5)], band="STEEL", nc=4, crease=34.0)
    # domed dust cover (the AK's most recognisable top line)
    add_loft_x(mb, [(-194, 17.5, 0, 12.0, 17.6, 10.0),
                    (-170, 21.0, 0, 16.5, 19.4, 13.5),
                    (-20, 22.0, 0, 17.0, 19.5, 14.0),
                    (74, 21.5, 0, 16.5, 19.3, 13.5),
                    (108, 18.0, 0, 12.5, 18.0, 10.0)], band="STEEL", nc=5, crease=42.0)
    # dust cover stiffening ribs, following the dome
    for rx, rw in ((-150, 84), (-62, 104), (28, 72)):
        add_loft_x(mb, [(rx - rw * 0.5, 34.0, 0, 2.5, 5.0, 2.0),
                        (rx, 35.0, 0, 3.0, 5.5, 2.2),
                        (rx + rw * 0.5, 34.0, 0, 2.5, 5.0, 2.0)], band="STEEL", nc=3, crease=40.0)
    # rear tang and cover latch
    add_loft_x(mb, [(-210, -2, 0, 13.0, 15.0, 4.0), (-194, -1, 0, 14.0, 16.0, 4.0)],
               band="STEEL", nc=4, crease=34.0)
    add_cyl(mb, (-193, 26, 10.0), (-193, 26, 23.5), 5.0, seg=12, band="STEEL", bevel=1.2)
    add_box(mb, (-188, 35.5, 0), (13, 8, 22), bevel=2.2, band="DARK", crease=30.0)
    # front trunnion and the barrel-nut collar that closes the receiver/handguard joint
    add_loft_x(mb, [(108, -1, 0, 23.0, 22.0, 5.0), (127, -1, 0, 23.5, 22.2, 5.0),
                    (140, -1, 0, 23.0, 22.0, 5.0), (148, -1, 0, 21.5, 21.0, 5.0)],
               band="STEEL", nc=4, crease=34.0)
    add_loft_x(mb, [(-201, -1, 0, 22.5, 21.0, 4.5), (-188, -1, 0, 22.8, 21.4, 5.0)],
               band="STEEL", nc=4, crease=34.0)
    # magazine well flare under the receiver
    add_loft_x(mb, [(48, -25.0, 0, 9.0, 19.0, 4.0),
                    (64, -27.0, 0, 11.0, 21.5, 5.0),
                    (102, -27.0, 0, 11.0, 21.5, 5.0),
                    (116, -24.0, 0, 8.5, 19.0, 4.0)], band="STEEL", nc=4, crease=34.0)
    add_box(mb, (82, -36.5, 0), (50, 3.2, 26), bevel=1.2, band="DARK", crease=28.0)
    # ejection port frame and bolt opening (right side)
    add_box(mb, (58, 14.0, 21.2), (68, 25.0, 2.4), bevel=1.4, band="STEEL", crease=30.0)
    add_box(mb, (58, 14.0, 22.6), (55, 17.5, 1.4), bevel=0.7, band="DARK", crease=24.0)
    # rivets and selector detent bumps on both sides
    side_pins(mb, (-160, -136, -104, -44, 4, 42, 92, 112), -12.5, BODY_W, r=3.0, h=2.0)
    side_pins(mb, (-84, -8, 16), -24.0, BODY_W, r=3.8, h=2.4)
    # magazine catch paddle and trigger pin bosses
    add_loft_x(mb, [(-4, -42, 0, 13.0, 6.0, 3.0), (4, -48, 0, 16.0, 6.5, 3.0),
                    (12, -42, 0, 12.0, 6.0, 3.0)], band="STEEL", nc=3, crease=34.0)
    for sx in (-58, 12):
        add_cyl(mb, (sx, -11, -BODY_W - 1.5), (sx, -11, BODY_W + 1.5), 3.6, seg=12, band="STEEL", bevel=0.9)
    # rear sight block base on the front trunnion
    add_loft_x(mb, [(114, 32.5, 0, 12.0, 15.5, 5.0),
                    (132, 33.5, 0, 13.5, 16.5, 5.5),
                    (142, 32.0, 0, 11.5, 15.0, 5.0)], band="STEEL", nc=4, crease=34.0)

    # ── rail: AK side-mounted optics dovetail (left), with clamping ribs ────────
    mb.use("rail")
    zr = -BODY_W - 1.2
    add_loft_x(mb, [(-156, 4.0, zr - 2.8, 7.0, 3.2, 1.4),
                    (-150, 4.0, zr - 2.8, 8.0, 3.2, 1.6),
                    (-52, 4.0, zr - 2.8, 8.0, 3.2, 1.6),
                    (-46, 4.0, zr - 2.8, 7.0, 3.2, 1.4)], band="STEEL", nc=3, crease=30.0)
    for sx in (-142, -122, -80, -60):
        add_box(mb, (sx, 4.0, zr - 5.7), (12, 11, 2.6), bevel=1.0, band="DARK", crease=28.0)
    add_box(mb, (-100, 12.0, zr - 4.3), (96, 3.4, 2.4), bevel=0.9, band="STEEL", crease=26.0)
    add_box(mb, (-100, -4.0, zr - 4.3), (96, 3.4, 2.4), bevel=0.9, band="STEEL", crease=26.0)

    # ── barrel: tapered barrel, gas tube, gas block, cleaning rod, muzzle brake ─
    mb.use("barrel")
    add_tube_x(mb, [(138, 0, 0, 10.2, 10.2), (146, 0, 0, 10.0, 10.0), (160, 0, 0, 9.4, 9.4),
                    (330, 0, 0, 8.8, 8.8), (420, 0, 0, 8.3, 8.3), (470, 0, 0, 8.0, 8.0)],
               band="STEEL", seg=20, crease=70.0)
    # barrel steps / shoulders
    add_tube_x(mb, [(138, 0, 0, 11.8, 11.8), (143, 0, 0, 13.0, 13.0), (150, 0, 0, 13.0, 13.0),
                    (155, 0, 0, 10.6, 10.6)], band="STEEL", seg=20, crease=66.0)
    # gas tube (sits above the barrel and runs into the gas block)
    add_tube_x(mb, [(158, 31.5, 0, 10.8, 10.8), (174, 31.5, 0, 11.2, 11.2), (336, 31.5, 0, 10.8, 10.8),
                    (390, 31.5, 0, 10.4, 10.4), (400, 31.5, 0, 9.8, 9.8)], band="STEEL", seg=18, crease=70.0)
    add_tube_x(mb, [(156, 31.5, 0, 12.6, 12.6), (165, 31.5, 0, 12.6, 12.6)], band="DARK", seg=18, crease=64.0)
    # gas block: a rounded casting that joins barrel and gas tube, with the AK gas port angle
    add_loft_x(mb, [(392, 34.0, 0, 15.0, 14.5, 8.0),
                    (399, 26.0, 0, 28.0, 14.5, 8.0),
                    (408, 14.0, 0, 28.0, 14.2, 7.0),
                    (417, 8.0, 0, 23.0, 13.5, 6.5),
                    (422, 6.0, 0, 20.0, 12.5, 6.0)], band="STEEL", nc=4, crease=44.0)
    add_tube_x(mb, [(396, 10.0, 0, 11.0, 11.0), (418, 10.0, 0, 11.0, 11.0)], band="DARK", seg=16, crease=62.0)
    # cleaning rod under the barrel
    add_tube_x(mb, [(330, -15.5, 0, 3.8, 3.8), (338, -15.5, 0, 4.4, 4.4), (466, -15.5, 0, 3.8, 3.8),
                    (472, -15.5, 0, 5.2, 5.2), (476, -15.5, 0, 5.2, 5.2)], band="STEEL", seg=10, crease=64.0)
    # AK-74 muzzle brake: collar, expansion chamber, two grooves and front crown
    add_tube_x(mb, [(470, 0, 0, 9.2, 9.2), (476, 0, 0, 11.0, 11.0), (479, 0, 0, 13.8, 13.8),
                    (489, 0, 0, 14.2, 14.2), (492, 0, 0, 12.4, 12.4), (496, 0, 0, 14.4, 14.4),
                    (505, 0, 0, 14.2, 14.2), (509, 0, 0, 13.2, 13.2), (513, 0, 0, 11.8, 11.8)],
               band="STEEL", seg=22, crease=66.0)
    add_tube_x(mb, [(474, 0, 0, 12.0, 12.0), (478, 0, 0, 13.0, 13.0)], band="DARK", seg=20, crease=62.0)
    # brake ports: dark slots cut into the top/sides and an open crown
    for bx in (484, 494, 502):
        add_box(mb, (bx, 12.6, 0), (5.0, 5.0, 14.0), bevel=1.2, band="DARK", crease=26.0)
        add_box(mb, (bx, -12.6, 0), (5.0, 5.0, 14.0), bevel=1.2, band="DARK", crease=26.0)
        for sz in (1, -1):
            add_box(mb, (bx, 0, sz * 12.8), (5.0, 12.0, 4.0), bevel=1.2, band="DARK", crease=26.0)
    add_cyl(mb, (513.1, 0, 0), (513.6, 0, 0), 5.8, seg=16, band="DARK", bevel=0.0)
    # bayonet lug and front sling loop under the gas block
    add_loft_x(mb, [(404, -23.0, 0, 6.0, 5.5, 2.0), (412, -23.0, 0, 6.0, 5.5, 2.0),
                    (415, -28.0, 0, 4.5, 5.0, 1.8)], band="STEEL", nc=3, crease=32.0)
    sling_loop(mb, 412, -38, -8, h=18.0, w=14.0, t=3.2, band="STEEL")

    # ── handguard: walnut lower handguard with palm swell, upper handguard ─────
    mb.use("handguard")
    add_loft_x(mb, [(143, -5.0, 0, 21.5, 21.0, 10.0),
                    (157, -6.0, 0, 25.0, 24.5, 14.0),
                    (220, -8.0, 0, 28.0, 26.5, 17.0),
                    (290, -8.0, 0, 27.5, 26.0, 16.5),
                    (326, -5.0, 0, 24.0, 23.5, 13.0),
                    (338, -3.0, 0, 21.0, 21.0, 10.0)], band="WOOD", nc=5, crease=46.0)
    add_loft_x(mb, [(162, 33.0, 0, 9.0, 13.0, 8.0),
                    (176, 34.0, 0, 12.0, 16.0, 11.0),
                    (260, 34.5, 0, 13.0, 16.5, 12.0),
                    (324, 33.0, 0, 11.0, 15.0, 10.0),
                    (336, 32.0, 0, 8.0, 12.0, 7.0)], band="WOOD", nc=5, crease=46.0)
    # wood finger grooves and the steel retainer bands
    for gx, gw in ((178, 10), (204, 10), (230, 10), (256, 10), (282, 10), (306, 10)):
        for sz in (1, -1):
            add_box(mb, (gx, -7.0, sz * 25.0), (gw, 28.0, 3.2), bevel=1.4, band="DARK", crease=30.0)
    add_loft_x(mb, [(142, -3.0, 0, 24.0, 22.5, 8.0), (148, -3.0, 0, 26.0, 24.0, 8.5),
                    (156, -3.0, 0, 25.0, 23.0, 8.0)], band="STEEL", nc=4, crease=34.0)
    # upper handguard retainer ring around the gas tube
    add_loft_x(mb, [(148, 32.5, 0, 13.0, 17.0, 10.0), (158, 32.5, 0, 14.0, 18.0, 10.5),
                    (164, 32.5, 0, 12.5, 16.5, 9.5)], band="STEEL", nc=4, crease=34.0)
    add_loft_x(mb, [(331, -2.0, 0, 24.0, 23.0, 8.0), (338, -2.0, 0, 25.0, 24.0, 8.5),
                    (344, -2.0, 0, 23.0, 22.0, 8.0)], band="STEEL", nc=4, crease=34.0)
    for sz in (1, -1):
        add_box(mb, (337.5, -2.0, sz * 23.7), (5.0, 5.0, 2.2), bevel=1.2, band="DARK", crease=26.0)

    # ── stock: drop walnut stock lofted, steel butt plate and trapdoor ─────────
    mb.use("stock")
    add_loft_x(mb, [(-422, -64.0, 0, 58.0, 19.0, 9.0),
                    (-409, -66.0, 0, 66.0, 20.5, 11.0),
                    (-352, -57.0, 0, 62.0, 20.5, 12.0),
                    (-292, -39.0, 0, 47.0, 18.8, 11.0),
                    (-242, -21.0, 0, 30.0, 16.8, 9.0),
                    (-204, -7.0, 0, 19.0, 15.6, 7.0),
                    (-188, -2.0, 0, 15.0, 15.0, 5.0)], band="WOOD", nc=5, crease=46.0)
    add_loft_x(mb, [(-429.4, -64.0, 0, 63.0, 20.8, 9.0),
                    (-426, -64.0, 0, 64.5, 21.2, 9.5),
                    (-422, -64.0, 0, 63.0, 20.8, 9.0)], band="STEEL", nc=4, crease=34.0)
    add_box(mb, (-428.4, -45.0, 0), (2.0, 26.0, 18.0), bevel=1.1, band="DARK", crease=26.0)
    add_box(mb, (-428.4, -99.0, 0), (2.0, 34.0, 28.0), bevel=1.1, band="DARK", crease=26.0)
    add_cyl(mb, (-428.6, -99.0, 0), (-429.3, -99.0, 0), 4.0, seg=10, band="STEEL")
    # sling swivel on the left side of the stock
    sling_loop(mb, -382, -96, -21.5, h=20.0, w=16.0, t=3.4, band="DARK")
    add_cyl(mb, (-382, -86, -19.0), (-382, -86, -23.5), 3.6, seg=10, band="STEEL")

    # ── grip: raked bakelite/wood pistol grip with palm swell and cap ──────────
    mb.use("grip")
    g_top = (-86.0, -30.0)
    g_bot = (-122.0, -137.0)
    ga = math.atan2(g_bot[1] - g_top[1], g_bot[0] - g_top[0])
    gst = []
    for i in range(7):
        t = i / 6.0
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 20.0 + 5.0 * math.sin(math.pi * t) - 2.0 * t
        hw = 14.5 + 2.5 * math.sin(math.pi * t) - 0.5 * t
        gst.append((cx, cy, ga, hd, hw, 8.5))
    add_sweep_xy(mb, gst, band="WOOD", nc=4, crease=48.0)
    ex = g_bot[0] + math.cos(ga) * 12.0
    ey = g_bot[1] + math.sin(ga) * 12.0
    add_box(mb, (ex, ey, 0), (27.0, 9.0, 29.0), bevel=2.6, band="STEEL", rot=(0, 0, math.degrees(ga) - 90.0), crease=32.0)
    add_screw(mb, (ex - 2.0, ey - 3.0, 14.8), (0, 0, 1), r=3.4, h=1.4)
    add_screw(mb, (ex - 2.0, ey - 3.0, -14.8), (0, 0, -1), r=3.4, h=1.4)
    for t in (0.24, 0.48, 0.72):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t - 1.0
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * 16.4), (20.0, 5.5, 2.4), bevel=1.4, band="DARK",
                    rot=(0, 0, math.degrees(ga) - 90.0), crease=28.0)

    # ── trigger: curved guard, curved trigger blade, AK selector lever ─────────
    mb.use("trigger")
    # guard bow: rounded bars forming a real loop under the receiver
    add_loft_x(mb, [(-78, -63.0, 0, 4.0, 8.5, 3.0),
                    (-70, -66.0, 0, 4.2, 8.5, 3.0),
                    (6, -66.0, 0, 4.2, 8.5, 3.0),
                    (18, -62.0, 0, 4.0, 8.5, 3.0),
                    (24, -52.0, 0, 6.0, 8.5, 3.0),
                    (26, -40.0, 0, 8.0, 8.5, 3.0)], band="STEEL", nc=3, crease=38.0)
    add_loft_x(mb, [(-80, -48.0, 0, 7.0, 8.0, 3.0), (-76, -58.0, 0, 5.0, 8.0, 3.0)],
               band="STEEL", nc=3, crease=36.0)
    # curved trigger blade
    trig = [(-22, -39), (-16, -40), (-15, -50), (-20, -64), (-27, -74), (-32, -74),
            (-27, -62), (-22, -50)]
    add_extrude(mb, trig, 0.0, 4.6, bevel=1.6, band="STEEL", crease=38.0)
    # selector lever on the right (large AK lever with finger tab), pivot on the left
    add_cyl(mb, (-7, -9, BODY_W - 0.5), (-7, -9, BODY_W + 4.2), 7.4, seg=16, band="STEEL", bevel=1.8)
    add_loft_x(mb, [(-9, -8.5, BODY_W + 2.8, 4.2, 2.4, 1.5),
                    (32, -6.0, BODY_W + 2.8, 4.4, 2.4, 1.5),
                    (52, 4.0, BODY_W + 2.8, 5.0, 2.4, 1.6),
                    (62, 12.0, BODY_W + 2.8, 6.5, 2.4, 1.8)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (64, 18.0, BODY_W + 2.8), (11, 16, 5.0), bevel=2.0, band="STEEL", crease=30.0)
    add_cyl(mb, (64, 18.0, BODY_W + 1.0), (64, 18.0, BODY_W + 5.2), 3.0, seg=10, band="DARK")

    # ── magazine: curved 30-round plum steel magazine with ribs and floor plate ─
    mb.use("magazine")
    stations = curved_mag(mb, 82.0, -37.0, 255.0, 184.0, 28.0, 13.0, n=15, band="POLY", bevel=4.5,
                          floor_size=(65.0, 9.0, 32.0), floor_band="DARK", ribs=(3, 6, 9, 12),
                          rib_band="DARK", spine=True, curve_sign=1.0, corner=7.5, floor_thick=9.0)
    # feed lips / top collar, tucked into the mag well
    add_loft_x(mb, [(60, -38.0, 0, 9.0, 15.5, 4.0),
                    (70, -35.0, 0, 10.5, 16.5, 4.5),
                    (98, -35.0, 0, 10.5, 16.5, 4.5),
                    (106, -38.0, 0, 9.0, 15.5, 4.0)], band="DARK", nc=3, crease=34.0)
    # reinforcing spine down the front edge (curved strip)
    for i in range(1, 12):
        cx, cy, ang = stations[i]
        nx, ny = math.cos(ang + math.pi * 0.5), math.sin(ang + math.pi * 0.5)
        add_box(mb, (cx + nx * 27.5, cy + ny * 27.5, 0.0), (5.0, 20.0, 11.0), bevel=1.4,
                band="DARK", rot=(0, 0, math.degrees(ang)), crease=28.0)
    # witness holes / stamped dimples on the right side
    for i in range(3, 11):
        cx, cy, ang = stations[i]
        add_box(mb, (cx, cy, 13.6), (5.0, 9.0, 1.8), bevel=1.2, band="DARK",
                rot=(0, 0, math.degrees(ang)), crease=24.0)
    decal(mb, 30, 110, -15, -5, 13.75, DECAL_CAL, facing=1)

    # ── bolt: bolt carrier showing in the port and the AK charging handle ──────
    mb.use("bolt")
    add_loft_x(mb, [(30, 14.0, 21.0, 9.0, 3.4, 2.4),
                    (58, 14.0, 21.4, 9.0, 3.8, 2.6),
                    (88, 14.0, 21.0, 8.5, 3.2, 2.4)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (58, 14.0, 24.3), (36, 4.5, 1.5), bevel=1.0, band="DARK", crease=26.0)
    # charging handle welded to the bolt carrier, sticking out to the right
    add_cyl(mb, (76, 14.0, 21.0), (76, 16.0, 37.0), 5.2, seg=14, band="STEEL", bevel=1.4)
    add_cyl(mb, (76, 16.0, 35.0), (76, 18.0, 46.0), 7.8, seg=16, band="STEEL", bevel=2.6)
    add_cyl(mb, (76, 18.0, 45.0), (76, 18.5, 49.0), 5.4, seg=12, band="DARK", bevel=1.2)

    # ── sights: rear notch leaf at y=64 and hooded front post at y=64 ──────────
    mb.use("sights")
    # rear sight leaf: pivot block at the rear sight block, leaf running forward/up
    add_box(mb, (132, 43.0, 0), (18, 9, 21), bevel=2.2, band="STEEL", crease=30.0)
    add_box(mb, (132, 42.0, 12.5), (10, 12, 5.5), bevel=1.6, band="STEEL", crease=28.0)
    add_cyl(mb, (132, 44.0, -13.0), (132, 44.0, 13.0), 4.2, seg=12, band="STEEL", bevel=1.0)
    # curved leaf plate from pivot (126,48) up to notch (78,64)
    leaf = [(128, 46.0), (132, 50.0), (88, 66.5), (80, 68.0), (76, 65.5), (80, 61.5), (124, 44.0)]
    add_extrude(mb, leaf, 0.0, 9.0, bevel=2.0, band="STEEL", crease=34.0)
    # sliding elevation bar on the leaf
    add_loft_x(mb, [(98, 57.0, 0, 4.5, 11.5, 2.0), (108, 54.5, 0, 4.5, 11.5, 2.0)],
               band="STEEL", nc=3, crease=32.0)
    for sz in (1, -1):
        add_box(mb, (82, 66.0, sz * 7.0), (11, 12, 4.6), bevel=1.6, band="STEEL", crease=30.0)
    # dark notch face on the centreline spans y=64 (rear sight reference)
    add_box(mb, (81.0, 63.0, 0.0), (3.0, 12.0, 5.0), bevel=0.8, band="DARK", crease=24.0)
    # front sight base and tower
    add_loft_x(mb, [(440, 6.0, 0, 12.0, 12.0, 5.0),
                    (449, 12.0, 0, 22.0, 12.0, 5.5),
                    (458, 26.0, 0, 30.0, 10.5, 5.0),
                    (466, 45.0, 0, 15.0, 10.0, 4.5),
                    (470, 43.0, 0, 13.0, 9.5, 4.0)], band="STEEL", nc=4, crease=40.0)
    add_cyl(mb, (455, 8.0, -12.5), (455, 8.0, 12.5), 4.2, seg=12, band="STEEL", bevel=1.0)
    # hooded front post: two ears and a bridge, with the post on the bore centreline
    for sz in (1, -1):
        add_box(mb, (462, 56.0, sz * 9.0), (12, 30, 4.6), bevel=1.8, band="STEEL", crease=30.0)
    add_box(mb, (462, 71.5, 0), (12, 4.6, 22.0), bevel=1.6, band="STEEL", crease=28.0)
    add_box(mb, (462, 56.0, 0), (5.0, 32.0, 3.6), bevel=1.0, band="DARK", crease=24.0)
    add_box(mb, (464.5, 64.0, 0), (1.2, 4.0, 4.0), bevel=0.4, band="ACCENT", crease=20.0)
    add_box(mb, (457.5, 37.0, 0), (9.0, 10.0, 20.0), bevel=2.0, band="STEEL", crease=28.0)

    # ── markings on the right side (receiver main plate, calibre, selector) ────
    decal(mb, -188, -68, -20, 22, BODY_W + 0.12, DECAL_MAIN, facing=1)
    decal(mb, 28, 102, -21, -8, BODY_W + 0.12, DECAL_CAL, facing=1)
    decal(mb, -64, -18, -20, 10, BODY_W + 0.12, DECAL_SMALL, facing=1)
    decal(mb, -184, -84, -12, 24, -BODY_W - 0.12, DECAL_TAG, facing=-1)

    return mb, (513.0, 0.0, 0.0), (58.0, 14.0, 23.4), SY
