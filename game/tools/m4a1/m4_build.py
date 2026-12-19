"""Frontborne M4A1 production asset - Blender build script (geometry stage).

    blender -b --factory-startup -P game/tools/m4a1/m4_build.py -- [--out DIR]

Builds every component in millimetres (see m4_common for the frame), assigns a
material role and an engine bone to each object, saves the editable .blend and
writes the geometry inventory JSON used by the exporter and the checks.

Roles (bake materials): anod, phos, poly, rubber, steel, mags.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import m4_common as C  # noqa: E402
from m4_common import (MM, bevel, boolean, bolt_head, box, fillet_polyline, join, knurl_ring, lathe_axis, lathe_x,  # noqa: E402
                       lobes_lathe_x, loft_sections, loft_x, mesh_object, prism_x, prism_y, prism_z, rounded_rect,
                       smooth, superellipse, sweep_bar, torus)

ROOT = HERE.parents[2]
ASSETS = ROOT / 'game' / 'assets' / 'm4a1'

SIGHT_Z = 66.0          # iron-sight line above the bore
PARTS = []


def reg(ob, bone, role, group):
    ob['fb_bone'] = bone
    ob['fb_role'] = role
    ob['fb_group'] = group
    PARTS.append(ob)
    return ob


def rot_x(deg):
    return Matrix.Rotation(math.radians(deg), 4, 'X')


def move(ob, dx=0.0, dy=0.0, dz=0.0):
    ob.data.transform(Matrix.Translation((dx * MM, dy * MM, dz * MM)))
    return ob


# ── upper receiver ──────────────────────────────────────────────────────────────
def build_upper():
    G = 'upper'
    prof = [(-15, -24), (15, -24), (15, 2), (13.2, 8), (12.5, 18), (10.6, 22),
            (-10.6, 22), (-12.5, 18), (-13.2, 8), (-15, 2)]
    up = prism_x('upper_body', prof, 0, 192)
    port = box('cut_port', 96, 160, -20, -8.5, -11, 12)            # ejection port pocket (right side)
    boolean(up, port)
    chan = box('cut_chan', -4, 36, -5.4, 5.4, 13.5, 20.5)          # charging-handle channel (open at the back)
    boolean(up, chan)
    bevel(up, 0.9, 2, 30.0)
    smooth(up, 32)
    reg(up, 'SF_B_root', 'anod', G)

    # top Picatinny rail: 21.2 mm wide, 5.35 mm slots on a 10.0 mm pitch
    rprof = [(-10.6, 22), (10.6, 22), (10.6, 25.4), (7.9, 31.5), (-7.9, 31.5), (-10.6, 25.4)]
    rail = prism_x('upper_rail', rprof, 3, 191)
    cutters = []
    for i in range(19):
        cx = 8.5 + i * 10.0
        if cx + 2.7 > 190.5:
            break
        cutters.append(box('slot', cx - 2.675, cx + 2.675, -12, 12, 27.9, 33))
    cutter = join(cutters, 'rail_slots')
    boolean(rail, cutter, delete_cutter=True)
    bevel(rail, 0.35, 1, 30.0)
    smooth(rail, 30)
    reg(rail, 'SF_B_root', 'anod', G)

    # brass deflector behind the ejection port (right side, -Y)
    defl = prism_x('deflector', [(-15, -7), (-20.6, -3), (-20.6, 4), (-15, 9), (-15, 13.5), (-11.0, 13.5), (-8.6, 10.5), (-8.6, -5.0), (-11.0, -7)], 82, 97)
    bevel(defl, 1.8, 2, 32)
    smooth(defl, 38)
    reg(defl, 'SF_B_root', 'anod', G)

    # forward assist (right rear): ribbed plunger button in a short angled housing
    fa = lathe_axis('forward_assist', [(0, 8.2), (6, 8.2), (6.6, 7.0), (10.0, 7.0), (10.6, 7.8), (13.0, 7.8), (13.6, 6.6), (20.0, 6.6),
                                      (20.6, 7.4), (22.6, 7.4), (23.2, 6.2), (25.2, 6.8), (26.8, 5.4), (27.6, 3.0), (28.0, 0)],
                    (52, -12.5, 9.5), (-0.90, -0.42, 0.10), seg=20)
    smooth(fa, 40)
    reg(fa, 'SF_B_root', 'steel', G)

    # ── rear back-up iron sight on the rear rail ──
    base_prof = [(-13.6, 31.5), (13.6, 31.5), (13.6, 36.0), (15.2, 38.0), (15.2, 44.0), (11.0, 46.5), (-11.0, 46.5), (-15.2, 44.0),
                 (-15.2, 38.0), (-13.6, 36.0)]
    base = prism_x('buis_base', base_prof, 12, 40)
    bevel(base, 0.8, 2, 30)
    smooth(base, 32)
    reg(base, 'SF_B_root', 'anod', G)

    # upright leaf with a genuine through-aperture (the rejected remake used a solid dark disc)
    leaf_outline = fillet_polyline([(20.0, 44.0), (20.0, 70.0), (22.5, 76.5), (29.0, 78.0), (35.0, 76.0), (37.0, 70.0), (37.0, 44.0)], 4.0, 4)
    leaf = prism_y('buis_leaf', leaf_outline, -1.6, 1.6)
    hole = lathe_axis('cut_ap', [(0.0, 2.75), (6.0, 2.75)], (29.0, -3.0, SIGHT_Z), (0, 1, 0), seg=28)
    boolean(leaf, hole)
    bevel(leaf, 0.5, 2, 30)
    smooth(leaf, 34)
    reg(leaf, 'SF_B_root', 'anod', G)
    for sy in (-1, 1):
        ring = lathe_axis('ap_boss', [(-0.6, 2.75), (-0.6, 7.0), (0.2, 8.0), (1.3, 8.0), (2.3, 7.0), (2.3, 2.75)],
                          (29.0, sy * 1.6, SIGHT_Z), (0, sy, 0), seg=28, closed=True)
        smooth(ring, 38)
        reg(ring, 'SF_B_root', 'steel', G)

    # protective wings either side of the leaf (left and right)
    wing_outline = fillet_polyline([(20.5, 44.0), (18.8, 68.0), (20.4, 82.0), (27.5, 84.5), (34.2, 83.0), (37.6, 68.0), (35.5, 44.0)], 2.6, 3)
    for sy, nm in ((1, 'buis_wing_l'), (-1, 'buis_wing_r')):
        wing = prism_y(nm, wing_outline, sy * 7.8, sy * 10.8)
        bevel(wing, 0.8, 2, 30)
        smooth(wing, 34)
        reg(wing, 'SF_B_root', 'anod', G)
    # pivot ears + hinge pin
    for sy in (-1, 1):
        ear = prism_y('buis_ear', fillet_polyline([(15.5, 43.0), (15.5, 50.0), (21.0, 53.5), (26.5, 50.0), (26.5, 43.0)], 2.0, 3),
                      sy * 6.2, sy * 9.6)
        bevel(ear, 0.5, 1, 30)
        smooth(ear, 34)
        reg(ear, 'SF_B_root', 'anod', G)
    pin = lathe_axis('buis_pin', [(0, 2.4), (0.6, 2.4), (6.4, 2.4), (6.8, 2.2), (7.0, 0.0)], (21.0, 10.5, 47.5), (0, -1, 0), seg=16)
    smooth(pin, 40)
    reg(pin, 'SF_B_root', 'steel', G)

    # windage knob on the right side
    knob = lathe_axis('buis_knob', [(0, 6.0), (1.0, 6.0), (2.0, 5.2), (8.5, 5.2), (9.5, 4.6), (10.2, 4.6), (10.2, 0)],
                      (30.0, -7.0, 55.0), (0, -1, 0), seg=24)
    slot = box('cut_knob', 24, 37, -17.4, -14.6, 54.2, 55.8)
    boolean(knob, slot)
    smooth(knob, 38)
    reg(knob, 'SF_B_root', 'steel', G)

    bh = bolt_head('buis_clamp', (23.0, -15.2, 37.5), (0, -1, 0), radius=4.0, height=4.5)
    reg(bh, 'SF_B_root', 'steel', G)
    return up


# ── lower receiver ──────────────────────────────────────────────────────────────
MAG_OPEN = [(94.5, -13.6), (157.5, -13.6), (158.5, 13.6), (93.5, 13.6)]


def build_lower():
    G = 'lower'
    outline = fillet_polyline([(0, -24), (168, -24), (171, -83), (89, -83), (89, -42), (40, -45), (0, -51)], 3.0, 4)
    low = prism_y('lower_body', outline, -15.5, 15.5)
    pocket = prism_z('cut_magwell', MAG_OPEN, -95, -27)
    boolean(low, pocket)
    slot = box('cut_trig', 56, 71, -4.6, 4.6, -52, -34)
    boolean(low, slot)
    for sy in (-1, 1):
        sc = lathe_axis('cut_scallop', [(0, 9.0), (4.0, 9.0), (4.0, 0)], (150.0, sy * 15.5, -40.0), (0, sy, 0), seg=28)
        boolean(low, sc)
    bevel(low, 1.3, 2, 30)
    smooth(low, 32)
    reg(low, 'SF_B_root', 'anod', G)

    # magwell flare lip (a small skirt round the mouth)
    lip = prism_z('magwell_lip', [(cx + 130.0, cy) for cx, cy in rounded_rect(42.0, 16.8, 3.0, 3)], -86.6, -81.5)
    cut = prism_z('cut_lip', MAG_OPEN, -95, -80)
    boolean(lip, cut)
    bevel(lip, 0.8, 2, 30)
    smooth(lip, 34)
    reg(lip, 'SF_B_root', 'anod', G)

    # pivot / takedown / hammer pins, heads on both sides
    for x, z, r in ((171.0, -31.0, 3.6), (11.0, -35.0, 3.6), (48.0, -35.5, 2.3), (66.0, -35.5, 2.3)):
        for sy, nm in ((1, 'l'), (-1, 'r')):
            pin = lathe_axis(f'pin_{int(x)}_{nm}', [(0, r), (1.0, r), (1.8, r * 0.82), (2.0, 0.0)], (x, sy * 15.5, z), (0, sy, 0), seg=18)
            smooth(pin, 40)
            reg(pin, 'SF_B_root', 'steel', G)

    # magazine release button + fence (right side)
    mr = lathe_axis('mag_release', [(0, 7.2), (1.0, 7.2), (2.0, 6.6), (4.0, 6.6), (5.2, 5.6), (6.2, 3.6), (6.6, 0)],
                    (104.0, -15.5, -54.0), (0, -1, 0), seg=22)
    fence = lathe_axis('mr_fence', [(-1.0, 6.4), (-1.0, 8.8), (1.4, 8.8), (1.4, 6.4)], (104.0, -15.5, -54.0), (0, -1, 0), seg=22, closed=True)
    smooth(mr, 40)
    smooth(fence, 40)
    reg(mr, 'SF_B_root', 'steel', G)
    reg(fence, 'SF_B_root', 'anod', G)

    # bolt catch (left side): paddle
    bc_outline = fillet_polyline([(87, -43), (103, -43), (108, -38), (107, -29), (100, -27), (95, -32), (87, -35)], 2.0, 3)
    bc = prism_y('bolt_catch', bc_outline, 15.5, 18.6)
    bevel(bc, 0.7, 2, 30)
    smooth(bc, 34)
    reg(bc, 'SF_B_root', 'steel', G)

    # receiver end plate with a left sling lug
    et = lathe_axis('endplate_ring', [(0, 14.6), (0, 18.0), (1.6, 18.0), (2.4, 17.4), (2.4, 14.6)], (-6.0, 0, -11.0), (1, 0, 0), seg=28, closed=True)
    lug = prism_x('endplate_lug', fillet_polyline([(7.0, 11.0), (7.0, 22.0), (16.0, 19.0), (17.5, 12.0)], 2.0, 3), -6.0, -3.4)
    endplate = join([et, lug], 'endplate')
    bevel(endplate, 0.5, 1, 30)
    smooth(endplate, 34)
    reg(endplate, 'SF_B_root', 'phos', G)

    # castle nut: knurled collar + body
    castle = knurl_ring('castle_nut', -18.0, -8.5, 13.5, 17.2, teeth=24, y0=0.0, z0=-11.0, depth=1.1)
    smooth(castle, 38)
    reg(castle, 'SF_B_root', 'phos', G)
    nut = lathe_x('castle_nut_body', [(-18.6, 13.0), (-18.6, 15.0), (-8.0, 15.0), (-8.0, 13.0)], z0=-11.0, seg=24, closed=True)
    reg(nut, 'SF_B_root', 'phos', G)

    # buffer tube (receiver extension) with its position notches and thread collar
    tube = lathe_x('buffer_tube', [(-187.0, 0), (-187.0, 12.6), (-185.5, 14.2), (-26.0, 14.2), (-24.0, 15.6), (-19.0, 15.6), (-19.0, 14.6), (2.0, 14.6), (2.0, 0)], y0=0.0, z0=-11.0, seg=32)
    for k in range(6):
        cx = -40.0 - k * 16.0
        notch = box('notch', cx - 4.5, cx + 4.5, -3.4, 3.4, -26.8, -24.4)
        tube = join([tube, notch], 'buffer_tube')
    bevel(tube, 0.4, 1, 40)
    smooth(tube, 40)
    reg(tube, 'SF_B_root', 'anod', G)
    return low


# ── stock (collapsible CAR-type) ────────────────────────────────────────────────
def build_stock():
    G = 'stock'
    bone = 'FB_M4_stock'
    # collapsible M4 stock, extended position: front collar rides on the buffer tube
    # 83 mm ahead of the receiver end plate; the body drops and widens toward the butt.
    # (x, z centre, half height, half width, corner radius)
    secs = [(-101.0, -11.0, 16.6, 16.8, 6.0),
            (-111.0, -11.6, 18.0, 18.2, 7.0),
            (-129.0, -14.0, 25.0, 19.0, 9.0),
            (-153.0, -17.5, 31.5, 19.4, 10.0),
            (-193.0, -23.5, 38.5, 19.8, 11.0),
            (-243.0, -30.5, 45.5, 20.2, 12.0),
            (-293.0, -37.5, 50.5, 20.6, 12.0),
            (-338.0, -42.0, 54.0, 21.0, 12.0),
            (-360.0, -43.0, 55.0, 21.0, 11.0)]
    sections = []
    for x, cz, hh, hw, r in secs:
        pts = [(y, z + cz) for y, z in rounded_rect(hw, hh, r, 4)]
        sections.append((x, pts))
    body = loft_x('stock_body', sections)
    # recessed side panels on both sides (real pockets, not decals)
    panel = [(x - 295.0, z - 42.0) for x, z in rounded_rect(52.0, 26.5, 11.0, 5)]
    for y0, y1 in ((-26.0, -17.4), (17.4, 26.0)):
        boolean(body, prism_y('cut_panel', panel, y0, y1))
    # sling slot through the lower rear
    slot_outline = [(cx - 330.0, cz - 66.0) for cx, cz in rounded_rect(13.5, 4.4, 4.0, 4)]
    boolean(body, prism_y('cut_sling', slot_outline, -24.0, 24.0))
    bevel(body, 1.4, 2, 32)
    smooth(body, 34)
    reg(body, bone, 'poly', G)

    # rubber butt pad following the butt section, with horizontal grip grooves
    pad_secs = [(-368.5, -43.0, 53.0, 19.6, 9.0), (-365.0, -43.0, 56.2, 21.9, 11.0),
                (-360.5, -43.0, 56.0, 21.8, 11.0), (-358.5, -43.0, 54.0, 21.0, 11.0)]
    pad_sections = [(x, [(y, z + cz) for y, z in rounded_rect(hw, hh, r, 4)]) for x, cz, hh, hw, r in pad_secs]
    pad = loft_x('butt_pad', pad_sections)
    for k in range(5):
        zc = 4.0 - k * 23.0
        boolean(pad, box('cut_groove', -370.0, -365.6, -24.0, 24.0, zc - 2.3, zc + 2.3))
    bevel(pad, 1.1, 2, 30)
    smooth(pad, 36)
    reg(pad, bone, 'rubber', G)

    # adjustment latch paddle under the front collar
    paddle = prism_y('stock_latch', fillet_polyline([(-104.0, -35.5), (-134.0, -37.0), (-143.0, -31.5), (-137.0, -26.5), (-104.0, -27.0)], 3.0, 4), -7.5, 7.5)
    bevel(paddle, 1.1, 2, 30)
    smooth(paddle, 36)
    reg(paddle, bone, 'poly', G)
    return body


# ── handguard (M4 round ribbed two-piece) ───────────────────────────────────────
def build_handguard():
    G = 'handguard'
    stations = [(197.0, 0.0), (197.0, 24.6), (199.0, 26.0), (206.0, 26.9), (223.0, 27.1), (224.6, 25.9), (226.2, 27.1), (259.0, 27.1),
                (260.8, 25.9), (262.6, 27.1), (295.0, 27.1), (296.8, 25.9), (298.6, 27.1), (331.0, 27.0), (333.0, 25.8), (335.0, 27.0),
                (352.0, 26.8), (360.0, 26.2), (368.0, 24.8), (368.0, 0.0)]
    hg = lathe_x('handguard', stations, seg=24)
    # flutes: every other column pulled in so the 12 ribs read as rounded flutes
    me = hg.data
    cols = 24
    off = 1  # profile[0] is the rear pole (one vertex)
    for ring_idx in range(1, len(stations) - 1):
        for i in range(cols):
            if i % 2 == 1:
                vi = off + (ring_idx - 1) * cols + i
                v = me.vertices[vi].co
                y, z = v.y * 1000, v.z * 1000
                l = math.hypot(y, z)
                k = (l - 0.8) / l
                me.vertices[vi].co.y = y * k * MM
                me.vertices[vi].co.z = z * k * MM
    me.update()
    for z0, z1 in ((25.2, 30.0), (-30.0, -25.2)):
        boolean(hg, box('cut_split', 196, 369, -1.4, 1.4, z0, z1))
    smooth(hg, 42)
    reg(hg, 'SF_B_root', 'poly', G)

    dr = knurl_ring('delta_ring', 189.0, 198.5, 15.0, 27.6, teeth=24, depth=1.3)
    smooth(dr, 38)
    reg(dr, 'SF_B_root', 'phos', G)
    shoulder = lathe_x('delta_shoulder', [(184.0, 15.0), (184.0, 25.6), (186.0, 27.4), (189.4, 27.4), (189.4, 15.0)], seg=28, closed=True)
    smooth(shoulder, 40)
    reg(shoulder, 'SF_B_root', 'phos', G)

    cap = lobes_lathe_x('hg_cap', [(366.4, 20.0), (366.4, 25.4), (369.8, 25.4), (370.6, 23.6), (370.6, 20.0)], lobes=8, depth=3.6, seg_per_lobe=3)
    smooth(cap, 36)
    reg(cap, 'SF_B_root', 'phos', G)
    return hg


# ── barrel group ────────────────────────────────────────────────────────────────
def build_barrel():
    G = 'barrel'
    prof = [(196.0, 0.0), (196.0, 10.6), (205.0, 10.6), (206.0, 9.6), (330.0, 9.6), (332.0, 8.5), (374.0, 8.5), (376.0, 8.35),
            (406.0, 8.35), (408.0, 7.5), (426.0, 7.5), (428.0, 8.3), (436.0, 8.3), (436.0, 0.0)]
    barrel = lathe_x('barrel', prof, seg=32)
    smooth(barrel, 38)
    reg(barrel, 'SF_B_root', 'phos', G)
    gas = lathe_x('gas_tube', [(240.0, 0.0), (240.0, 2.3), (372.0, 2.3), (372.0, 0.0)], z0=11.0, seg=12)
    smooth(gas, 50)
    reg(gas, 'SF_B_root', 'phos', G)

    # birdcage flash hider: real slotted muzzle device with a through bore
    fh_prof = [(432.0, 0.0), (432.0, 9.8), (433.2, 11.0), (436.0, 11.8), (445.0, 11.8), (446.6, 11.0), (468.0, 11.0), (470.0, 10.0),
               (470.0, 5.7), (441.0, 5.7), (441.0, 0.0)]
    fh = lathe_x('flash_hider', fh_prof, seg=32)
    cutters = []
    for k, ang in enumerate((0.0, 52.0, -52.0, 104.0, -104.0)):
        cut = box(f'cut_slot{k}', 446.2, 464.6, -2.3, 2.3, 3.6, 14.0)
        cut.data.transform(rot_x(ang))
        cutters.append(cut)
    cutter = join(cutters, 'slots')
    boolean(fh, cutter)
    bevel(fh, 0.35, 1, 30)
    smooth(fh, 38)
    reg(fh, 'SF_B_root', 'phos', G)
    return barrel


# ── front sight base (A-frame) ──────────────────────────────────────────────────
def build_fsb():
    G = 'fsb'
    clamp_prof = [(-13.5, -19.0), (13.5, -19.0), (13.5, -12.0), (16.2, -3.0), (15.4, 8.0), (-15.4, 8.0), (-16.2, -3.0), (-13.5, -12.0)]
    clamp = prism_x('fsb_clamp', clamp_prof, 372.0, 408.0)
    bevel(clamp, 1.1, 2, 30)
    smooth(clamp, 34)
    reg(clamp, 'SF_B_root', 'phos', G)
    for x in (378.0, 402.0):
        b = lathe_axis('fsb_bolt', [(0, 3.6), (0.8, 3.6), (2.2, 3.0), (2.6, 0)], (x, 0, -19.0), (0, 0, -1), seg=16)
        smooth(b, 40)
        reg(b, 'SF_B_root', 'phos', G)

    tower_outline = [(374.0, 6.0), (379.0, 60.0), (382.0, 63.0), (396.0, 63.0), (398.0, 60.0), (406.0, 6.0)]
    tower = prism_y('fsb_tower', tower_outline, -9.5, 9.5)
    window = fillet_polyline([(383.0, 16.0), (387.5, 44.0), (392.5, 44.0), (398.5, 16.0)], 3.0, 4)
    boolean(tower, prism_y('cut_window', window, -14.0, 14.0))
    bevel(tower, 1.0, 2, 30)
    smooth(tower, 34)
    reg(tower, 'SF_B_root', 'phos', G)

    ear_outline = fillet_polyline([(378.5, 50.0), (380.5, 76.0), (383.0, 79.0), (394.0, 79.0), (396.0, 76.0), (400.0, 54.0), (397.0, 50.0)], 2.4, 3)
    for sy, nm in ((1, 'fsb_ear_l'), (-1, 'fsb_ear_r')):
        ear = prism_y(nm, ear_outline, sy * 8.2, sy * 12.2)
        bevel(ear, 0.9, 2, 30)
        smooth(ear, 34)
        reg(ear, 'SF_B_root', 'phos', G)

    pbase = lathe_axis('fsb_post_base', [(40.0, 4.6), (52.0, 4.6), (53.0, 3.4), (60.0, 3.4), (60.0, 0.0)], (388.0, 0, 0), (0, 0, 1), seg=18)
    smooth(pbase, 40)
    reg(pbase, 'SF_B_root', 'phos', G)
    post = box('fsb_post', 386.7, 389.3, -1.3, 1.3, 59.0, 64.5)
    tip = box('fsb_post_tip', 386.25, 389.75, -1.75, 1.75, 64.5, SIGHT_Z)
    p = join([post, tip], 'fsb_post')
    bevel(p, 0.3, 1, 30)
    smooth(p, 30)
    reg(p, 'SF_B_root', 'phos', G)

    lug_outline = fillet_polyline([(399.0, -10.5), (431.0, -10.5), (431.0, -17.5), (425.0, -18.5), (404.0, -18.5), (399.0, -16.0)], 1.6, 3)
    lug = prism_y('bayonet_lug', lug_outline, -5.2, 5.2)
    boolean(lug, box('cut_lug', 404.0, 428.0, -6.0, 6.0, -19.5, -15.2))
    bevel(lug, 0.8, 2, 30)
    smooth(lug, 34)
    reg(lug, 'SF_B_root', 'phos', G)

    sw = torus('fsb_swivel', (390.0, 0.0, -26.0), (0, 1, 0), 6.0, 2.1, seg_major=22, seg_minor=8)
    smooth(sw, 50)
    reg(sw, 'SF_B_root', 'steel', G)
    bracket = box('fsb_swivel_bracket', 387.5, 392.5, -4.0, 4.0, -22.5, -17.0)
    bevel(bracket, 0.8, 1, 30)
    reg(bracket, 'SF_B_root', 'phos', G)
    return clamp


# ── trigger group ───────────────────────────────────────────────────────────────
def build_trigger_group():
    G = 'trigger'
    blade = fillet_polyline([(57.0, -34.0), (69.0, -34.0), (68.2, -44.0), (64.5, -52.5), (59.5, -58.6), (56.6, -58.2), (60.2, -51.5), (63.2, -43.5),
                             (62.6, -34.0)], 2.0, 4)
    trig = prism_y('trigger_blade', blade, -3.0, 3.0)
    bevel(trig, 0.7, 2, 30)
    smooth(trig, 34)
    reg(trig, 'FB_M4_trigger', 'steel', G)

    path2 = fillet_polyline([(86.0, -42.0), (84.5, -59.5), (76.5, -68.0), (48.0, -68.0), (38.0, -62.5), (34.5, -50.0)], 7.0, 5)
    path = [(x, 0.0, z) for x, z in path2]
    guard = sweep_bar('trigger_guard', path, 9.6, 4.2, up_hint=(0, 1, 0), bevel_mm=1.0)
    smooth(guard, 36)
    reg(guard, 'SF_B_root', 'anod', G)

    # selector (left side): shaft, lever and end knob on bone FB_M4_selector
    shaft = lathe_axis('selector_shaft', [(0, 5.6), (2.0, 5.6), (3.0, 4.8), (4.2, 4.8), (4.2, 0.0)], (42.0, 14.0, -34.0), (0, 1, 0), seg=20)
    smooth(shaft, 38)
    reg(shaft, 'FB_M4_selector', 'steel', G)
    lever_pts = fillet_polyline([(42.0, -34.5), (54.0, -37.0), (66.0, -40.5), (69.5, -40.2), (68.5, -36.0), (54.0, -33.5), (42.0, -29.5)], 2.0, 3)
    lever = sweep_bar('selector_lever', [(x, 20.4, z) for x, z in lever_pts], 5.2, 3.4, up_hint=(0, 1, 0), bevel_mm=0.6)
    knob = lathe_axis('selector_knob', [(0, 3.6), (1.5, 3.6), (2.8, 3.0), (3.4, 0)], (69.0, 21.9, -40.0), (0, 1, 0), seg=16)
    smooth(knob, 40)
    lever = join([lever, knob], 'selector_lever')
    smooth(lever, 36)
    reg(lever, 'FB_M4_selector', 'steel', G)
    return trig


# ── charging handle, bolt carrier, dust cover ───────────────────────────────────
def build_bolt_group():
    G = 'bolt'
    shaft = prism_x('charging_shaft', rounded_rect(8.0, 3.2, 1.6, 3), -12.0, 34.0)
    move(shaft, 0, 0, 17.0)
    tbar_xz = fillet_polyline([(-26.0, 13.0), (-18.0, 12.0), (-8.0, 13.5), (-8.0, 19.5), (-18.0, 21.5), (-26.0, 20.0)], 2.5, 4)
    tbar = prism_y('charging_tbar', tbar_xz, -24.0, 24.0)
    handle = join([shaft, tbar], 'charging_handle')
    bevel(handle, 1.0, 2, 30)
    smooth(handle, 34)
    reg(handle, 'FB_M4_charge', 'anod', G)

    latch_outline = fillet_polyline([(-24.0, 13.0), (-21.0, 11.0), (-9.0, 12.0), (-6.0, 14.5), (-6.0, 19.5), (-9.0, 22.0), (-21.0, 22.5)], 2.0, 3)
    latch = prism_y('charging_latch', latch_outline, 22.0, 33.0)
    for k in range(4):
        boolean(latch, box('cut_ser', -20.0, -10.0, 24.5, 33.5, 15.2 + k * 1.8, 16.0 + k * 1.8))
    bevel(latch, 0.6, 1, 30)
    smooth(latch, 34)
    reg(latch, 'FB_M4_charge', 'steel', G)

    # bolt carrier seen through the open ejection port (right side, outer face at y = -12.6)
    csec = fillet_polyline([(-8.2, -11.2), (-11.2, -11.2), (-12.4, -10.0), (-12.6, -8.0), (-12.6, 8.0), (-12.4, 10.0), (-11.2, 11.2), (-8.2, 11.2)], 2.2, 3)
    carrier = prism_x('bolt_carrier', csec, 86.0, 148.0)
    bolt_head_obj = lathe_x('bolt_head', [(147.0, 0.0), (147.0, 6.4), (150.0, 6.4), (151.5, 5.8), (158.0, 5.8), (160.0, 5.0), (160.0, 0.0)], y0=-10.2, z0=0.5, seg=22)
    extractor = prism_x('bolt_extractor', [(-16.8, 1.4), (-16.8, 6.2), (-14.4, 6.8), (-14.4, 0.8)], 148.0, 161.0)
    campin = lathe_axis('bolt_campin', [(0, 2.8), (0.8, 2.8), (1.6, 2.3), (2.0, 0)], (138.0, -12.6, 6.0), (0, -1, 0), seg=14)
    carrier = join([carrier, bolt_head_obj, extractor, campin], 'bolt_carrier')
    bevel(carrier, 0.5, 1, 34)
    smooth(carrier, 36)
    reg(carrier, 'FB_M4_bolt', 'steel', G)

    # ejection port dust cover, in its open position (hinged at the front of the port)
    plate_outline = fillet_polyline([(92.0, -12.2), (157.0, -12.2), (157.0, -35.0), (152.0, -38.0), (96.0, -38.0), (92.0, -35.0)], 1.8, 3)
    plate = prism_y('dust_cover', plate_outline, -18.2, -16.0)
    rib = prism_y('dust_cover_rib', fillet_polyline([(100.0, -15.0), (150.0, -15.0), (150.0, -33.0), (100.0, -33.0)], 1.5, 3), -19.1, -18.0)
    hinge = lathe_axis('dust_cover_hinge', [(0, 1.9), (4.6, 1.9)], (157.8, -19.2, -11.2), (0, 1, 0), seg=14)
    cover = join([plate, rib, hinge], 'dust_cover')
    bevel(cover, 0.45, 1, 34)
    smooth(cover, 36)
    reg(cover, 'FB_M4_cover', 'steel', G)
    return handle


# ── magazine ────────────────────────────────────────────────────────────────────
MAG_R = 330.0


def mag_arc(theta, hd, hw, rib=0.0):
    """Tilted magazine section on the curved body (theta measured down from the magwell)."""
    R = MAG_R
    cx, cz = 126.0 + R, -24.0
    px = cx - R * math.cos(theta)
    pz = cz - R * math.sin(theta)
    nx, nz = math.cos(theta), -math.sin(theta)
    out = []
    for a, b in superellipse(hd, hw, 5.0, 36):
        if rib > 0.0 and abs(b) > 0.5 * hw:
            # two shallow pressed ribs along each side face
            b = b * (1.0 + rib * (math.exp(-((a - 13.0) / 5.0) ** 2) + math.exp(-((a + 13.0) / 5.0) ** 2)))
        out.append(Vector((px + nx * a, b, pz + nz * a)))
    return out


def mag_level(xc, z, hd, hw, r=5.0):
    """Horizontal magazine section (bottom part straightening into the floorplate)."""
    return [Vector((xc + a, b, z)) for a, b in superellipse(hd, hw, 5.0, 36)]


def build_magazine():
    G = 'mag'
    bone = 'FB_M4_mag'
    R = MAG_R
    rings = []
    s = -6.0
    body_end = 150.0
    while s <= body_end:
        theta = s / R
        ribs = 0.05 if 6.0 < s < 146.0 else 0.0
        rings.append(mag_arc(theta, 31.0, 12.2, ribs))
        s += 8.0
    # bottom 16 mm straightens: horizontal sections so the floorplate seats flat
    th = body_end / R
    px = 126.0 + R - R * math.cos(th)
    pz = -24.0 - R * math.sin(th)
    for dz, dx in ((0.0, 0.0), (5.5, 2.4), (11.0, 4.6), (16.0, 6.6)):
        rings.append(mag_level(px + dx, pz - dz, 31.0, 12.2))
    body = loft_sections('magazine', rings, cap=True)
    smooth(body, 44)
    reg(body, bone, 'mags', G)

    # floorplate: a horizontal slab wider than the body
    fx = px + 6.6
    fz = pz - 16.0
    frings = [mag_level(fx, fz + 1.0, 32.4, 13.2, 5.0),
              mag_level(fx, fz - 2.6, 34.4, 14.8, 5.0),
              mag_level(fx, fz - 5.2, 34.0, 14.4, 6.0),
              mag_level(fx, fz - 6.0, 32.6, 13.2, 6.0)]
    plate = loft_sections('mag_floorplate', frings, cap=True)
    bevel(plate, 0.8, 2, 32)
    smooth(plate, 34)
    reg(plate, bone, 'mags', G)
    return body, plate


# ── pistol grip ─────────────────────────────────────────────────────────────────
def build_grip():
    G = 'grip'
    angle = math.radians(24.0)
    d = Vector((-math.sin(angle), 0.0, -math.cos(angle)))       # down and back
    n = Vector((-math.cos(angle), 0.0, math.sin(angle)))        # rearward; -n is forward
    top = Vector((57.0, 0.0, -40.0))
    stations = [
        (-6.0, 22.0, 15.4), (0.0, 23.6, 16.0), (12.0, 22.8, 15.6), (26.0, 21.4, 15.2), (38.0, 22.0, 15.6),
        (52.0, 21.2, 16.0), (64.0, 21.6, 16.4), (78.0, 22.0, 16.8), (87.0, 22.6, 17.0), (92.0, 23.2, 17.4), (95.0, 22.2, 16.6),
    ]
    rings = []
    for s, hd, hw in stations:
        c = top + d * s
        ring = []
        for a, b in superellipse(hd, hw, 2.7, 32):
            front = max(0.0, a / hd)
            swell = 2.4 * math.exp(-((s - 33.0) / 10.0) ** 2) * front ** 2
            back = max(0.0, -a / hd)
            palm = 1.6 * math.exp(-((s - 62.0) / 18.0) ** 2) * back ** 2
            p = c + (-n) * (a + swell) + n * palm + Vector((0, 1, 0)) * b
            ring.append(p)
        rings.append(ring)
    grip = loft_sections('pistol_grip', rings, cap=True)
    smooth(grip, 46)
    reg(grip, 'SF_B_root', 'poly', G)
    return grip


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out_dir = ASSETS
    if '--out' in argv:
        out_dir = Path(argv[argv.index('--out') + 1])
    out_dir.mkdir(parents=True, exist_ok=True)

    C.reset_scene()
    build_upper()
    build_lower()
    build_stock()
    build_handguard()
    build_barrel()
    build_fsb()
    build_trigger_group()
    build_bolt_group()
    build_magazine()
    build_grip()

    inv = []
    for ob in PARTS:
        me = ob.data
        inv.append({'object': ob.name, 'bone': ob['fb_bone'], 'role': ob['fb_role'], 'group': ob['fb_group'],
                    'verts': len(me.vertices), 'faces': len(me.polygons)})
    (out_dir / 'geometry_inventory.json').write_text(json.dumps(inv, indent=1))
    tri = 0
    for ob in PARTS:
        ob.data.calc_loop_triangles()
        tri += len(ob.data.loop_triangles)
    print(f'FB_M4_BUILD objects={len(PARTS)} triangles={tri}')

    blend = out_dir / 'm4a1_geometry.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    print('FB_M4_BUILD saved', blend)


if __name__ == '__main__':
    main()
