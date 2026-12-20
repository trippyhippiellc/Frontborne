"""Remington M870 (A022): rounded steel receiver, ventilated-rib barrel, under-barrel
tube magazine, ribbed walnut corncob fore-end and walnut stock with a rubber recoil pad.

Axes: X forward (muzzle +X), Y up, Z right of the shooter.  Bore axis y = 0, z = 0.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_SMALL, DECAL_TAG, MeshBuilder, add_box, add_cyl,
                        add_extrude, add_loft_x, add_rail, add_sweep_xy, add_torus, add_tube_x, decal)
from remake_parts import side_pins, sling_loop

M870_SIGHT_Y = 48.0


def build_m870():
    mb = MeshBuilder()
    SY = M870_SIGHT_Y
    BODY_W = 21.5

    # ── body: rounded receiver, trigger plate, ejection/loading ports, safety ───
    mb.use("body")
    add_loft_x(mb, [(-180, 2.0, 0, 25.0, 19.5, 10.0),
                    (-158, 4.0, 0, 30.0, 21.0, 14.0),
                    (-40, 5.0, 0, 31.0, 21.5, 16.0),
                    (40, 5.0, 0, 31.0, 21.5, 16.0),
                    (88, 4.0, 0, 29.5, 21.2, 14.5),
                    (106, 2.0, 0, 25.0, 20.0, 10.5)], band="STEEL", nc=5, crease=42.0)
    # trigger plate under the receiver
    add_loft_x(mb, [(-160, -26.0, 0, 4.5, 15.0, 3.0),
                    (-132, -29.5, 0, 6.5, 18.5, 4.0),
                    (-20, -30.0, 0, 6.5, 19.8, 4.2),
                    (58, -29.0, 0, 5.5, 18.5, 4.0),
                    (84, -25.0, 0, 4.0, 16.0, 3.0)], band="STEEL", nc=4, crease=36.0)
    # ejection port surround and dark mouth on the right side
    add_box(mb, (36, 10.0, BODY_W - 0.2), (74, 28.0, 2.4), bevel=1.6, band="STEEL", crease=30.0)
    add_box(mb, (36, 10.0, BODY_W + 1.1), (58, 20.5, 1.4), bevel=0.8, band="DARK", crease=24.0)
    # loading port underneath with a rounded shell lifter
    add_box(mb, (-2, -29.7, 0), (74, 3.2, 22.0), bevel=1.2, band="DARK", crease=26.0)
    add_loft_x(mb, [(-12, -31.5, 0, 3.8, 11.0, 2.4),
                    (8, -33.5, 0, 4.4, 12.0, 2.8),
                    (24, -35.5, 0, 4.0, 11.5, 2.6),
                    (34, -34.0, 0, 3.0, 9.5, 2.2)], band="STEEL", nc=3, crease=36.0)
    # bolt / action release on the left, cross-bolt safety through the trigger plate
    add_box(mb, (-22, -18.0, -BODY_W - 0.5), (34, 10.0, 4.0), bevel=1.6, band="STEEL", crease=28.0)
    add_box(mb, (-32, -18.0, -BODY_W - 2.2), (12, 14.0, 3.2), bevel=1.4, band="STEEL", crease=26.0)
    add_cyl(mb, (-146, -21.0, -BODY_W - 3.0), (-146, -21.0, BODY_W + 3.0), 5.4, seg=14,
            band="STEEL", bevel=1.0)
    add_cyl(mb, (-146, -21.0, -BODY_W - 4.6), (-146, -21.0, -BODY_W - 2.0), 7.2, seg=14,
            band="ACCENT", bevel=1.0)
    add_cyl(mb, (-146, -21.0, BODY_W + 2.0), (-146, -21.0, BODY_W + 4.8), 6.6, seg=14,
            band="STEEL", bevel=1.0)
    # rear stock socket collar and front barrel seat
    add_loft_x(mb, [(-184, 1.0, 0, 25.0, 19.0, 8.0), (-178, 1.0, 0, 26.0, 19.5, 8.5),
                    (-172, 1.0, 0, 25.0, 19.0, 8.0)], band="STEEL", nc=4, crease=36.0)
    add_loft_x(mb, [(98, 1.0, 0, 24.0, 20.0, 8.0), (106, 1.0, 0, 25.0, 20.5, 8.5),
                    (112, 1.0, 0, 23.0, 19.5, 8.0)], band="STEEL", nc=4, crease=36.0)
    # receiver pins and the small shell-carrier button
    side_pins(mb, (-162, -122, -82, -42, 68), 14.0, BODY_W, r=3.0, h=2.0)
    side_pins(mb, (-118, -70), -22.0, BODY_W - 2.0, r=3.4, h=2.2)
    add_cyl(mb, (14, -24, -13.0), (14, -24, 13.0), 3.2, seg=10, band="DARK")

    # ── rail: low receiver rail for an optic, sits below the ghost-ring line ────
    mb.use("rail")
    add_rail(mb, -162.0, 74.0, 35.0, width=20.0, base_h=5.5, tooth_h=4.8, pitch=10.0, tooth_len=5.8,
             band="STEEL")
    for sx in (-146, -82, -14, 52):
        add_cyl(mb, (sx, 35.0, -10.4), (sx, 35.0, 10.4), 2.8, seg=10, band="DARK")

    # ── barrel: heavy shotgun barrel, ventilated rib, barrel clamp, muzzle crown ─
    mb.use("barrel")
    add_tube_x(mb, [(104, 0, 0, 13.4, 13.4), (132, 0, 0, 13.6, 13.6), (139, 0, 0, 12.0, 12.0),
                    (210, 0, 0, 11.3, 11.3), (360, 0, 0, 10.9, 10.9), (468, 0, 0, 10.6, 10.6),
                    (492, 0, 0, 10.8, 10.8), (500, 0, 0, 10.0, 10.0)], band="STEEL", seg=22, crease=68.0)
    add_tube_x(mb, [(498.6, 0, 0, 8.0, 8.0), (500.2, 0, 0, 7.5, 7.5)], band="DARK", seg=18, crease=60.0)
    add_cyl(mb, (500.15, 0, 0), (500.45, 0, 0), 6.2, seg=16, band="DARK")
    # ventilated top rib: a narrow raised strip on posts, with real gaps between the posts
    add_loft_x(mb, [(146, 15.8, 0, 2.8, 4.8, 1.4),
                    (154, 16.2, 0, 3.2, 5.4, 1.7),
                    (474, 16.2, 0, 3.2, 5.4, 1.7),
                    (482, 15.8, 0, 2.8, 4.8, 1.4)], band="STEEL", nc=3, crease=32.0)
    for i in range(12):
        px = 160.0 + i * 27.0
        add_box(mb, (px, 11.9, 0), (7.0, 4.6, 7.5), bevel=1.2, band="STEEL", crease=26.0)
    # barrel / magazine tube clamp near the fore-end tip
    add_loft_x(mb, [(422, -14.0, 0, 18.0, 17.0, 8.0),
                    (429, -14.0, 0, 21.0, 18.5, 10.0),
                    (436, -14.0, 0, 18.0, 17.0, 8.0)], band="STEEL", nc=4, crease=42.0)
    add_cyl(mb, (429, -14.0, -19.5), (429, -14.0, 19.5), 4.0, seg=12, band="DARK", bevel=0.9)
    sling_loop(mb, 450, -45, -13.0, h=17.0, w=14.0, t=3.2, band="STEEL")

    # ── magazine: under-barrel tube with coupling ring, spring cap and sling stud ─
    mb.use("magazine")
    add_tube_x(mb, [(104, -27.0, 0, 11.8, 11.8), (114, -27.0, 0, 12.4, 12.4),
                    (330, -27.0, 0, 12.2, 12.2), (440, -27.0, 0, 12.0, 12.0),
                    (452, -27.0, 0, 12.2, 12.2)], band="STEEL", seg=20, crease=68.0)
    # coupling ring between the tube and receiver
    add_tube_x(mb, [(143, -27.0, 0, 14.0, 14.0), (147, -27.0, 0, 14.6, 14.6),
                    (151, -27.0, 0, 14.0, 14.0)], band="DARK", seg=20, crease=60.0)
    # knurled magazine cap with a dark front face
    add_tube_x(mb, [(448, -27.0, 0, 13.4, 13.4), (452, -27.0, 0, 14.6, 14.6),
                    (462, -27.0, 0, 14.6, 14.6), (466, -27.0, 0, 12.6, 12.6)], band="STEEL", seg=20, crease=62.0)
    for i in range(4):
        add_tube_x(mb, [(452.5 + i * 2.6, -27.0, 0, 15.0, 15.0), (454.0 + i * 2.6, -27.0, 0, 15.0, 15.0)],
                   band="DARK", seg=20, crease=56.0)
    add_cyl(mb, (466.1, -27.0, 0), (466.5, -27.0, 0), 9.0, seg=16, band="DARK")
    add_cyl(mb, (452, -27.0, 0), (452, -42.0, 0), 4.6, seg=12, band="STEEL", bevel=1.2)

    # ── handguard: ribbed walnut corncob fore-end, steel caps, twin action bars ─
    mb.use("handguard")
    hst = [(160, -25.0, 0, 20.0, 20.5, 12.0), (167, -25.0, 0, 24.5, 25.0, 15.0)]
    x = 173.5
    for _ in range(8):
        hst.append((x, -25.0, 0, 27.5, 28.0, 18.0))
        hst.append((x + 4.6, -25.0, 0, 27.5, 28.0, 18.0))
        hst.append((x + 9.6, -25.0, 0, 23.8, 24.6, 15.0))
        x += 19.5
    hst += [(x, -25.0, 0, 26.0, 26.5, 16.5), (x + 5.0, -25.0, 0, 23.0, 23.5, 14.0),
            (346.0, -25.0, 0, 20.0, 20.5, 12.0)]
    add_loft_x(mb, hst, band="WOOD", nc=4, crease=48.0)
    # steel end caps and action bars back into the receiver
    add_loft_x(mb, [(154, -25.0, 0, 21.5, 21.5, 11.0), (160, -25.0, 0, 22.5, 22.0, 12.0),
                    (164, -25.0, 0, 21.5, 21.0, 11.0)], band="STEEL", nc=4, crease=38.0)
    add_loft_x(mb, [(343, -25.0, 0, 21.0, 21.0, 10.5), (348, -25.0, 0, 22.0, 21.5, 11.5),
                    (353, -25.0, 0, 20.5, 20.5, 10.0)], band="STEEL", nc=4, crease=38.0)
    for sz in (1, -1):
        add_box(mb, (138, -20.0, sz * 19.2), (80, 8.0, 5.0), bevel=1.8, band="STEEL", crease=28.0)
        add_box(mb, (106, -20.0, sz * 19.2), (14, 12.0, 6.0), bevel=2.0, band="DARK", crease=28.0)

    # ── stock: walnut butt stock lofted with comb, toe and wrist; rubber recoil pad ─
    mb.use("stock")
    add_loft_x(mb, [(-469, -50.0, 0, 66.0, 20.0, 10.0),
                    (-456, -50.0, 0, 69.0, 21.0, 12.0),
                    (-405, -45.0, 0, 64.0, 21.0, 13.0),
                    (-345, -37.0, 0, 55.0, 19.5, 12.0),
                    (-285, -27.0, 0, 43.0, 18.2, 10.5),
                    (-238, -15.0, 0, 28.0, 16.5, 8.5),
                    (-220, -8.0, 0, 21.0, 15.5, 6.5)], band="WOOD", nc=5, crease=46.0)
    # rubber recoil pad, rounded and ribbed
    add_loft_x(mb, [(-478, -50.0, 0, 63.0, 19.5, 9.0),
                    (-475, -50.0, 0, 67.5, 21.2, 11.0),
                    (-470, -50.0, 0, 68.0, 21.2, 11.0),
                    (-468, -50.0, 0, 66.0, 20.2, 10.0)], band="RUBBER", nc=5, crease=46.0)
    for i in range(6):
        add_box(mb, (-478.2, -95.0 + i * 18.0, 0), (1.6, 7.0, 38.0), bevel=0.8, band="RUBBER", crease=24.0)
    add_box(mb, (-469.5, -50.0, 0), (3.0, 132.0, 41.0), bevel=1.2, band="STEEL", crease=26.0)
    # sling stud on the left of the butt
    sling_loop(mb, -418, -100, -21.5, h=20.0, w=16.0, t=3.4, band="DARK")
    add_cyl(mb, (-418, -90, -19.0), (-418, -90, -23.0), 3.6, seg=10, band="STEEL")

    # ── grip: walnut semi-pistol-grip wrist joining the stock to the receiver ────
    mb.use("grip")
    g_top = (-181.0, -2.0)
    g_bot = (-238.0, -40.0)
    ga = math.atan2(g_bot[1] - g_top[1], g_bot[0] - g_top[0])
    gst = []
    for i in range(7):
        t = i / 6.0
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 17.0 + 6.0 * math.sin(math.pi * t) - 2.0 * t
        hw = 15.0 + 3.0 * math.sin(math.pi * t) - 1.0 * t
        gst.append((cx, cy, ga, hd, hw, 8.5))
    add_sweep_xy(mb, gst, band="WOOD", nc=4, crease=48.0)
    # a thin darker cap where the grip meets the stock belly
    add_box(mb, (-236.0, -43.0, 0), (26.0, 7.0, 29.0), bevel=2.4, band="DARK",
            rot=(0, 0, math.degrees(ga) - 90.0), crease=30.0)

    # ── trigger: rounded guard bow, curved trigger blade, slide release ─────────
    mb.use("trigger")
    add_loft_x(mb, [(-138, -58.0, 0, 5.0, 9.0, 3.0),
                    (-128, -65.0, 0, 4.2, 9.0, 3.0),
                    (-56, -65.0, 0, 4.2, 9.0, 3.0),
                    (-46, -61.0, 0, 4.2, 9.0, 3.0),
                    (-40, -52.0, 0, 5.5, 9.0, 3.0),
                    (-38, -38.0, 0, 8.0, 9.0, 3.0)], band="STEEL", nc=3, crease=38.0)
    trig = [(-74, -32), (-67, -33), (-65, -45), (-70, -59), (-79, -70), (-85, -70),
            (-78, -58), (-72, -45)]
    add_extrude(mb, trig, 0.0, 4.6, bevel=1.6, band="STEEL", crease=38.0)
    add_box(mb, (-98, -33.0, -BODY_W + 0.5), (30, 7.0, 4.0), bevel=1.5, band="STEEL", crease=28.0)
    add_cyl(mb, (-96, -33.0, -BODY_W - 1.0), (-96, -33.0, -BODY_W + 1.5), 3.2, seg=10, band="DARK")

    # ── bolt: breech bolt visible in the right ejection port with extractor ──────
    mb.use("bolt")
    add_loft_x(mb, [(2, 10.0, 21.0, 10.0, 3.0, 2.2),
                    (10, 10.0, 21.6, 11.6, 3.7, 2.7),
                    (56, 10.0, 21.6, 11.6, 3.7, 2.7),
                    (68, 10.0, 21.0, 10.0, 3.0, 2.2)], band="STEEL", nc=3, crease=34.0)
    add_box(mb, (48, 15.0, 24.9), (24, 4.2, 1.4), bevel=0.8, band="DARK", crease=24.0)
    add_box(mb, (10, 9.0, 25.0), (8, 8.0, 1.4), bevel=0.8, band="DARK", crease=24.0)
    add_cyl(mb, (58, 9.0, 23.4), (58, 9.0, 25.6), 2.4, seg=10, band="STEEL", bevel=0.6)

    # ── sights: rear ghost ring and ramped brass-bead front, both at y = 48 ─────
    mb.use("sights")
    # rear ghost ring, mounted on the receiver rail
    add_loft_x(mb, [(-136, 38.0, 0, 4.5, 8.0, 2.0),
                    (-128, 40.0, 0, 6.0, 9.5, 2.6),
                    (-116, 40.0, 0, 6.0, 9.5, 2.6),
                    (-108, 38.0, 0, 4.5, 8.0, 2.0)], band="STEEL", nc=3, crease=34.0)
    add_torus(mb, (-122, SY, 0), (1.0, 0.0, 0.0), 9.5, 2.5, band="STEEL", seg=24, tube_seg=8)
    for sz in (1, -1):
        add_box(mb, (-122, SY, sz * 13.0), (11.0, 20.0, 3.6), bevel=1.4, band="STEEL", crease=28.0)
        add_cyl(mb, (-122, 40.0, sz * 9.8), (-122, 40.0, sz * 13.5), 3.0, seg=10, band="DARK")
    # ramped front sight with a brass bead; base sits on the barrel at x 474..493
    add_loft_x(mb, [(472, 16.0, 0, 6.0, 8.0, 2.6),
                    (478, 22.0, 0, 11.0, 8.0, 3.2),
                    (485, 32.0, 0, 12.0, 7.5, 3.2),
                    (491, 39.0, 0, 9.0, 6.5, 2.8),
                    (494, 42.0, 0, 6.0, 5.5, 2.4)], band="STEEL", nc=4, crease=40.0)
    add_loft_x(mb, [(485, 43.0, 0, 5.5, 5.0, 2.2),
                    (488, 46.0, 0, 4.0, 4.2, 2.0),
                    (491, 45.0, 0, 3.2, 3.8, 1.8)], band="STEEL", nc=3, crease=34.0)
    add_cyl(mb, (488, 44.0, 0), (488, 53.0, 0), 3.2, seg=14, band="ACCENT", bevel=1.3)
    for sz in (1, -1):
        add_box(mb, (488, 46.0, sz * 6.0), (11.0, 12.0, 2.6), bevel=1.1, band="STEEL", crease=28.0)

    # ── markings on the receiver sides ──────────────────────────────────────────
    decal(mb, -166, -22, -18, 24, BODY_W + 0.12, DECAL_MAIN, facing=1)
    decal(mb, -16, 84, -26, -8, BODY_W + 0.12, DECAL_CAL, facing=1)
    decal(mb, -162, -40, 3, 32, -BODY_W - 0.12, DECAL_TAG, facing=-1)
    decal(mb, -160, -92, -25, -7, -BODY_W - 0.12, DECAL_SMALL, facing=-1)

    return mb, (500.0, 0.0, 0.0), (36.0, 10.0, 24.4), SY
