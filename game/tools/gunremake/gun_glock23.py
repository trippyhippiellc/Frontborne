"""Glock 23 (A002): forward-pointing (+X muzzle) polymer-frame pistol rebuilt with a rounded
slide loft, raked swept grip, squared trigger guard, accessory rail and 3-dot sights.

Axes: X forward (muzzle +X), Y up, Z right of the shooter.  Bore axis y = 0, z = 0.
Overall length 186 mm: rear of slide x = -90, muzzle x = +96.
"""
from __future__ import annotations

import math

from remake_lib import (DECAL_CAL, DECAL_MAIN, DECAL_SMALL, DECAL_TAG, MeshBuilder, add_box, add_cyl,
                        add_extrude, add_loft_x, add_recess, add_screw, add_sweep_xy,
                        add_tube_x, decal)

GLOCK23_SIGHT_Y = 24.0


def build_glock23():
    mb = MeshBuilder()
    SY = GLOCK23_SIGHT_Y

    # ── body: rounded polymer frame, dust cover, beavertail, levers and pins ────
    mb.use("body")
    # frame rail / dust cover, wider where it meets the slide and tapered at the nose
    add_loft_x(mb, [(-88, -12.0, 0, 5.2, 12.5, 4.0),
                    (-82, -12.5, 0, 6.2, 14.0, 4.6),
                    (-50, -13.2, 0, 6.8, 14.6, 4.8),
                    (-8, -13.4, 0, 6.6, 14.6, 4.8),
                    (34, -13.8, 0, 5.8, 14.1, 4.4),
                    (66, -14.0, 0, 5.2, 13.4, 4.0),
                    (82, -14.2, 0, 4.4, 12.4, 3.6),
                    (86, -14.6, 0, 3.4, 11.0, 3.2)], band="POLY", nc=5, crease=42.0)
    # beavertail tang: rises gently behind the slide, curving back over the web of the hand
    add_loft_x(mb, [(-88, -9.8, 0, 3.0, 10.5, 2.6),
                    (-80, -10.4, 0, 4.0, 11.8, 3.0),
                    (-68, -11.4, 0, 4.8, 13.0, 3.4)], band="POLY", nc=4, crease=40.0)
    # trigger housing underside and the flat dust-cover side pads
    add_loft_x(mb, [(-42, -18.0, 0, 4.2, 12.2, 3.2),
                    (-20, -19.5, 0, 4.8, 12.8, 3.6),
                    (4, -19.2, 0, 4.6, 12.8, 3.6)], band="POLY", nc=4, crease=40.0)
    for sz in (1, -1):
        add_box(mb, (46, -14.0, sz * 13.2), (62, 6.0, 1.8), bevel=1.0, band="POLY", crease=30.0)
        add_box(mb, (6, -13.8, sz * 14.1), (32, 4.8, 1.4), bevel=0.8, band="POLY", crease=28.0)
    # Glock slide-stop lever and takedown catch on the left side
    add_box(mb, (-2, -9.2, -15.1), (31, 3.0, 2.2), bevel=1.0, band="STEEL", rot=(0, 0, -3), crease=30.0)
    add_box(mb, (-17, -8.4, -15.8), (9, 8.0, 3.2), bevel=1.5, band="STEEL", rot=(0, 0, 10), crease=30.0)
    add_box(mb, (14, -14.8, -14.8), (12, 4.2, 2.2), bevel=1.0, band="STEEL", rot=(0, 0, -6), crease=30.0)
    # magazine catch button (left) and its fence
    add_cyl(mb, (-27, -35.5, -14.4), (-27, -35.5, -16.9), 5.0, seg=16, band="STEEL", bevel=1.4)
    add_cyl(mb, (-27, -35.5, -16.8), (-27, -35.5, -17.7), 3.4, seg=14, band="DARK", bevel=0.8)
    add_box(mb, (-27, -35.5, -14.8), (15, 15, 2.0), bevel=2.0, band="POLY", crease=30.0)
    # frame pins crossing the polymer (takedown, trigger, locking block)
    for px, py, r in ((-6, -17.2, 2.6), (20, -16.8, 2.8), (-34, -22.5, 2.2)):
        add_cyl(mb, (px, py, -14.9), (px, py, 14.9), r, seg=12, band="STEEL", bevel=0.7)
    # frame rail ledges visible just under the slide
    for sz in (1, -1):
        add_box(mb, (-38, -10.0, sz * 14.3), (96, 3.0, 1.5), bevel=0.8, band="STEEL", crease=28.0)
    # dust cover nose ring and accessory-rail cross-slot shadow
    add_tube_x(mb, [(78, -14.1, 0, 5.0, 12.8), (83, -14.2, 0, 4.6, 12.2), (86, -14.6, 0, 3.6, 11.0)],
               band="POLY", seg=20, crease=66.0)
    add_box(mb, (52, -19.0, 0), (52, 1.6, 1.4), bevel=0.5, band="DARK", crease=24.0)

    # ── rail: Glock accessory rail under the dust cover, with cross slots ──────
    mb.use("rail")
    add_loft_x(mb, [(34, -19.6, 0, 2.6, 10.2, 1.4),
                    (38, -20.0, 0, 3.0, 10.8, 1.6),
                    (76, -20.0, 0, 3.0, 10.8, 1.6),
                    (82, -19.6, 0, 2.6, 10.2, 1.4)], band="POLY", nc=4, crease=38.0)
    for tx in (45.0, 59.0, 73.0):
        add_box(mb, (tx, -21.7, 0), (8.5, 3.4, 17.4), bevel=1.1, band="POLY", crease=32.0)
        add_box(mb, (tx + 5.2, -21.9, 0), (1.6, 2.4, 18.0), bevel=0.4, band="DARK", crease=24.0)

    # ── bolt: the slide (Glock's reciprocating top end), serrations, port ───────
    mb.use("bolt")
    add_loft_x(mb, [(-90.0, 2.0, 0, 11.8, 13.6, 5.2),
                    (-86.0, 2.0, 0, 13.6, 14.5, 5.8),
                    (-56.0, 2.0, 0, 14.0, 14.8, 5.8),
                    (-6.0, 2.0, 0, 14.0, 14.8, 5.8),
                    (52.0, 2.0, 0, 14.0, 14.8, 5.8),
                    (78.0, 1.6, 0, 13.4, 14.6, 5.4),
                    (89.0, 0.8, 0, 11.0, 13.6, 4.6),
                    (95.5, 0.4, 0, 8.2, 12.2, 3.8)], band="STEEL", nc=6, crease=40.0)
    # rear cover plate and striker assembly
    add_loft_x(mb, [(-90.2, 2.0, 0, 10.6, 12.2, 4.4), (-89.2, 2.0, 0, 11.2, 12.8, 4.8)],
               band="DARK", nc=5, crease=38.0)
    add_box(mb, (-90.25, 2.0, 0), (0.5, 15.0, 17.0), bevel=0.22, band="DARK", crease=26.0)
    add_cyl(mb, (-90.5, 3.2, 0), (-90.72, 3.2, 0), 2.3, seg=14, band="STEEL", bevel=0.5)
    add_cyl(mb, (-90.5, -4.8, 0), (-90.66, -4.8, 0), 1.2, seg=10, band="DARK", bevel=0.3)
    # rear cocking serrations, angled like the real slide
    for i in range(12):
        sx = -84.0 + i * 2.9
        for sz in (1, -1):
            add_box(mb, (sx, 1.6, sz * 14.72), (1.7, 20.5, 1.5), bevel=0.45, band="DARK",
                    rot=(0, 0, 12), crease=24.0)
    # front serrations
    for i in range(7):
        sx = 59.0 + i * 3.0
        for sz in (1, -1):
            add_box(mb, (sx, 1.6, sz * 14.74), (1.6, 18.5, 1.4), bevel=0.45, band="DARK",
                    rot=(0, 0, -12), crease=24.0)
    # slide side step and lightening cut (front lower corner)
    for sz in (1, -1):
        add_box(mb, (-17, -6.2, sz * 14.78), (58, 1.8, 1.2), bevel=0.4, band="DARK", crease=24.0)
        add_box(mb, (66, -4.2, sz * 14.2), (24, 2.2, 1.2), bevel=0.4, band="DARK",
                rot=(0, 0, 7), crease=24.0)
    # ejection port on the right side, extractor, barrel opening shadow
    add_box(mb, (30, 9.0, 14.72), (37, 8.4, 1.6), bevel=1.3, band="DARK", crease=26.0)
    add_box(mb, (30, 13.1, 14.35), (35, 2.2, 1.8), bevel=0.7, band="DARK", crease=24.0)
    add_box(mb, (12.0, 8.2, 14.95), (14.0, 3.0, 1.6), bevel=0.8, band="STEEL", crease=26.0)
    add_box(mb, (8.0, 10.0, 15.0), (4.0, 4.6, 1.8), bevel=0.8, band="DARK", crease=24.0)
    add_box(mb, (30, 16.05, 8.8), (35, 1.4, 9.5), bevel=0.8, band="DARK", crease=24.0)
    # front sight screw, extractor pin, firing-pin safety plunger and slide stop notch
    add_screw(mb, (84.5, 17.3, 0), (0, 1, 0), r=1.5, h=0.8, band="DARK", seg=10)
    add_cyl(mb, (22, 12.2, 12.8), (22, 12.2, 14.2), 1.9, seg=12, band="STEEL", bevel=0.4)
    add_cyl(mb, (38, -9.8, 12.4), (38, -9.8, 15.0), 2.0, seg=12, band="STEEL", bevel=0.5)
    add_box(mb, (48, -8.4, 14.78), (12, 4.2, 1.4), bevel=0.9, band="DARK", crease=26.0)

    # ── barrel: chamber hood, conical barrel, crown, bore and guide rod ────────
    mb.use("barrel")
    add_loft_x(mb, [(18, 13.4, 0, 2.8, 8.8, 2.4),
                    (28, 13.8, 0, 3.0, 9.2, 2.6),
                    (46, 13.6, 0, 2.8, 8.6, 2.4),
                    (52, 13.2, 0, 2.3, 7.8, 2.0)], band="STEEL", nc=5, crease=40.0)
    add_box(mb, (33, 16.5, 0), (22, 0.9, 8.0), bevel=0.35, band="DARK", crease=24.0)
    add_tube_x(mb, [(46, 0, 0, 7.6, 7.6), (56, 0, 0, 7.3, 7.3), (84, 0, 0, 6.9, 6.9),
                    (93, 0, 0, 6.8, 6.8), (95.4, 0, 0, 6.3, 6.3), (95.97, 0, 0, 5.8, 5.8)],
               band="STEEL", seg=24, crease=70.0)
    add_cyl(mb, (95.95, 0, 0), (96.0, 0, 0), 4.6, seg=20, band="DARK", bevel=0.0)
    add_cyl(mb, (95.90, 0, 0), (95.96, 0, 0), 5.6, seg=20, band="DARK", bevel=0.0)
    # recoil spring guide rod under the barrel
    add_tube_x(mb, [(40, -8.6, 0, 3.0, 3.0), (86, -8.6, 0, 3.0, 3.0), (89, -8.6, 0, 3.8, 3.8),
                    (91.5, -8.6, 0, 3.8, 3.8)], band="DARK", seg=14, crease=66.0)
    add_cyl(mb, (89.2, -8.6, 0), (91.2, -8.6, 0), 4.2, seg=14, band="STEEL", bevel=0.8)

    # ── grip: raked polymer grip, palm swell, finger grooves, backstrap hump ────
    mb.use("grip")
    g_top = (-32.0, -26.0)
    g_bot = (-53.0, -90.0)
    ga = math.atan2(g_bot[1] - g_top[1], g_bot[0] - g_top[0])
    gnx, gny = math.cos(ga + math.pi * 0.5), math.sin(ga + math.pi * 0.5)   # front-strap normal
    gst = []
    for i in range(9):
        t = i / 8.0
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 21.0 + 2.6 * math.sin(math.pi * t) - 1.0 * t
        hw = 14.2 + 1.3 * math.sin(math.pi * t) - 0.2 * t
        gst.append((cx, cy, ga, hd, hw, 9.5))
    add_sweep_xy(mb, gst, band="POLY", nc=5, crease=48.0)
    # three finger grooves on the front strap
    for t in (0.34, 0.54, 0.74):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 21.6 + 1.3 * math.sin(math.pi * t) - 1.0 * t
        add_box(mb, (cx + gnx * (hd - 0.7), cy + gny * (hd - 0.7), 0.0), (3.6, 6.2, 27.0),
                bevel=1.7, band="DARK", rot=(0, 0, math.degrees(ga) - 90.0), crease=30.0)
    # slight front-strap ridges between the grooves and the top of the grip
    for t in (0.17, 0.89):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 21.0 + 2.6 * math.sin(math.pi * t) - 1.0 * t
        add_box(mb, (cx + gnx * (hd - 1.1), cy + gny * (hd - 1.1), 0.0), (2.8, 5.2, 26.0),
                bevel=1.4, band="POLY", rot=(0, 0, math.degrees(ga) - 90.0), crease=30.0)
    # one continuous stippled side insert per side (not stacked plates)
    def gp(t, front=True):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 21.0 + 2.6 * math.sin(math.pi * t) - 1.0 * t
        s = 1.0 if front else -1.0
        return cx + gnx * s * hd, cy + gny * s * hd
    panel = [gp(0.16, True), gp(0.30, True), gp(0.62, True), gp(0.86, True),
             gp(0.86, False), gp(0.62, False), gp(0.30, False), gp(0.16, False)]
    for sz in (1, -1):
        add_extrude(mb, panel, sz * 15.25, 0.62, bevel=0.28, band="POLY", crease=38.0)
    # subtle raised backstrap insert following the grip curve
    back = []
    for t in (0.16, 0.36, 0.60, 0.84):
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t
        hd = 21.0 + 2.6 * math.sin(math.pi * t) - 1.0 * t
        back.append((cx - gnx * (hd - 1.8), cy - gny * (hd - 1.8), ga, 3.6, 11.5, 3.0))
    add_sweep_xy(mb, back, band="POLY", nc=3, crease=44.0)
    # magwell flare at the bottom of the grip
    t = 1.0
    bcx = g_top[0] + (g_bot[0] - g_top[0]) * t
    bcy = g_top[1] + (g_bot[1] - g_top[1]) * t
    add_box(mb, (bcx, bcy, 0.0), (47.0, 8.0, 31.2), bevel=3.2, band="POLY",
            rot=(0, 0, math.degrees(ga) - 90.0), crease=32.0)

    # ── trigger: squared guard, curved trigger with blade safety ───────────────
    mb.use("trigger")
    # guard bow: rear joins the grip, long flat bottom, squared front post up to the frame
    add_loft_x(mb, [(-26, -53.5, 0, 3.2, 8.4, 2.6),
                    (-18, -56.6, 0, 3.8, 8.6, 2.8),
                    (4, -57.0, 0, 3.8, 8.6, 2.8),
                    (20, -56.6, 0, 3.8, 8.6, 2.8),
                    (27, -54.0, 0, 4.4, 8.6, 3.0),
                    (30.5, -47.0, 0, 5.4, 8.6, 3.2),
                    (31.0, -32.0, 0, 6.2, 8.6, 3.2),
                    (30.5, -19.0, 0, 6.8, 8.6, 3.2)], band="POLY", nc=4, crease=42.0)
    # small hook at the front top of the guard where it meets the dust cover
    add_loft_x(mb, [(28.0, -19.2, 0, 4.0, 8.8, 2.6), (33.0, -20.0, 0, 3.4, 8.4, 2.4)],
               band="POLY", nc=3, crease=38.0)
    # curved trigger shoe
    trig = [(-1.0, -20.0), (5.0, -21.0), (5.5, -29.0), (2.0, -39.0), (-3.5, -46.5),
            (-9.5, -47.0), (-5.0, -37.0), (-3.0, -27.0)]
    add_extrude(mb, trig, 0.0, 4.4, bevel=1.7, band="POLY", crease=42.0)
    # trigger safety blade (the Glock signature) with a prominent accent face
    blade = [(1.8, -25.0), (5.4, -25.5), (5.0, -34.0), (1.0, -43.5), (-2.4, -43.0), (0.2, -33.0)]
    add_extrude(mb, blade, 0.0, 2.5, bevel=0.9, band="DARK", crease=38.0)
    add_cyl(mb, (-5.0, -18.5, -8.6), (-5.0, -18.5, 8.6), 2.4, seg=12, band="STEEL", bevel=0.6)

    # ── magazine: body inside the grip, base plate, floor ribs and witness holes ─
    mb.use("magazine")
    add_sweep_xy(mb, [(g_top[0] + (g_bot[0] - g_top[0]) * t, g_top[1] + (g_bot[1] - g_top[1]) * t,
                       ga, 15.0, 10.6, 3.5) for t in (0.05, 0.35, 0.70, 1.0)],
                 band="DARK", nc=3, crease=42.0)
    tx, ty = math.cos(ga), math.sin(ga)
    for i, (off, size, band) in enumerate(((5.2, (47.0, 6.4, 31.5), "DARK"),
                                           (8.7, (45.0, 2.6, 30.2), "POLY"))):
        add_box(mb, (bcx + tx * off, bcy + ty * off, 0.0), size, bevel=2.4, band=band,
                rot=(0, 0, math.degrees(ga) - 90.0), crease=32.0)
    # floor plate ribs and front lip
    for dz in (-9.0, 0.0, 9.0):
        add_box(mb, (bcx + tx * 9.6, bcy + ty * 9.6, dz), (1.6, 2.4, 5.0), bevel=0.6, band="DARK",
                rot=(0, 0, math.degrees(ga) - 90.0), crease=26.0)
    add_box(mb, (bcx + gnx * 22.5 + tx * 4.0, bcy + gny * 22.5 + ty * 4.0, 0.0), (4.2, 8.2, 13.0),
            bevel=1.6, band="POLY", rot=(0, 0, math.degrees(ga) - 90.0), crease=30.0)
    # witness holes on the right side of the magazine body (seen through the grip cut-outs)
    for i in range(4):
        t = 0.24 + i * 0.17
        cx = g_top[0] + (g_bot[0] - g_top[0]) * t - gnx * 8.5
        cy = g_top[1] + (g_bot[1] - g_top[1]) * t - gny * 8.5
        add_box(mb, (cx, cy, 14.2), (4.0, 6.0, 1.0), bevel=0.5, band="DARK",
                rot=(0, 0, math.degrees(ga) - 90.0), crease=24.0)

    # ── sights: fixed 3-dot, rear notch and front blade both at y = 24 mm ───────
    mb.use("sights")
    # rear sight base and dovetail
    add_box(mb, (-70.0, 16.5, 0.0), (17.0, 3.2, 22.0), bevel=1.2, band="STEEL", crease=30.0)
    add_box(mb, (-70.0, 15.3, 0.0), (20.0, 1.6, 20.0), bevel=0.9, band="DARK", crease=28.0)
    # rear ears: top at y = 24.0, gap in the middle forms the notch
    for sz in (1, -1):
        add_box(mb, (-70.0, 20.55, sz * 7.0), (12.0, 6.9, 6.4), bevel=1.5, band="STEEL", crease=30.0)
        # white/accent dot on the shooter-facing rear face
        add_cyl(mb, (-76.15, 20.5, sz * 7.0), (-76.65, 20.5, sz * 7.0), 1.45, seg=12, band="ACCENT", bevel=0.3)
        add_box(mb, (-72.0, 20.55, sz * 10.2), (7.0, 5.0, 1.2), bevel=0.5, band="DARK", crease=24.0)
    # dark inner walls of the open notch (kept away from the centreline so the front post shows)
    for sz in (1, -1):
        add_box(mb, (-69.0, 20.6, sz * 3.7), (8.0, 5.6, 0.8), bevel=0.25, band="DARK", crease=24.0)
    add_box(mb, (-67.0, 17.4, 0.0), (9.0, 2.2, 12.0), bevel=0.8, band="STEEL", crease=28.0)
    # thin witness bar on the centreline at the top of the notch (y = 24.0 reference)
    add_box(mb, (-70.0, 24.15, 0.0), (4.2, 0.40, 5.4), bevel=0.12, band="DARK", crease=24.0)
    # front sight base, blade and dot
    add_box(mb, (84.5, 16.8, 0.0), (10.0, 2.2, 7.2), bevel=1.1, band="STEEL", crease=30.0)
    add_box(mb, (84.5, 20.55, 0.0), (4.2, 7.0, 3.4), bevel=1.0, band="STEEL", crease=28.0)
    add_box(mb, (82.3, 22.0, 0.0), (0.8, 2.4, 2.4), bevel=0.4, band="ACCENT", crease=24.0)
    add_box(mb, (84.5, 17.9, 0.0), (6.4, 1.2, 5.0), bevel=0.4, band="DARK", crease=24.0)

    # ── markings: right slide main plate under the port, left slide calibre, frame tags
    decal(mb, 8.0, 56.0, -5.85, 4.65, 14.84, DECAL_MAIN, facing=1)
    decal(mb, -48.0, -6.0, -5.2, 8.0, -14.88, DECAL_CAL, facing=-1)
    decal(mb, 33.0, 65.0, -17.2, -10.6, 14.12, DECAL_TAG, facing=1)
    decal(mb, -36.0, 14.0, -17.6, -9.8, -14.72, DECAL_SMALL, facing=-1)

    return mb, (96.0, 0.0, 0.0), (30.0, 9.0, 15.0), SY
