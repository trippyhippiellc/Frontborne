#!/usr/bin/env python3
"""Builds the Frontborne sample soldier v2: a refined, higher-poly soldier in the LMA format.

Same 51-bone 3ds Max biped skeleton as the shipped Delta Force rig (sample_soldier/
delta_skeleton.json, read from sf_c_deltaforce_bone.lma), so every existing character
clip (motion/*.lma) drives it by bone name.  The mesh is built in the rig's bind pose
(the "holding a rifle" stance the real pieces are authored in), with clean UVs and
original procedural textures (camo, plate carrier, face, skin, helmet, pads, boots).

Python 3.12 standard library only.  Run from anywhere (soldier_parts.py beside this file
holds the mesh builder and the texture functions):

    python3 build_soldier.py [--out DIR] [--no-tex] [--no-export]

Writes into --out (default: this folder):
    frontborne_soldier_v2.lma           the skinned model (one mesh, 7 submeshes)
    fb_v2_camo.png ... fb_v2_boots.png  its 7 textures (PNG, generated here)
    frontborne_soldier_v2.json          stats, bones, materials, per-part triangle counts
    export/frontborne_soldier_v2.obj/.mtl/.gltf/.glb   for Blender
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from soldier_parts import *  # noqa: F401,F403
from soldier_parts import HERE, DEV, MODEL_NAME, TEX_SIZE, MATERIALS, MAT, TEXTURES, core, sm  # noqa: F401
from soldier_parts import _make_tex  # noqa: E402


def build(nodes):
    W = sm.bone_worlds(nodes)
    J = {n["name"]: W[i][3] for i, n in enumerate(nodes)}
    b = Body(nodes)
    up = (0.0, 1.0, 0.0)

    # ── Torso (camo shirt under the vest) ───────────────────────────────────────
    spine = [J["Bip01 Pelvis"], J["Bip01 Spine"], J["Bip01 Spine1"], J["Bip01 Spine2"], J["Bip01 Neck"]]
    torso_pts = [(0.6, 168.0, 0.5), J["Bip01 Pelvis"], (0.4, 210.0, 0.0), (-0.2, 222.0, -2.0), (-2.2, 244.0, -11.5),
                 (-5.4, 264.0, -24.1), (-8.2, 284.0, -37.0), (-10.0, 298.0, -45.0), (-10.4, 304.0, -46.5)]
    torso_r = [(34, 24), (41, 26), (34, 22), (33, 22), (39, 27), (44, 30), (46, 28), (40, 24), (20, 16)]
    torso_w = [[("Bip01 Pelvis", 1)], [("Bip01 Pelvis", 1)], [("Bip01 Pelvis", 0.35), ("Bip01 Spine", 0.65)],
               [("Bip01 Spine", 0.6), ("Bip01 Spine1", 0.4)], [("Bip01 Spine1", 0.7), ("Bip01 Spine2", 0.3)],
               [("Bip01 Spine2", 1)], [("Bip01 Spine2", 0.85), ("Bip01 Neck", 0.15)],
               [("Bip01 Spine2", 0.8), ("Bip01 Neck", 0.2)], [("Bip01 Neck", 0.7), ("Bip01 Spine2", 0.3)]]
    b.add_tube(CAMO, torso_pts, torso_r, torso_w, nu=20, sub=2, cap0=True, cap1=True,
               uv_scale=(2.0, 3.0), part="torso")

    # ── Plate carrier / tactical vest ───────────────────────────────────────────
    vest_pts = [(-0.1, 224.0, -3.0), (-1.6, 240.0, -10.5), (-4.2, 258.0, -21.5), (-6.8, 274.0, -32.5),
                (-8.8, 287.0, -39.5), (-9.8, 296.0, -44.0)]
    vest_r = [(35, 25.5), (41, 30), (46, 33.5), (49, 33), (48, 30), (41, 26)]
    vest_w = [[("Bip01 Spine1", 0.9), ("Bip01 Spine", 0.1)], [("Bip01 Spine1", 0.6), ("Bip01 Spine2", 0.4)],
              [("Bip01 Spine2", 0.8), ("Bip01 Spine1", 0.2)], [("Bip01 Spine2", 1)], [("Bip01 Spine2", 1)],
              [("Bip01 Spine2", 0.8), ("Bip01 Neck", 0.2)]]
    b.add_tube(VEST, vest_pts, vest_r, vest_w, nu=20, sub=2, cap0=True, cap1=True, power=2.6,
               uv_scale=(2.0, 1.5), part="vest")

    def vest_front(y):
        """Point on the vest's front surface at height y (interpolate the vest rings)."""
        for i in range(len(vest_pts) - 1):
            a, c = vest_pts[i], vest_pts[i + 1]
            if (a[1] <= y <= c[1]) or (c[1] <= y <= a[1]):
                t = (y - a[1]) / (c[1] - a[1]) if abs(c[1] - a[1]) > 1e-9 else 0.0
                pc = vlerp(a, c, t)
                rz = vest_r[i][1] + (vest_r[i + 1][1] - vest_r[i][1]) * t
                return pc, rz
        return vest_pts[-1], vest_r[-1][1]

    # Three magazine pouches across the lower chest, one admin pouch above them.
    sp2 = [("Bip01 Spine2", 1)]
    sp12 = [("Bip01 Spine1", 0.5), ("Bip01 Spine2", 0.5)]
    for px in (-25.0, -9.0, 7.0):
        pc, rz = vest_front(238.0)
        b.add_ellipsoid(VEST, (pc[0] + px, 238.0, pc[2] - rz - 1.5), (7.5, 5.5, 12.0), sp12,
                        axes=((1, 0, 0), (0, 0, 1), (0, 1, 0)), nu=12, nv=6, power=5.0, part="vest_pouches")
        b.add_ellipsoid(VEST, (pc[0] + px, 249.5, pc[2] - rz - 2.2), (7.8, 3.2, 4.0), sp12,
                        axes=((1, 0, 0), (0, 0, 1), (0, 1, 0)), nu=12, nv=5, power=5.0, part="vest_pouches")
    pc, rz = vest_front(266.0)
    b.add_ellipsoid(VEST, (pc[0] + 1.0, 266.0, pc[2] - rz - 1.8), (17.0, 5.0, 9.0), sp2,
                    axes=((1, 0, 0), (0, 0, 1), (0, 1, 0)), nu=14, nv=6, power=5.0, part="vest_pouches")
    # side pouches (cummerbund)
    for sx, yy in ((43.0, 240.0), (-49.0, 240.0)):
        pc, _rz = vest_front(yy)
        b.add_ellipsoid(VEST, (pc[0] + sx, yy, pc[2] + 2.0), (6.0, 15.0, 10.5), sp12,
                        axes=((1, 0, 0), (0, 0, 1), (0, 1, 0)), nu=12, nv=6, power=5.0, part="vest_side")
    # shoulder straps: front chest -> over the shoulder -> upper back
    for sx in (20.0, -30.0):
        strap = [(sx, 270.0, -59.0), (sx, 290.0, -54.0), (sx, 302.0, -37.0), (sx, 291.0, -13.0), (sx, 270.0, 0.0)]
        b.add_tube(VEST, strap, [(7.5, 3.6)] * 5, [sp2] * 5, nu=10, sub=2, cap0=True, cap1=True, power=3.0,
                   uv_scale=(0.6, 1.0), part="vest")
    # collar
    b.add_tube(CAMO, [(-10.0, 297.0, -44.5), (-10.6, 304.0, -47.0), (-10.9, 308.0, -48.2)],
               [(21.0, 17.5), (17.5, 16.0), (15.5, 15.0)],
               [[("Bip01 Spine2", 0.5), ("Bip01 Neck", 0.5)], [("Bip01 Neck", 1)], [("Bip01 Neck", 0.6), ("Bip01 Neck1", 0.4)]],
               nu=16, sub=2, cap0=False, cap1=False, part="collar")
    # duty belt
    b.add_ring(PADS, (0.3, 220.0, 0.0), 36.5, 25.5, 3.6, [("Bip01 Spine", 0.6), ("Bip01 Spine1", 0.4)], nu=24, nv=6,
               part="belt", power=2.4)

    # ── Neck and head ───────────────────────────────────────────────────────────
    head_up = vnorm(vsub(J["Bip01 HeadNub"], J["Bip01 Head"]))
    head_side = vnorm(vcross(head_up, (0.0, 0.0, -1.0)))
    head_front = vnorm(vcross(head_up, head_side))
    if head_front[2] > 0:
        head_front = vmul(head_front, -1.0)
        head_side = vmul(head_side, -1.0)
    hc = vadd(J["Bip01 Head"], vmul(head_up, 16.0))        # head centre
    b.add_tube(SKIN, [(-10.2, 300.0, -44.5), (-10.6, 306.0, -46.8), (-11.2, 313.0, -50.5)],
               [(13.0, 12.0), (12.0, 11.5), (12.5, 12.0)],
               [[("Bip01 Spine2", 0.4), ("Bip01 Neck", 0.6)], [("Bip01 Neck", 0.5), ("Bip01 Neck1", 0.5)],
                [("Bip01 Neck1", 0.5), ("Bip01 Head", 0.5)]], nu=14, sub=2, cap0=False, cap1=False, part="neck")

    def head_shape(th, ph):
        # narrower jaw/chin below the equator, full cranium above; slightly flatter face
        t = (math.sin(ph) + 1.0) * 0.5                 # 0 chin, 1 crown
        jaw = 0.72 + 0.28 * min(1.0, t / 0.40) if t < 0.40 else 1.0
        depth = 0.94 if math.sin(th) > 0 else 1.0      # th=90 deg is the face side
        return jaw, jaw * depth, 1.0

    def face_uv(u, v, p):
        d = vsub(p, hc)
        xr = vdot(d, head_side)
        yu = vdot(d, head_up)
        return (max(0.02, min(0.98, 0.5 + xr / 48.0)), max(0.02, min(0.98, 0.5 - yu / 62.0)))

    b.add_ellipsoid(FACE, hc, (21.8, 25.0, 30.5), [("Bip01 Head", 1)], axes=(head_side, head_front, head_up),
                    nu=24, nv=18, power=2.25, shape=head_shape, uvfun=face_uv, part="head")
    # nose, brows ridge, ears
    b.add_ellipsoid(SKIN, vadd(hc, vadd(vmul(head_front, 23.2), vmul(head_up, -2.0))), (4.4, 4.0, 5.6),
                    [("Bip01 Head", 1)], axes=(head_side, head_front, head_up), nu=10, nv=6, part="head_detail")
    b.add_ellipsoid(SKIN, vadd(hc, vadd(vmul(head_front, 20.5), vmul(head_up, 10.0))), (16.0, 4.0, 3.0),
                    [("Bip01 Head", 1)], axes=(head_side, head_front, head_up), nu=12, nv=5, part="head_detail")
    for s in (1.0, -1.0):
        b.add_ellipsoid(SKIN, vadd(hc, vadd(vmul(head_side, 21.0 * s), vadd(vmul(head_front, -3.0), vmul(head_up, -1.0)))),
                        (3.6, 6.0, 8.0), [("Bip01 Head", 1)], axes=(head_side, head_front, head_up),
                        nu=10, nv=6, part="head_detail")

    # ── Helmet (high-cut modern combat helmet with cover, band and chin strap) ──
    helm_c = vadd(hc, vadd(vmul(head_up, 7.0), vmul(head_front, -2.0)))
    hrx, hrz, hry = 27.5, 29.0, 27.5

    def helmet_fn(u, v):
        th = 2 * math.pi * u
        # rim is higher at the front (above the brow) and lower at the back and sides
        frontness = math.sin(th)                       # +1 at the face side (th = 90 deg)
        rim = -0.28 - 0.34 * (0.5 - 0.5 * frontness)  # phi of the rim, radians (-0.62 back .. -0.28 front)
        ear = abs(math.cos(th)) ** 4 * 0.10           # ear cut-outs ride a little higher at the sides
        phi_lo = rim + ear
        ph = phi_lo + (math.pi / 2 - phi_lo) * v
        cph, sph = math.cos(ph), math.sin(ph)
        p = vadd(helm_c, vadd(vmul(head_side, hrx * cph * math.cos(th)),
                              vadd(vmul(head_front, hrz * cph * math.sin(th)), vmul(head_up, hry * sph))))
        hint = vnorm(vadd(vmul(head_side, cph * math.cos(th) / hrx),
                          vadd(vmul(head_front, cph * math.sin(th) / hrz), vmul(head_up, sph / hry))))
        return p, hint

    def helmet_w(u, v):
        return [("Bip01 Head", 1)]

    def helmet_uv(u, v, p):
        return (u * 2.0, v)

    b.add_surface(HELMET, helmet_fn, helmet_w, 26, 12, True, uvfun=helmet_uv, part="helmet")
    # rim lip: a small torus following the helmet rim
    def rim_fn(u, v):
        th = 2 * math.pi * u
        frontness = math.sin(th)
        rim = -0.28 - 0.34 * (0.5 - 0.5 * frontness)
        ear = abs(math.cos(th)) ** 4 * 0.10
        ph = rim + ear
        cph, sph = math.cos(ph), math.sin(ph)
        radial = vnorm(vadd(vmul(head_side, math.cos(th)), vmul(head_front, math.sin(th))))
        base = vadd(helm_c, vadd(vmul(radial, (hrx + hrz) * 0.5 * cph), vmul(head_up, hry * sph)))
        ph2 = 2 * math.pi * v
        p = vadd(base, vadd(vmul(radial, 1.7 * math.cos(ph2)), vmul(head_up, 1.7 * math.sin(ph2))))
        return p, vnorm(vadd(vmul(radial, math.cos(ph2)), vmul(head_up, math.sin(ph2))))

    b.add_surface(HELMET, rim_fn, helmet_w, 26, 6, True, uv_scale=(2.0, 0.2), part="helmet_rim")
    # helmet band
    b.add_ring(PADS, vadd(helm_c, vmul(head_up, 5.0)), 28.2, 29.7, 1.9, [("Bip01 Head", 1)], nu=26, nv=5, part="helmet_band")
    # chin strap: both sides from the rim down around the jaw
    for s in (1.0, -1.0):
        st = [vadd(helm_c, vadd(vmul(head_side, 24.5 * s), vadd(vmul(head_front, -2.0), vmul(head_up, -4.0)))),
              vadd(hc, vadd(vmul(head_side, 19.0 * s), vadd(vmul(head_front, 2.0), vmul(head_up, -13.0)))),
              vadd(hc, vadd(vmul(head_side, 9.0 * s), vadd(vmul(head_front, 12.0), vmul(head_up, -27.0)))),
              vadd(hc, vadd(vmul(head_side, 0.0 * s), vadd(vmul(head_front, 15.5), vmul(head_up, -31.0))))]
        b.add_tube(PADS, st, [(2.2, 1.4)] * 4, [[("Bip01 Head", 1)]] * 4, nu=6, sub=2, cap0=True, cap1=True,
                   uv_scale=(0.3, 1.0), part="chin_strap")

    # ── Arms: deltoid caps, sleeves, elbow patches ──────────────────────────────
    for side, sn in (("L", 1.0), ("R", -1.0)):
        S = J[f"Bip01 {side} UpperArm"]
        E = J[f"Bip01 {side} Forearm"]
        Wr = J[f"Bip01 {side} Hand"]
        UA, FA, HN, CL = f"Bip01 {side} UpperArm", f"Bip01 {side} Forearm", f"Bip01 {side} Hand", f"Bip01 {side} Clavicle"
        # deltoid cap
        b.add_ellipsoid(CAMO, S, (18.5, 18.0, 18.0), [(UA, 0.8), (CL, 0.2)], nu=16, nv=10, part="shoulders")
        # upper arm + forearm as one tube through the elbow
        pts = [S, vlerp(S, E, 0.35), vlerp(S, E, 0.72), E, vlerp(E, Wr, 0.14), vlerp(E, Wr, 0.45), vlerp(E, Wr, 0.78), Wr]
        rr = [(17.0, 17.0), (16.0, 15.5), (14.2, 14.0), (13.4, 13.4), (14.0, 13.8), (13.2, 12.6), (11.0, 10.2), (9.8, 8.6)]
        ww = [[(UA, 0.85), (CL, 0.15)], [(UA, 1)], [(UA, 0.85), (FA, 0.15)], [(UA, 0.5), (FA, 0.5)],
              [(FA, 0.85), (UA, 0.15)], [(FA, 1)], [(FA, 1)], [(FA, 0.7), (HN, 0.3)]]
        b.add_tube(CAMO, pts, rr, ww, nu=16, sub=2, cap0=False, cap1=False, uv_scale=(1.2, 2.2), part="arms")
        # rolled cuff at the wrist
        cuffp = [vlerp(E, Wr, 0.86), vlerp(E, Wr, 0.94), vlerp(E, Wr, 1.0)]
        b.add_tube(CAMO, cuffp, [(11.6, 10.8), (11.8, 11.0), (10.8, 9.6)],
                   [[(FA, 0.85), (HN, 0.15)], [(FA, 0.75), (HN, 0.25)], [(FA, 0.7), (HN, 0.3)]],
                   nu=16, sub=2, cap0=False, cap1=False, uv_scale=(1.0, 0.4), part="arms")

    # ── Gloved hands with shaped fingers ────────────────────────────────────────
    for side, sn in (("L", 1.0), ("R", -1.0)):
        HN = f"Bip01 {side} Hand"
        Wr = J[HN]
        chain = {}
        for ch in ("Finger0", "Finger1", "Finger2"):
            names = [f"Bip01 {side} {ch}", f"Bip01 {side} {ch}1", f"Bip01 {side} {ch}2", f"Bip01 {side} {ch}Nub"]
            chain[ch] = [J[n] for n in names]
        bases = [chain[c][0] for c in ("Finger0", "Finger1", "Finger2")]
        palm_c = vlerp(Wr, vlerp(bases[1], bases[2], 0.5), 0.72)
        # palm: a rounded slab from the wrist to the knuckles
        palm_pts = [vlerp(Wr, palm_c, 0.15) + vmul(vnorm(vsub(bases[1], Wr)), -4.0), palm_c,
                    vlerp(palm_c, vlerp(bases[1], bases[2], 0.4), 0.85)]
        palm_pts = [vlerp(Wr, palm_c, -0.1), palm_c, vlerp(palm_c, vlerp(bases[1], bases[2], 0.45), 0.92)]
        b.add_tube(PADS, palm_pts, [(9.2, 5.4), (12.5, 6.2), (13.4, 5.6)],
                   [[(HN, 1)], [(HN, 1)], [(HN, 0.6), ("Bip01 " + side + " Finger1", 0.2), ("Bip01 " + side + " Finger2", 0.2)]],
                   nu=14, sub=2, cap0=True, cap1=True, power=3.2, uv_scale=(0.5, 0.6), part="hands")

        def add_finger(points, bones, radii, part="fingers"):
            pts = points
            rr = [(r, r * 0.92) for r in radii[:len(pts)]]
            ww = []
            for i, nm in enumerate(bones[:len(pts)]):
                if i == 0:
                    ww.append([(nm, 0.65), (HN, 0.35)])
                elif i == len(pts) - 1:
                    ww.append([(nm, 1)])
                else:
                    ww.append([(bones[i], 0.8), (bones[i - 1], 0.2)])
            b.add_tube(PADS, pts, rr, ww, nu=8, sub=1, cap0=True, cap1=True, uv_scale=(0.25, 0.5), part=part)

        # thumb and the two real finger chains
        bn0 = [f"Bip01 {side} Finger0", f"Bip01 {side} Finger01", f"Bip01 {side} Finger02", f"Bip01 {side} Finger0Nub"]
        bn1 = [f"Bip01 {side} Finger1", f"Bip01 {side} Finger11", f"Bip01 {side} Finger12", f"Bip01 {side} Finger1Nub"]
        bn2 = [f"Bip01 {side} Finger2", f"Bip01 {side} Finger21", f"Bip01 {side} Finger22", f"Bip01 {side} Finger2Nub"]
        add_finger(chain["Finger0"], bn0, [3.6, 3.4, 3.1, 2.7])
        add_finger(chain["Finger1"], bn1, [3.5, 3.3, 3.0, 2.6])
        add_finger(chain["Finger2"], bn2, [3.5, 3.3, 3.0, 2.6])
        # ring and little fingers: the middle chain slid sideways across the palm and shortened
        lat = vnorm(vsub(chain["Finger2"][0], chain["Finger1"][0]))
        for k, (shift, shrink, r0, r1) in enumerate(((6.8, 0.93, 3.2, 2.3), (13.0, 0.80, 2.9, 2.1))):
            base = chain["Finger2"][0]
            pts = [vadd(base, vmul(lat, shift))]
            for i in range(1, 4):
                d = vsub(chain["Finger2"][i], base)
                pts.append(vadd(vadd(base, vmul(d, shrink)), vmul(lat, shift * (1.0 - 0.10 * i))))
            add_finger(pts, bn2, [r0, r0 * 0.92, r0 * 0.84, r1])

    # ── Legs: trousers, knee pads, cargo pockets ────────────────────────────────
    for side, sn in (("L", 1.0), ("R", -1.0)):
        H = J[f"Bip01 {side} Thigh"]
        K = J[f"Bip01 {side} Calf"]
        A = J[f"Bip01 {side} Foot"]
        TH, CA, FT = f"Bip01 {side} Thigh", f"Bip01 {side} Calf", f"Bip01 {side} Foot"
        calf_axis = vnorm(vsub(K, A))                    # from ankle up the calf
        boot_top = vadd(A, vmul(calf_axis, 24.0))
        pts = [vadd(H, vmul(vsub(K, H), -0.10)), vlerp(H, K, 0.28), vlerp(H, K, 0.62), vlerp(H, K, 0.86), K,
               vlerp(K, A, 0.14), vlerp(K, A, 0.36), vlerp(K, A, 0.66), boot_top]
        rr = [(23.5, 23.0), (23.5, 22.5), (20.0, 19.0), (17.2, 16.6), (16.4, 16.0), (17.0, 16.4), (18.0, 17.2),
              (14.6, 14.0), (13.6, 13.2)]
        ww = [[(TH, 0.75), ("Bip01 Pelvis", 0.25)], [(TH, 1)], [(TH, 1)], [(TH, 0.72), (CA, 0.28)],
              [(TH, 0.5), (CA, 0.5)], [(CA, 0.85), (TH, 0.15)], [(CA, 1)], [(CA, 1)], [(CA, 0.75), (FT, 0.25)]]
        b.add_tube(CAMO, pts, rr, ww, nu=18, sub=2, cap0=False, cap1=False, uv_scale=(2.0, 2.6), part="legs")
        # cargo pocket on the outside of the thigh
        out = vnorm((sn * 1.0, 0.0, -0.15))
        pc = vlerp(H, K, 0.52)
        b.add_ellipsoid(CAMO, vadd(pc, vmul(out, 19.5)), (5.5, 12.0, 14.0), [(TH, 1)],
                        axes=(out, (0, 0, 1), (0, 1, 0)), nu=12, nv=6, power=4.5, part="cargo_pockets")
        b.add_ellipsoid(CAMO, vadd(vadd(pc, vmul(out, 22.0)), (0, 6.0, 0)), (3.6, 12.5, 3.0), [(TH, 1)],
                        axes=(out, (0, 0, 1), (0, 1, 0)), nu=10, nv=5, power=4.5, part="cargo_pockets")
        # knee pad: shell over the knee, tilted to the leg's front
        tdir = vnorm(vsub(A, K))
        kr, kf = frame_of(tdir)
        if kf[2] > 0:
            kf = vmul(kf, -1.0)                          # kf points forward (-Z)
        b.add_ellipsoid(PADS, vadd(K, vadd(vmul(kf, 10.5), vmul(kr, 1.0))), (13.0, 6.5, 15.5),
                        [(CA, 0.7), (TH, 0.3)], axes=(kr, kf, vnorm(vsub(K, H))), nu=16, nv=8, power=2.6, part="knee_pads")
        b.add_ellipsoid(PADS, vadd(K, vadd(vmul(kf, 16.5), vmul(kr, 1.0))), (7.0, 2.4, 7.0),
                        [(CA, 0.7), (TH, 0.3)], axes=(kr, kf, vnorm(vsub(K, H))), nu=12, nv=5, power=2.4, part="knee_pads")
        # straps above and below the knee
        for t, wts in ((0.20, [(TH, 0.8), (CA, 0.2)]), (0.78, [(CA, 1)])):
            a = vlerp(K, H, t) if t < 0.5 else vlerp(K, A, (t - 0.5) * 2.2)
            rad = 16.8 if t < 0.5 else 15.5
            kr2, kf2 = frame_of(vnorm(vsub(A, K)))
            b.add_ring(PADS, a, rad, rad + 0.5, 1.8, wts, nu=18, nv=5, part="knee_straps")

    # ── Boots ───────────────────────────────────────────────────────────────────
    for side, sn in (("L", 1.0), ("R", -1.0)):
        A = J[f"Bip01 {side} Foot"]
        T = J[f"Bip01 {side} Toe0"]
        TN = J[f"Bip01 {side} Toe0Nub"]
        FT, TO, CA = f"Bip01 {side} Foot", f"Bip01 {side} Toe0", f"Bip01 {side} Calf"
        K = J[f"Bip01 {side} Calf"]
        calf_axis = vnorm(vsub(K, A))
        boot_top = vadd(A, vmul(calf_axis, 25.0))
        # shaft: boot top -> ankle -> heel body
        fdir = vnorm((T[0] - A[0], 0.0, T[2] - A[2]))
        heel_c = vadd(vadd(vmul(fdir, -17.0), A), (0.0, -16.0, 0.0))
        heel_c = (heel_c[0], 11.0, heel_c[2])
        shaft = [boot_top, vadd(A, vmul(calf_axis, 10.0)), vadd(A, (0.0, 4.0, 0.0)), heel_c]
        b.add_tube(BOOTS, shaft, [(14.6, 14.2), (14.6, 14.4), (14.0, 15.5), (12.5, 11.0)],
                   [[(CA, 0.6), (FT, 0.4)], [(FT, 1)], [(FT, 1)], [(FT, 1)]], nu=16, sub=2, cap0=True, cap1=True,
                   uv_scale=(1.2, 1.0), part="boots")
        # boot cuff at the top
        b.add_ring(BOOTS, boot_top, 15.0, 14.6, 2.0, [(CA, 0.6), (FT, 0.4)], nu=18, nv=5, part="boots")
        # foot: heel -> instep -> ball -> toe box
        mid = vadd(vadd(vmul(fdir, 2.0), A), (0.0, -17.0, 0.0))
        ball = (T[0], 9.5, T[2])
        toe = vadd(T, vmul(fdir, 9.0))
        toe = (toe[0], 8.2, toe[2])
        foot_pts = [heel_c, (mid[0], 9.0, mid[2]), ball, toe]
        b.add_tube(BOOTS, foot_pts, [(12.0, 9.0), (13.0, 10.5), (13.6, 9.6), (9.8, 7.0)],
                   [[(FT, 1)], [(FT, 1)], [(FT, 0.6), (TO, 0.4)], [(TO, 1)]], nu=16, sub=2, cap0=True, cap1=True,
                   power=2.6, uv_scale=(1.0, 1.0), part="boots")
        # sole: a flat slab under the foot
        sole_pts = [vadd(heel_c, (0, -5.2, 0)), (mid[0], 3.2, mid[2]), (ball[0], 2.6, ball[2]), vadd(toe, (0, -0.8, 0))]
        b.add_tube(BOOTS, sole_pts, [(12.4, 2.8), (13.6, 3.2), (14.0, 2.8), (10.2, 2.2)],
                   [[(FT, 1)], [(FT, 1)], [(FT, 0.6), (TO, 0.4)], [(TO, 1)]], nu=14, sub=2, cap0=True, cap1=True,
                   power=3.4, uv_scale=(1.0, 0.25), part="boots")

    return b


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = HERE
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
    out.mkdir(parents=True, exist_ok=True)
    skel = json.loads((HERE / "delta_skeleton.json").read_text(encoding="utf-8"))
    nodes = skel["nodes"]
    body = build(nodes)
    mesh_node_name = MODEL_NAME
    node_index = len(nodes)
    all_nodes = [dict(n) for n in nodes] + [{"name": mesh_node_name, "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)}]
    mesh = body.finish(node_index)
    model = {
        "kind": "LMA", "nodes": all_nodes,
        "materials": [{"name": name, "layers": [layer] if layer else []} for name, layer in MATERIALS],
        "meshes": [mesh], "motion": [],
    }
    blob = sm.write_model(model)

    # textures
    if "--no-tex" not in argv:
        for stem, fn in TEXTURES.items():
            (out / f"{stem}.png").write_bytes(_make_tex(fn))
    (out / f"{MODEL_NAME}.lma").write_bytes(blob)

    # read back with the game-loader mirror to report what the file really holds
    back = core.read_model_bytes(blob)
    stats = core.model_stats(back)
    doc = {
        "name": MODEL_NAME, "format": "LMA", "bytes": len(blob), "stats": stats,
        "triangles_by_part": dict(sorted(body.part_tris.items(), key=lambda kv: -kv[1])),
        "materials": [{"index": i, "name": n, "layer": l, "texture": (f"{l}.png" if l else None)} for i, (n, l) in enumerate(MATERIALS)],
        "bones": [n["name"] for n in all_nodes],
        "mesh_node": mesh_node_name,
        "original_vertices": mesh["original_vertices"],
        "notes": "Sample only. Same 51-bone skeleton as sf_c_deltaforce_bone.lma; not used in-game by default.",
    }
    (out / f"{MODEL_NAME}.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")

    # OBJ / MTL / glTF / GLB for Blender
    exp = out / "export"
    if "--no-export" not in argv:
        import sfgeo
        scale = core.FORCE_CM_PER_UNIT / 100.0
        sfgeo.export_obj(back, exp, MODEL_NAME, scale)
        tex_uris = {i: f"fb_v2_{n[4:]}.png" for i, (n, l) in enumerate(MATERIALS) if l}
        # material order in the exported OBJ follows the model's material table
        uris = {}
        for i, (n, l) in enumerate(MATERIALS):
            if l:
                uris[i] = f"{l}.png"
        g1, g2 = sfgeo.export_gltf(back, exp, MODEL_NAME, scale, uris)
        for stem in TEXTURES:
            src = out / f"{stem}.png"
            if src.is_file():
                (exp / f"{stem}.png").write_bytes(src.read_bytes())
    print(f"wrote {out / (MODEL_NAME + '.lma')} ({len(blob)} bytes): {stats['vertices']} vertices, {stats['triangles']} triangles, "
          f"{stats['nodes']} nodes, {stats['materials']} materials, {stats['submeshes']} submeshes")
    for part, tris in sorted(body.part_tris.items(), key=lambda kv: -kv[1]):
        print(f"  {part:<14s} {tris:5d} tris")
    return 0


if __name__ == "__main__":
    sys.exit(main())
