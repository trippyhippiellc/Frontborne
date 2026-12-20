"""M4A1 (A006): flat-top receiver, quad-rail carbine handguard, A-frame front sight,
birdcage flash hider, curved STANAG magazine and a six-position telescoping stock.

Axes: X forward (muzzle +X), Y up, Z right of the shooter.  Bore axis y = 0, z = 0.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_SMALL, DECAL_TAG, MeshBuilder, add_box, add_cyl,
                        add_extrude, add_loft_x, add_rail, add_recess, add_screw, add_side_rail,
                        add_sweep_xy, add_torus, add_tube_x, decal)
from remake_parts import curved_mag, side_pins, sling_loop

M4A1_SIGHT_Y = 68.0


def build_m4a1():
    mb = MeshBuilder()
    SY = M4A1_SIGHT_Y
    BODY_W = 21.0

    # ── body: upper/lower receiver, flared magwell, controls ───────────────────
    mb.use("body")
    add_loft_x(mb, [(-118, 20.0, 0, 18.5, 20.0, 6.0),
                    (-106, 20.0, 0, 21.0, 21.0, 7.0),
                    (22, 20.0, 0, 21.0, 21.0, 7.0),
                    (110, 20.0, 0, 21.0, 21.0, 7.0),
                    (126, 20.0, 0, 18.5, 20.0, 6.0)], band="STEEL", nc=4, crease=36.0)
    # lower receiver and grip/trigger housing
    add_loft_x(mb, [(-112, -8.0, 0, 13.0, 17.5, 4.5),
                    (-98, -8.0, 0, 15.0, 18.5, 5.0),
                    (34, -8.0, 0, 15.0, 18.5, 5.0),
                    (48, -10.0, 0, 16.0, 19.5, 5.0)], band="STEEL", nc=4, crease=36.0)
    # magazine well, slightly angled sides and a flared lip
    add_loft_x(mb, [(40, -34.0, 0, 28.0, 19.5, 5.0),
                    (48, -38.0, 0, 33.0, 21.5, 6.5),
                    (108, -38.0, 0, 33.0, 21.5, 6.5),
                    (119, -35.0, 0, 29.0, 20.0, 5.0)], band="STEEL", nc=4, crease=36.0)
    add_loft_x(mb, [(43, -68.0, 0, 4.0, 22.5, 3.0),
                    (49, -70.5, 0, 5.0, 23.5, 3.5),
                    (108, -70.5, 0, 5.0, 23.5, 3.5),
                    (114, -68.0, 0, 4.0, 22.5, 3.0)], band="STEEL", nc=4, crease=34.0)
    add_box(mb, (78, -76.0, 0), (52, 2.6, 30), bevel=1.2, band="DARK", crease=26.0)
    # receiver end plate / buffer tower ring
    add_loft_x(mb, [(-140, 20.0, 0, 18.0, 18.5, 8.0),
                    (-134, 20.0, 0, 21.0, 20.0, 9.0),
                    (-120, 20.0, 0, 21.0, 20.0, 9.0),
                    (-112, 20.0, 0, 18.0, 18.5, 8.0)], band="STEEL", nc=4, crease=38.0)
    # ejection port frame and dark opening on the right
    add_loft_x(mb, [(14, 21.0, 21.0, 13.0, 2.6, 2.0),
                    (22, 21.0, 21.2, 15.0, 2.8, 2.2),
                    (84, 21.0, 21.2, 15.0, 2.8, 2.2),
                    (92, 21.0, 21.0, 13.0, 2.6, 2.0)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (53, 21.0, 23.2), (66, 20.0, 1.4), bevel=0.8, band="DARK", crease=24.0)
    # brass deflector behind the port, raked back
    add_box(mb, (0, 21.0, 23.2), (11, 16, 8.0), bevel=2.6, band="STEEL", rot=(0, 0, -22), crease=32.0)
    # forward assist on the right rear of the upper
    add_cyl(mb, (-102, 22.0, 19.5), (-102, 22.0, 30.5), 8.0, seg=16, band="STEEL", bevel=1.8)
    add_cyl(mb, (-102, 22.0, 29.5), (-102, 22.0, 35.0), 6.3, seg=14, band="DARK", bevel=1.2)
    # bolt catch on the left, mag release on the right
    add_box(mb, (10, -12.0, -19.6), (30, 8.0, 3.6), bevel=1.6, band="STEEL", crease=28.0)
    add_box(mb, (25, -10.0, -21.6), (9, 19, 4.2), bevel=1.6, band="STEEL", crease=28.0)
    add_cyl(mb, (54, -39.0, 19.5), (54, -39.0, 24.8), 7.8, seg=16, band="STEEL", bevel=1.6)
    add_cyl(mb, (54, -39.0, 23.0), (54, -39.0, 26.4), 5.8, seg=14, band="DARK", bevel=1.2)
    # takedown pins and selector pivots
    for px, py in ((98, -22), (-86, -22)):
        add_cyl(mb, (px, py, -19.2), (px, py, 19.2), 4.2, seg=14, band="STEEL", bevel=1.0)
    for sz in (1, -1):
        add_cyl(mb, (-64, -10, sz * 17.5), (-64, -10, sz * 23.0), 6.8, seg=16, band="STEEL", bevel=1.5)
        add_box(mb, (-50, -10, sz * 23.4), (30, 6.6, 4.0), bevel=1.5, band="STEEL", rot=(0, 0, -16), crease=28.0)
        add_box(mb, (-37, -15, sz * 23.8), (9, 6.8, 4.2), bevel=1.2, band="ACCENT", rot=(0, 0, -16), crease=26.0)
    side_pins(mb, (-26, 22), -35, 18.6, r=2.8, h=2.0)

    # ── rail: flat-top receiver rail, handguard top/side/bottom rails ──────────
    mb.use("rail")
    add_rail(mb, -104, 128, 43.5, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    add_rail(mb, 126, 338, 43.5, width=21.2, base_h=6.5, tooth_h=5.0, pitch=10.0, tooth_len=5.8, band="STEEL")
    add_side_rail(mb, 150, 322, z=24.0, y=7.0, width=21.2, base_h=6.0, tooth_h=4.6, pitch=9.5, tooth_len=5.4,
                  band="STEEL", side=1)
    add_side_rail(mb, 150, 322, z=-24.0, y=7.0, width=21.2, base_h=6.0, tooth_h=4.6, pitch=9.5, tooth_len=5.4,
                  band="STEEL", side=-1)
    add_loft_x(mb, [(152, -29.5, 0, 3.25, 10.6, 1.4),
                    (320, -29.5, 0, 3.25, 10.6, 1.4)], band="STEEL", nc=3, crease=28.0)
    for i in range(16):
        tx = 158.5 + i * 10.25
        add_loft_x(mb, [(tx - 2.9, -34.2, 0, 2.1, 8.2, 0.9),
                        (tx - 2.0, -34.2, 0, 2.5, 9.4, 1.0),
                        (tx + 2.0, -34.2, 0, 2.5, 9.4, 1.0),
                        (tx + 2.9, -34.2, 0, 2.1, 8.2, 0.9)], band="STEEL", nc=2, crease=28.0)

    # ── barrel: 14.5 inch barrel, gas system, birdcage flash hider ─────────────
    mb.use("barrel")
    add_tube_x(mb, [(116, 0, 0, 11.0, 11.0), (132, 0, 0, 10.2, 10.2), (350, 0, 0, 9.2, 9.2),
                    (356, 0, 0, 8.6, 8.6), (388, 0, 0, 8.4, 8.4), (394, 0, 0, 7.8, 7.8),
                    (408, 0, 0, 7.8, 7.8)], band="STEEL", seg=20, crease=70.0)
    add_tube_x(mb, [(114, 0, 0, 14.0, 14.0), (121, 0, 0, 15.0, 15.0), (130, 0, 0, 14.0, 14.0)],
               band="DARK", seg=18, crease=64.0)
    # gas tube from the gas block back into the receiver
    add_tube_x(mb, [(126, 24.0, 0, 3.2, 3.2), (140, 24.0, 0, 3.4, 3.4), (362, 24.0, 0, 3.2, 3.2)],
               band="STEEL", seg=10, crease=64.0)
    # gas block / front sight base casting
    add_loft_x(mb, [(350, 2.0, 0, 13.0, 12.5, 5.5),
                    (356, 4.0, 0, 17.0, 12.5, 6.0),
                    (384, 4.0, 0, 17.0, 12.5, 6.0),
                    (390, 1.0, 0, 13.0, 11.5, 5.0)], band="STEEL", nc=4, crease=38.0)
    # crush washer and birdcage flash hider
    add_tube_x(mb, [(406, 0, 0, 11.0, 11.0), (413, 0, 0, 11.0, 11.0)], band="DARK", seg=18, crease=62.0)
    add_tube_x(mb, [(412, 0, 0, 10.2, 10.2), (415, 0, 0, 11.4, 11.4), (420, 0, 0, 11.4, 11.4),
                    (423.5, 0, 0, 10.6, 10.6)], band="STEEL", seg=20, crease=64.0)
    for bx in (416.2, 419.0, 421.6):
        for sy in (1, -1):
            add_box(mb, (bx, sy * 8.8, 0), (2.6, 4.2, 17.0), bevel=0.8, band="DARK", crease=24.0)
        for sz in (1, -1):
            add_box(mb, (bx, 0, sz * 8.8), (2.6, 15.0, 4.2), bevel=0.8, band="DARK", crease=24.0)
    add_cyl(mb, (423.5, 0, 0), (423.7, 0, 0), 5.4, seg=16, band="DARK")
    # front sling swivel under the gas block
    sling_loop(mb, 367, -22, -15, h=17, w=13, t=3.0, band="STEEL")

    # ── handguard: octagonal free-float quad-rail tube, vent slots, caps ───────
    mb.use("handguard")
    add_loft_x(mb, [(122, 7.0, 0, 29.0, 21.0, 10.0),
                    (130, 7.0, 0, 34.0, 24.0, 15.0),
                    (170, 7.0, 0, 34.0, 24.0, 15.0),
                    (250, 7.0, 0, 34.0, 24.0, 15.0),
                    (330, 7.0, 0, 34.0, 24.0, 15.0),
                    (340, 7.0, 0, 32.0, 22.5, 13.0)], band="STEEL", nc=4, crease=38.0)
    add_loft_x(mb, [(336, 7.0, 0, 31.0, 21.5, 9.0),
                    (341, 7.0, 0, 32.5, 23.0, 10.0),
                    (348, 7.0, 0, 30.5, 21.0, 8.5)], band="STEEL", nc=4, crease=36.0)
    # barrel nut / delta ring behind the handguard
    add_tube_x(mb, [(106, 0, 0, 20.0, 20.0), (114, 0, 0, 22.0, 22.0), (124, 0, 0, 22.0, 22.0),
                    (132, 0, 0, 20.5, 20.5)], band="STEEL", seg=20, crease=64.0)
    # side and bottom cooling slots along the handguard
    for hx in (162, 190, 218, 246, 274, 302, 324):
        for sz in (1, -1):
            add_box(mb, (hx, 14.0, sz * 23.6), (18, 7.5, 2.2), bevel=1.6, band="DARK", crease=30.0)
            add_box(mb, (hx, -8.0, sz * 22.2), (12, 8.0, 2.0), bevel=1.4, band="DARK", rot=(0, 0, 0), crease=30.0)
        add_box(mb, (hx, -27.2, 0), (16, 2.2, 11.0), bevel=1.4, band="DARK", crease=28.0)
    # short accent witness strip on both sides of the front cap
    for sz in (1, -1):
        add_box(mb, (344.0, 16.0, sz * 21.8), (4.0, 6.0, 2.2), bevel=1.0, band="ACCENT", crease=26.0)

    # ── stock: buffer tube, castle nut, collapsible CAR stock, rubber butt pad ─
    mb.use("stock")
    add_tube_x(mb, [(-342, 20.0, 0, 14.8, 14.8), (-286, 20.0, 0, 14.8, 14.8),
                    (-200, 20.0, 0, 14.8, 14.8), (-146, 20.0, 0, 14.8, 14.8)], band="DARK", seg=20, crease=68.0)
    add_tube_x(mb, [(-148, 20.0, 0, 19.6, 19.6), (-140, 20.0, 0, 20.4, 20.4), (-128, 20.0, 0, 20.4, 20.4),
                    (-122, 20.0, 0, 19.0, 19.0)], band="STEEL", seg=20, crease=62.0)
    for i in range(6):
        add_box(mb, (-134, 20.0, 0), (4.0, 5.0, 41.0), bevel=0.8, band="DARK", rot=(0, i * 30.0, 0), crease=24.0)
    # CAR-15 stock body: wide butt, tapered cheek and narrow front collar
    add_loft_x(mb, [(-412, 2.0, 0, 45.0, 20.5, 10.0),
                    (-402, 3.0, 0, 47.0, 22.0, 12.0),
                    (-372, 8.0, 0, 43.0, 21.5, 12.0),
                    (-338, 13.0, 0, 35.0, 20.5, 11.0),
                    (-306, 18.0, 0, 25.0, 19.5, 9.5),
                    (-282, 20.0, 0, 17.5, 18.5, 8.0),
                    (-272, 20.0, 0, 15.0, 17.5, 7.0)], band="POLY", nc=5, crease=46.0)
    # rubber butt pad and its vertical grip ribs
    add_loft_x(mb, [(-418.4, 2.0, 0, 45.0, 22.0, 10.5),
                    (-416.0, 2.0, 0, 47.5, 23.0, 11.0),
                    (-410.0, 2.0, 0, 47.5, 23.0, 11.0),
                    (-408.0, 2.0, 0, 45.0, 22.0, 10.5)], band="RUBBER", nc=4, crease=38.0)
    for i in range(7):
        add_box(mb, (-418.7, -33.0 + i * 11.5, 0), (1.4, 5.0, 37.0), bevel=0.6, band="DARK", crease=24.0)
    # cheek riser ridge on top of the stock
    add_loft_x(mb, [(-396, 43.0, 0, 5.0, 12.0, 4.5),
                    (-386, 45.0, 0, 6.0, 14.0, 5.0),
                    (-330, 43.0, 0, 5.0, 12.0, 4.5)], band="DARK", nc=4, crease=42.0)
    # adjustment lever under the stock front, QD socket and sling loop
    add_box(mb, (-294, -11.0, 0), (46, 9.0, 16.0), bevel=2.6, band="STEEL", rot=(0, 0, -11), crease=30.0)
    add_box(mb, (-312, -16.0, 0), (15, 5.0, 12.0), bevel=1.6, band="DARK", rot=(0, 0, -11), crease=26.0)
    add_cyl(mb, (-386, 10.0, 20.8), (-386, 10.0, 26.0), 6.2, seg=14, band="STEEL", bevel=1.2)
    add_cyl(mb, (-386, 10.0, 25.0), (-386, 10.0, 27.4), 4.4, seg=12, band="DARK")
    sling_loop(mb, -396, -43, -22.0, h=18.0, w=14.0, t=3.2, band="DARK")
    for i in range(5):
        add_box(mb, (-160 - i * 20, 11.0, 0), (6.0, 2.0, 17.0), bevel=0.7, band="DARK", crease=24.0)
    # stock side slots / lightening pockets
    for sz in (1, -1):
        add_box(mb, (-360, 10.0, sz * 21.0), (34, 6.0, 2.0), bevel=1.4, band="DARK", crease=28.0)
        add_box(mb, (-326, 4.0, sz * 20.0), (22, 5.0, 2.0), bevel=1.4, band="DARK", crease=28.0)

    # ── grip: raked polymer pistol grip with stippled side panels ──────────────
    mb.use("grip")
    g_top = (-86.0, -22.0)
    g_bot = (-122.0, -136.0)
    ga = math.atan2(g_bot[1] - g_top[1], g_bot[0] - g_top[0])
    gst = []
    for i in range(7):
        t = i / 6.0
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 19.0 + 4.5 * math.sin(math.pi * t) - 2.0 * t
        hw = 14.0 + 2.5 * math.sin(math.pi * t) - 0.5 * t
        gst.append((cx, cy, ga, hd, hw, 8.0))
    add_sweep_xy(mb, gst, band="POLY", nc=4, crease=48.0)
    ex = g_bot[0] + math.cos(ga) * 12.0
    ey = g_bot[1] + math.sin(ga) * 12.0
    add_box(mb, (ex, ey, 0), (27.0, 8.5, 29.5), bevel=2.4, band="DARK",
            rot=(0, 0, math.degrees(ga) - 90.0), crease=32.0)
    add_screw(mb, (ex - 2.0, ey - 3.0, 15.0), (0, 0, 1), r=3.2, h=1.3)
    add_screw(mb, (ex - 2.0, ey - 3.0, -15.0), (0, 0, -1), r=3.2, h=1.3)
    for t in (0.20, 0.40, 0.60, 0.80):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t - 1.0
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * 16.0), (21.0, 5.0, 2.2), bevel=1.3, band="DARK",
                    rot=(0, 0, math.degrees(ga) - 90.0), crease=28.0)
    # beavertail joining the grip to the receiver tang
    add_loft_x(mb, [(-102, -20.0, 0, 7.0, 13.0, 5.0), (-86, -22.0, 0, 8.0, 14.0, 6.0),
                    (-78, -18.0, 0, 6.0, 13.0, 5.0)], band="POLY", nc=4, crease=42.0)

    # ── trigger: rounded guard, curved trigger blade, selector marks ───────────
    mb.use("trigger")
    # guard bow: bottom bar, front post and rear return to the lower receiver
    add_loft_x(mb, [(-60, -66.0, 0, 3.4, 8.4, 2.8),
                    (-52, -68.0, 0, 3.6, 8.4, 3.0),
                    (-8, -68.0, 0, 3.6, 8.4, 3.0),
                    (2, -66.0, 0, 3.4, 8.4, 2.8),
                    (7, -58.0, 0, 4.0, 8.4, 3.0)], band="STEEL", nc=3, crease=38.0)
    add_box(mb, (5.0, -43.0, 0), (6.0, 40.0, 16.5), bevel=2.4, band="STEEL", crease=32.0)
    add_box(mb, (-63.0, -47.0, 0), (6.0, 30.0, 16.5), bevel=2.4, band="STEEL", rot=(0, 0, -7), crease=32.0)
    # curved trigger blade
    trig = [(-34, -25), (-28, -26), (-27, -38), (-31, -51), (-37, -61), (-42, -61),
            (-37, -50), (-33, -38)]
    add_extrude(mb, trig, 0.0, 4.4, bevel=1.6, band="STEEL", crease=38.0)

    # ── magazine: curved 30-round STANAG magazine with ribs and floor plate ────
    mb.use("magazine")
    stations = curved_mag(mb, 78.0, -66.0, 265.0, 164.0, 29.0, 12.5, n=15, band="POLY", bevel=4.5,
                          floor_size=(66.0, 9.0, 31.0), floor_band="DARK", ribs=(3, 6, 9, 12),
                          rib_band="DARK", spine=True, curve_sign=1.0, corner=6.5, floor_thick=9.0)
    add_loft_x(mb, [(52, -66.0, 0, 7.0, 15.0, 3.5),
                    (60, -64.0, 0, 8.5, 16.0, 4.0),
                    (98, -64.0, 0, 8.5, 16.0, 4.0),
                    (106, -66.0, 0, 7.0, 15.0, 3.5)], band="STEEL", nc=3, crease=34.0)
    for i in range(2, 12):
        cx, cy, ang = stations[i]
        for sz in (1, -1):
            add_box(mb, (cx, cy, sz * 13.2), (4.0, 16.0, 2.0), bevel=0.9, band="DARK",
                    rot=(0, 0, math.degrees(ang)), crease=26.0)
    decal(mb, 56, 100, -57, -45, 21.62, DECAL_CAL, facing=1)

    # ── bolt: carrier in the port, dust cover, charging handle ─────────────────
    mb.use("bolt")
    add_loft_x(mb, [(20, 21.0, 21.0, 8.0, 3.0, 2.2),
                    (54, 21.0, 21.4, 8.0, 3.5, 2.4),
                    (86, 21.0, 21.0, 7.5, 3.0, 2.2)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (54, 23.5, 24.0), (38, 4.5, 1.4), bevel=0.9, band="DARK", crease=24.0)
    # open ejection port dust cover hinged below the port
    add_box(mb, (54, 7.0, 25.2), (66, 21, 2.2), bevel=1.2, band="STEEL", rot=(0, 0, -9), crease=28.0)
    add_cyl(mb, (21, 9.0, 22.0), (21, 9.0, 25.6), 3.0, seg=10, band="DARK")
    # charging handle at the rear of the upper, T-handle and latch
    add_cyl(mb, (-116, 39.0, 0), (-146, 39.0, 0), 4.4, seg=12, band="STEEL", bevel=1.0)
    add_box(mb, (-151, 39.0, 0), (9.0, 9.0, 55.0), bevel=2.4, band="STEEL", crease=32.0)
    add_box(mb, (-155, 39.0, -29.0), (11, 7.5, 10.0), bevel=1.8, band="DARK", crease=28.0)
    for sz in (1, -1):
        add_box(mb, (-146, 39.0, sz * 20.0), (10, 4.0, 12.0), bevel=1.2, band="DARK", crease=26.0)

    # ── sights: rear aperture on the rail, A-frame front post, both at y=68 ────
    mb.use("sights")
    # rear sight clamp and tower
    add_loft_x(mb, [(-108, 49.5, 0, 4.0, 13.5, 2.6),
                    (-100, 49.5, 0, 4.5, 14.5, 3.0),
                    (-82, 49.5, 0, 4.5, 14.5, 3.0),
                    (-76, 49.5, 0, 4.0, 13.5, 2.6)], band="STEEL", nc=3, crease=32.0)
    add_box(mb, (-92, 57.0, 0), (15, 17, 20), bevel=2.6, band="STEEL", crease=32.0)
    add_cyl(mb, (-92, 55.0, 12.0), (-92, 55.0, 21.5), 5.2, seg=14, band="STEEL", bevel=1.2)
    # aperture ring (outer steel, inner dark) centred on the sight line
    add_torus(mb, (-92, SY, 0), (1, 0, 0), 8.6, 2.3, band="STEEL", seg=22, tube_seg=8)
    add_torus(mb, (-93.0, SY, 0), (1, 0, 0), 5.9, 1.3, band="DARK", seg=20, tube_seg=6)
    for sz in (1, -1):
        add_box(mb, (-92, SY, sz * 11.5), (12, 24, 4.2), bevel=1.6, band="STEEL", crease=30.0)
        add_cyl(mb, (-86, 50.0, sz * 13.0), (-86, 50.0, sz * 17.0), 3.6, seg=10, band="STEEL")
    # A-frame front sight tower: side profile extrusion plus hooded ears and post
    aframe = [(352, 14), (390, 14), (390, 24), (382, 38), (379, 46), (370, 46), (366, 36), (352, 24)]
    add_extrude(mb, aframe, 0.0, 10.5, bevel=2.2, band="STEEL", crease=36.0)
    for sz in (1, -1):
        add_box(mb, (372.5, 65.0, sz * 9.2), (13.0, 40.0, 5.0), bevel=1.8, band="STEEL", crease=30.0)
    add_box(mb, (372.5, 86.5, 0), (13.0, 5.0, 23.4), bevel=1.8, band="STEEL", crease=28.0)
    add_box(mb, (372.5, 61.0, 0), (4.2, 24.0, 3.4), bevel=1.0, band="DARK", crease=24.0)
    add_box(mb, (374.2, SY, 0), (1.3, 3.4, 4.0), bevel=0.4, band="ACCENT", crease=20.0)
    add_cyl(mb, (366, 4.0, -11.5), (366, 4.0, 11.5), 4.0, seg=12, band="STEEL", bevel=1.0)

    # ── markings: right receiver main plate, magwell calibre, selector, left tag ─
    mb.use("body")
    decal(mb, -88, 2, 3, 34.0, BODY_W + 0.12, DECAL_MAIN, facing=1)
    decal(mb, -20, 34, -21.0, -3.0, 18.7, DECAL_SMALL, facing=1)
    decal(mb, -98, 18, 4, 25, -BODY_W - 0.12, DECAL_TAG, facing=-1)

    return mb, (423.7, 0.0, 0.0), (54.0, 21.0, 24.0), SY
