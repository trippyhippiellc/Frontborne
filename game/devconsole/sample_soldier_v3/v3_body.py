"""Sample soldier v3: one modern body on the 51-bone Delta biped, plus the gear sets that
make the four operator looks (standard infantry, light recon, heavy assault, urban SWAT).

Geometry only; textures live in v3_textures.py and share the atlas rectangles defined there.

Python 3.12 standard library only.
"""
from __future__ import annotations

import math

import v3_textures as tx
from v3_lib import (Body, clamp01, frame_of, sm, vadd, vcross, vdot, vlen, vlerp, vmul, vnorm, vsub)

# ── Look definitions ────────────────────────────────────────────────────────────
LOOKS = {
    "standard": {
        "title": "Standard infantry (soldier v3)",
        "model": "frontborne_soldier_v3",
        "prefix": "fb_std",
        "seed": 101,
        "hat": None, "face_shield": False, "goggles": False, "pauldrons": False,
        "vest": "plate", "sleeves": "long",
    },
    "recon": {
        "title": "Light recon operator",
        "model": "frontborne_recon_v3",
        "prefix": "fb_rec",
        "seed": 211,
        "hat": "boonie", "face_shield": False, "goggles": False, "pauldrons": False,
        "vest": "chest", "sleeves": "long",
    },
    "heavy": {
        "title": "Heavy assault operator",
        "model": "frontborne_heavy_v3",
        "prefix": "fb_hvy",
        "seed": 307,
        "hat": None, "face_shield": True, "goggles": False, "pauldrons": True,
        "vest": "bulk", "sleeves": "long",
    },
    "urban": {
        "title": "Urban SWAT operator",
        "model": "frontborne_urban_v3",
        "prefix": "fb_urb",
        "seed": 409,
        "hat": None, "face_shield": False, "goggles": True, "pauldrons": False,
        "vest": "plate", "sleeves": "short",
    },
}
LOOK_ORDER = ("standard", "recon", "heavy", "urban")

# Material keys in table order for every look (index 0 is the empty placeholder).
MAT_KEYS = ("camo", "camo_dirty", "vest", "face", "skin", "helmet", "pads", "boots")
SHARED_KEYS = ("face", "skin", "pads", "boots")


def materials_for(look):
    cfg = LOOKS[look]
    p = cfg["prefix"]
    mats = [("EMFX Default", None)]
    for k in MAT_KEYS:
        stem = ("fb_v3_" + k) if k in SHARED_KEYS else (p + "_" + k)
        mats.append((stem, stem))
    if cfg["face_shield"]:
        stem = p + "_visor"
        mats.append((stem, stem))
    return mats


def _sheet(rect, a, b):
    return (rect[0] + (rect[2] - rect[0]) * a, rect[1] + (rect[3] - rect[1]) * b)


def _uv_front(rect):
    """Ellipsoid UV that puts the outward face (u=0.25) in the middle of `rect`, upright."""
    def f(u, v, p):
        lu = abs(((u - 0.25 + 0.5) % 1.0) - 0.5) * 2.0
        return _sheet(rect, lu, 1.0 - v)
    return f


def _uv_rect(rect, su=1.0, sv=1.0):
    def f(u, v, p):
        return _sheet(rect, (u * su) % 1.0, (v * sv) % 1.0)
    return f


# ── Body ────────────────────────────────────────────────────────────────────────
def build(nodes, look="standard"):
    cfg = LOOKS[look]
    mats = materials_for(look)
    M = {k: i + 1 for i, k in enumerate(MAT_KEYS)}
    b = Body(nodes, mats)
    W = sm.bone_worlds(nodes)
    J = {n["name"]: W[i][3] for i, n in enumerate(nodes)}
    CAMO, CAMO_D, VEST, FACE, SKIN, HELMET, PADS, BOOTS = (M[k] for k in MAT_KEYS)
    EXTRA = (len(MAT_KEYS) + 1) if cfg["face_shield"] else None

    up = (0.0, 1.0, 0.0)

    # ── Torso: tapered waist, fuller chest, sloping traps, longer neck ──────────
    torso = [
        # (x, y, z, rx, rz, weights)
        (0.6, 158.0, 2.0, 31.5, 22.5, [("Bip01 Pelvis", 1)]),
        (0.6, 170.0, 1.5, 34.0, 24.0, [("Bip01 Pelvis", 1)]),
        (0.6, 186.8, 1.0, 35.5, 25.0, [("Bip01 Pelvis", 0.85), ("Bip01 Spine", 0.15)]),
        (0.2, 200.0, -0.5, 33.0, 23.5, [("Bip01 Pelvis", 0.35), ("Bip01 Spine", 0.65)]),
        (-0.2, 212.0, -2.0, 30.0, 21.5, [("Bip01 Spine", 0.7), ("Bip01 Spine1", 0.3)]),
        (-0.9, 226.0, -6.5, 32.5, 23.0, [("Bip01 Spine1", 0.65), ("Bip01 Spine", 0.2), ("Bip01 Spine2", 0.15)]),
        (-2.2, 242.0, -13.5, 37.5, 25.5, [("Bip01 Spine1", 0.5), ("Bip01 Spine2", 0.5)]),
        (-5.4, 258.0, -22.0, 42.5, 28.0, [("Bip01 Spine2", 0.85), ("Bip01 Spine1", 0.15)]),
        (-7.5, 272.0, -30.5, 45.5, 29.0, [("Bip01 Spine2", 1)]),
        (-8.9, 284.0, -37.5, 45.0, 28.0, [("Bip01 Spine2", 0.9), ("Bip01 Neck", 0.1)]),
        (-9.8, 294.0, -42.5, 40.0, 25.5, [("Bip01 Spine2", 0.8), ("Bip01 Neck", 0.2)]),
        (-10.3, 301.0, -45.5, 30.0, 21.5, [("Bip01 Spine2", 0.55), ("Bip01 Neck", 0.45)]),
        (-10.6, 306.0, -47.5, 19.0, 16.5, [("Bip01 Neck", 0.8), ("Bip01 Spine2", 0.2)]),
    ]
    b.add_tube(CAMO, [t[:3] for t in torso], [(t[3], t[4]) for t in torso], [t[5] for t in torso],
               nu=28, sub=1, cap0=True, cap1=True, power=2.3, uv_scale=(1.0, 2.4), part="torso")

    # ── Neck (longer, visible from the collar to the jaw) ───────────────────────
    npts = [(-9.9, 296.0, -43.0), (-10.5, 303.0, -46.0), (-11.0, 308.5, -48.6), (-11.5, 313.5, -51.2)]
    nrr = [(15.5, 14.5), (12.9, 12.3), (12.2, 11.8), (13.0, 12.6)]
    nww = [[("Bip01 Spine2", 0.45), ("Bip01 Neck", 0.55)], [("Bip01 Neck", 0.6), ("Bip01 Neck1", 0.4)],
           [("Bip01 Neck1", 0.55), ("Bip01 Head", 0.45)], [("Bip01 Head", 0.8), ("Bip01 Neck1", 0.2)]]
    b.add_tube(SKIN, npts, nrr, nww, nu=16, sub=1, cap0=False, cap1=False, uv_scale=(1.5, 1.2), part="neck")

    # ── Head, face, ears, nose, brow ────────────────────────────────────────────
    head_up = vnorm(vsub(J["Bip01 HeadNub"], J["Bip01 Head"]))
    head_side = vnorm(vcross(head_up, (0.0, 0.0, -1.0)))
    head_front = vnorm(vcross(head_up, head_side))
    if head_front[2] > 0:
        head_front = vmul(head_front, -1.0)
        head_side = vmul(head_side, -1.0)
    hc = vadd(J["Bip01 Head"], vmul(head_up, 16.0))

    def head_shape(th, ph):
        t = (math.sin(ph) + 1.0) * 0.5
        jaw = 0.62 + 0.38 * min(1.0, t / 0.44) if t < 0.44 else 1.0
        depth = 0.94 if math.sin(th) > 0 else 1.0
        return jaw, jaw * depth, 1.0

    def face_uv(u, v, p):
        d = vsub(p, hc)
        xr = vdot(d, head_side)
        yu = vdot(d, head_up)
        return (max(0.02, min(0.98, 0.5 + xr / 46.0)), max(0.02, min(0.98, 0.5 - yu / 64.0)))

    b.add_ellipsoid(FACE, hc, (21.2, 24.8, 30.5), [("Bip01 Head", 1)], axes=(head_side, head_front, head_up),
                    nu=28, nv=20, power=2.25, shape=head_shape, uvfun=face_uv, part="head")
    # nose: samples the painted nose region of the face texture so it blends with the face
    def face_part_uv(cu, cv, yu0):
        def f(u, v, p):
            d = vsub(p, hc)
            xr = vdot(d, head_side)
            yu = vdot(d, head_up)
            return (max(0.02, min(0.98, cu + xr / 46.0)), max(0.02, min(0.98, cv - (yu - yu0) / 64.0)))
        return f

    b.add_ellipsoid(FACE, vadd(hc, vadd(vmul(head_front, 22.2), vmul(head_up, -2.4))), (3.6, 3.8, 5.4),
                    [("Bip01 Head", 1)], axes=(head_side, head_front, head_up), nu=12, nv=8, power=2.2,
                    uvfun=face_part_uv(0.5, 0.535, -2.4), part="head")
    # brow ridge: samples the painted brow region
    b.add_ellipsoid(FACE, vadd(hc, vadd(vmul(head_front, 20.6), vmul(head_up, 9.8))), (15.0, 3.2, 2.8),
                    [("Bip01 Head", 1)], axes=(head_side, head_front, head_up), nu=14, nv=6, power=2.4,
                    uvfun=face_part_uv(0.5, 0.378, 9.8), part="head")
    for s in (1.0, -1.0):
        b.add_ellipsoid(SKIN, vadd(hc, vadd(vmul(head_side, 20.8 * s), vadd(vmul(head_front, -3.5), vmul(head_up, -1.0)))),
                        (3.4, 5.5, 8.0), [("Bip01 Head", 1)], axes=(head_side, head_front, head_up),
                        nu=10, nv=6, part="head")

    # ── Shoulders: trapezius yoke + deltoid caps ────────────────────────────────
    arm_info = {}
    for side, sn in (("L", 1.0), ("R", -1.0)):
        S = J[f"Bip01 {side} UpperArm"]
        E = J[f"Bip01 {side} Forearm"]
        Wr = J[f"Bip01 {side} Hand"]
        CL = J[f"Bip01 {side} Clavicle"]
        UA, FA, HN, CLN = f"Bip01 {side} UpperArm", f"Bip01 {side} Forearm", f"Bip01 {side} Hand", f"Bip01 {side} Clavicle"
        arm_info[side] = (S, E, Wr, sn, UA, FA, HN, CLN)
        # trapezius / shoulder slope
        mid = vadd(vlerp(CL, S, 0.45), (0.0, 6.0, 0.0))
        b.add_ellipsoid(CAMO, mid, (15.0, 16.5, 11.5), [(CLN, 0.55), (UA, 0.25), ("Bip01 Spine2", 0.2)],
                        nu=14, nv=8, power=2.2, part="shoulders")
        # deltoid cap
        b.add_ellipsoid(CAMO, S, (19.2, 19.2, 19.8), [(UA, 0.82), (CLN, 0.18)], nu=18, nv=10, power=2.2,
                        part="shoulders")
        if cfg["pauldrons"]:
            # heavy look: layered shoulder armour plates over the deltoid
            out = vnorm(vsub(S, CL))
            b.add_ellipsoid(PADS, vadd(S, vadd(vmul(out, 6.0), (0.0, 6.0, 0.0))), (17.5, 17.0, 13.0),
                            [(UA, 0.8), (CLN, 0.2)], axes=(head_side, head_front, up), nu=16, nv=8, power=2.6,
                            uv_rect=tx.P_RUBBER, part="pauldrons")
            b.add_ellipsoid(PADS, vadd(S, vadd(vmul(out, 9.0), (0.0, 10.0, 0.0))), (12.0, 11.5, 6.0),
                            [(UA, 0.8), (CLN, 0.2)], axes=(head_side, head_front, up), nu=14, nv=6, power=2.6,
                            uv_rect=tx.P_RUBBER, part="pauldrons")

    # ── Arms: sleeves (long or short), elbow pads, gauntlet cuffs ───────────────
    for side in ("L", "R"):
        S, E, Wr, sn, UA, FA, HN, CLN = arm_info[side]
        seg = [0.0, 0.18, 0.40, 0.62, 0.82, 1.0, 1.15, 1.35, 1.60, 1.82, 2.0]
        # parameter t: 0 at shoulder, 1 at elbow, 2 at wrist
        def arm_pt(t):
            return vlerp(S, E, t) if t <= 1.0 else vlerp(E, Wr, t - 1.0)
        rr = [(19.0, 18.6), (17.8, 17.2), (16.6, 16.0), (15.4, 14.8), (14.4, 13.8), (13.8, 13.2),
              (14.4, 13.8), (13.8, 13.2), (12.4, 11.8), (11.2, 10.6), (10.0, 9.2)]
        ww = [[(UA, 0.85), (CLN, 0.15)], [(UA, 1)], [(UA, 1)], [(UA, 0.9), (FA, 0.1)], [(UA, 0.7), (FA, 0.3)],
              [(UA, 0.5), (FA, 0.5)], [(FA, 0.85), (UA, 0.15)], [(FA, 1)], [(FA, 1)], [(FA, 1)],
              [(FA, 0.72), (HN, 0.28)]]
        pts = [arm_pt(t) for t in seg]
        if cfg["sleeves"] == "short":
            # rolled sleeve to just past the elbow, then bare forearm
            b.add_tube(CAMO, pts[:4], rr[:4], ww[:4], nu=20, sub=1, cap0=False, cap1=False, power=2.1,
                       uv_scale=(1.2, 2.2), part="arms")
            cuff_pts = [arm_pt(0.60), arm_pt(0.70), arm_pt(0.78)]
            b.add_tube(CAMO, cuff_pts, [(16.0, 15.4), (16.8, 16.1), (15.6, 15.0)],
                       [[(UA, 0.85), (FA, 0.15)], [(UA, 0.65), (FA, 0.35)], [(UA, 0.55), (FA, 0.45)]],
                       nu=20, sub=1, cap0=False, cap1=False, power=2.1, uv_scale=(1.2, 0.5), part="arms")
            b.add_tube(SKIN, pts[4:], rr[4:], ww[4:], nu=18, sub=1, cap0=False, cap1=False, power=2.1,
                       uv_scale=(1.4, 1.6), part="arms")
        else:
            b.add_tube(CAMO, pts, rr, ww, nu=20, sub=1, cap0=False, cap1=False, power=2.1,
                       uv_scale=(1.2, 2.2), part="arms")
            # dirty rolled cuff at the wrist
            cpts = [vlerp(E, Wr, 0.84), vlerp(E, Wr, 0.93), Wr]
            b.add_tube(CAMO_D, cpts, [(11.4, 10.8), (12.1, 11.4), (10.8, 10.0)],
                       [[(FA, 0.86), (HN, 0.14)], [(FA, 0.78), (HN, 0.22)], [(FA, 0.7), (HN, 0.3)]],
                       nu=20, sub=1, cap0=False, cap1=False, power=2.1, uv_scale=(1.2, 0.4), part="arms")
        # elbow pad on the outside of the elbow
        elbow_out = vnorm(vsub(E, vlerp(S, Wr, 0.5)))
        along = vnorm(vsub(Wr, S))
        across = vnorm(vcross(along, elbow_out))
        b.add_ellipsoid(PADS, vadd(E, vmul(elbow_out, 10.5)), (9.0, 3.4, 8.5),
                        [(FA, 0.55), (UA, 0.45)], axes=(across, elbow_out, along), nu=14, nv=8, power=2.6,
                        uv_rect=tx.P_RUBBER, part="elbow_pads")

    # ── Gloved hands with knuckle plates ────────────────────────────────────────
    for side in ("L", "R"):
        S, E, Wr, sn, UA, FA, HN, CLN = arm_info[side]
        chain = {}
        for ch in ("Finger0", "Finger1", "Finger2"):
            names = [f"Bip01 {side} {ch}", f"Bip01 {side} {ch}1", f"Bip01 {side} {ch}2", f"Bip01 {side} {ch}Nub"]
            chain[ch] = [J[n] for n in names]
        bases = [chain[c][0] for c in ("Finger0", "Finger1", "Finger2")]
        knuckle = vlerp(bases[1], bases[2], 0.5)
        dh = vnorm(vsub(knuckle, Wr))
        hw = vnorm(vsub(bases[2], bases[1]))
        pn = vnorm(vcross(hw, dh))
        palm_pts = [vadd(Wr, vmul(dh, -2.0)), vlerp(Wr, knuckle, 0.45), vlerp(Wr, knuckle, 0.85), vadd(knuckle, vmul(dh, 1.0))]
        b.add_tube(PADS, palm_pts, [(5.0, 9.0), (5.8, 11.6), (5.6, 12.6), (5.0, 12.0)],
                   [[(HN, 1)], [(HN, 1)], [(HN, 0.7), (f"Bip01 {side} Finger1", 0.15), (f"Bip01 {side} Finger2", 0.15)],
                    [(HN, 0.2), (f"Bip01 {side} Finger1", 0.4), (f"Bip01 {side} Finger2", 0.4)]],
                   nu=16, sub=1, cap0=True, cap1=True, power=3.2, uv_rect=tx.P_GLOVE, part="hands", ref=hw)
        # knuckle guard plate on the back of the hand
        b.add_ellipsoid(PADS, vadd(vlerp(Wr, knuckle, 0.92), vmul(pn, 4.8)), (9.6, 2.2, 6.2),
                        [(HN, 0.7), (f"Bip01 {side} Finger1", 0.15), (f"Bip01 {side} Finger2", 0.15)],
                        axes=(hw, pn, dh), nu=14, nv=6, power=3.0, uv_rect=tx.P_RUBBER, part="hands")

        def add_finger(points, bones, radii, part="fingers"):
            nth = [(r, r * 0.92) for r in radii[:len(points)]]
            ww = []
            for i, nm in enumerate(bones[:len(points)]):
                if i == 0:
                    ww.append([(nm, 0.6), (HN, 0.4)])
                elif i == len(points) - 1:
                    ww.append([(nm, 1)])
                else:
                    ww.append([(nm, 0.8), (bones[i - 1], 0.2)])
            b.add_tube(PADS, points, nth, ww, nu=8, sub=1, cap0=True, cap1=True, uv_rect=tx.P_GLOVE,
                       uv_scale=(0.35, 0.35), part=part)

        bn0 = [f"Bip01 {side} Finger0", f"Bip01 {side} Finger01", f"Bip01 {side} Finger02", f"Bip01 {side} Finger0Nub"]
        bn1 = [f"Bip01 {side} Finger1", f"Bip01 {side} Finger11", f"Bip01 {side} Finger12", f"Bip01 {side} Finger1Nub"]
        bn2 = [f"Bip01 {side} Finger2", f"Bip01 {side} Finger21", f"Bip01 {side} Finger22", f"Bip01 {side} Finger2Nub"]
        add_finger(chain["Finger0"], bn0, [3.4, 3.2, 2.9, 2.5])
        add_finger(chain["Finger1"], bn1, [3.3, 3.1, 2.8, 2.4])
        add_finger(chain["Finger2"], bn2, [3.3, 3.1, 2.8, 2.4])
        lat = vnorm(vsub(chain["Finger2"][0], chain["Finger1"][0]))
        for shift, shrink, r0, r1 in ((6.8, 0.93, 3.0, 2.2), (13.0, 0.80, 2.7, 2.0)):
            base = chain["Finger2"][0]
            fp = [vadd(base, vmul(lat, shift))]
            for i in range(1, 4):
                d = vsub(chain["Finger2"][i], base)
                fp.append(vadd(vadd(base, vmul(d, shrink)), vmul(lat, shift * (1.0 - 0.10 * i))))
            add_finger(fp, bn2, [r0, r0 * 0.92, r0 * 0.84, r1])

    # ── Legs: full thighs and calves, cloth folds, cargo pockets, knee pads ─────
    for side, sn in (("L", 1.0), ("R", -1.0)):
        H = J[f"Bip01 {side} Thigh"]
        K = J[f"Bip01 {side} Calf"]
        A = J[f"Bip01 {side} Foot"]
        TH, CA, FT = f"Bip01 {side} Thigh", f"Bip01 {side} Calf", f"Bip01 {side} Foot"
        # (leg part 0=H->K 1=K->A, t, rx, rz, weights)
        spec = [
            (0, -0.10, 24.4, 23.8, [(TH, 0.72), ("Bip01 Pelvis", 0.28)]),
            (0, 0.08, 25.6, 24.8, [(TH, 1)]),
            (0, 0.19, 26.2, 25.2, [(TH, 1)]),
            (0, 0.31, 24.4, 23.4, [(TH, 1)]),
            (0, 0.45, 23.0, 21.8, [(TH, 0.93), (CA, 0.07)]),
            (0, 0.58, 21.2, 20.0, [(TH, 0.84), (CA, 0.16)]),
            (0, 0.72, 19.4, 18.4, [(TH, 0.72), (CA, 0.28)]),
            (0, 0.86, 18.2, 17.4, [(TH, 0.6), (CA, 0.4)]),
            (0, 1.00, 17.5, 16.7, [(TH, 0.5), (CA, 0.5)]),
            (1, 0.08, 18.4, 17.4, [(CA, 0.85), (TH, 0.15)]),
            (1, 0.20, 19.9, 18.7, [(CA, 1)]),
            (1, 0.33, 18.6, 17.4, [(CA, 1)]),
            (1, 0.47, 17.2, 16.2, [(CA, 1)]),
            (1, 0.61, 16.0, 15.2, [(CA, 1)]),
            (1, 0.75, 15.7, 15.1, [(CA, 0.8), (FT, 0.2)]),
        ]
        pts = [(vlerp(H, K, t) if part == 0 else vlerp(K, A, t)) for part, t, _a, _c, _w in spec]
        rr = [(s[2], s[3]) for s in spec]
        ww = [s[4] for s in spec]
        b.add_tube(CAMO, pts[:10], rr[:10], ww[:10], nu=24, sub=1, cap0=False, cap1=False, power=2.2,
                   uv_scale=(1.6, 2.2), part="legs")
        b.add_tube(CAMO_D, pts[9:], rr[9:], ww[9:], nu=24, sub=1, cap0=False, cap1=False, power=2.2,
                   uv_scale=(1.6, 1.0), part="legs")
        # cargo pocket with flap and button on the outer thigh
        out = vnorm((sn * 1.0, 0.0, -0.22))
        across = vnorm(vcross(out, (0.0, 1.0, 0.0)))
        pc = vlerp(H, K, 0.50)
        b.add_ellipsoid(CAMO, vadd(pc, vmul(out, 21.0)), (5.4, 12.5, 15.0), [(TH, 1)],
                        axes=(out, across, up), nu=14, nv=8, power=4.2, uv_scale=(0.8, 1.2), part="cargo_pockets")
        b.add_ellipsoid(CAMO, vadd(vadd(pc, vmul(out, 24.0)), (0.0, 7.5, 0.0)), (3.6, 13.2, 3.8), [(TH, 1)],
                        axes=(out, across, up), nu=12, nv=6, power=4.2, uv_scale=(0.8, 0.4), part="cargo_pockets")
        b.add_box(PADS, vadd(vadd(pc, vmul(out, 27.4)), (0.0, 5.0, 0.0)), (1.2, 1.2, 1.2), (across, out, up),
                  [(TH, 1)], uv_rect=tx.P_PLASTIC, part="cargo_pockets")
        # knee pad shell + cap + two straps + side buckles
        tdir = vnorm(vsub(A, K))
        kr, kf = frame_of(tdir)
        if kf[2] > 0:
            kf = vmul(kf, -1.0)
        upleg = vnorm(vsub(K, H))
        kw = [(CA, 0.65), (TH, 0.35)]
        b.add_ellipsoid(PADS, vadd(K, vadd(vmul(kf, 12.5), vmul(kr, 0.8 * sn))), (13.2, 7.0, 16.0), kw,
                        axes=(kr, kf, upleg), nu=18, nv=10, power=2.7, uv_rect=tx.P_RUBBER, part="knee_pads")
        b.add_ellipsoid(PADS, vadd(K, vadd(vmul(kf, 17.2), vmul(kr, 0.8 * sn))), (7.6, 2.6, 8.2), kw,
                        axes=(kr, kf, upleg), nu=12, nv=6, power=2.5, uv_rect=tx.P_RUBBER, part="knee_pads")
        for above in (True, False):
            if above:
                cpos = vlerp(K, H, 0.24)
                axis = vnorm(vsub(H, K))
                rx, rz = 19.2, 18.2
                wts = [(TH, 0.8), (CA, 0.2)]
            else:
                cpos = vlerp(K, A, 0.22)
                axis = tdir
                rx, rz = 19.8, 18.7
                wts = [(CA, 1)]
            b.add_band(PADS, cpos, axis, rx, rz, 1.3, 2.2, wts, nu=20, nv=6, power=2.6,
                       uv_rect=tx.P_WEB, part="knee_straps")
            # side buckle on the outer side of the strap
            fr, ff = frame_of(axis)
            bpos = vadd(cpos, vmul(fr, -sn * (rx + 1.6)))
            b.add_box(PADS, bpos, (1.6, 2.6, 2.2), (ff, fr, axis), wts, uv_rect=tx.P_PLASTIC, part="knee_straps")

    # ── Boots: shaped combat boots with laces, toe caps and lug soles ───────────
    for side, sn in (("L", 1.0), ("R", -1.0)):
        A = J[f"Bip01 {side} Foot"]
        T = J[f"Bip01 {side} Toe0"]
        K = J[f"Bip01 {side} Calf"]
        FT, TO, CA = f"Bip01 {side} Foot", f"Bip01 {side} Toe0", f"Bip01 {side} Calf"
        calf_axis = vnorm(vsub(K, A))
        boot_top = vadd(A, vmul(calf_axis, 25.0))
        head = (T[0] - A[0], 0.0, T[2] - A[2])
        fdir = vnorm(head)
        bside = vnorm(vcross(up, fdir))

        def boot_uv(u, v, lu, lv, p):
            if 0.655 < u < 0.845:                          # laced front strip
                a = (u - 0.655) / 0.19
                return _sheet(tx.B_LACE, a, v)
            if 0.50 < u <= 0.655 or 0.845 <= u < 1.0:      # leather side counters
                a = ((u - 0.655) / 0.19) % 1.0
                return _sheet(tx.B_TOE, a, v)
            return _sheet(tx.B_LEATHER, (u * 2.0) % 1.0, v * 1.0)

        shaft = [boot_top, vadd(A, vmul(calf_axis, 16.0)), vadd(A, vmul(calf_axis, 7.0)), (A[0], A[1] - 8.0, A[2])]
        b.add_tube(BOOTS, shaft, [(12.8, 12.6), (13.3, 13.0), (13.4, 14.4), (12.6, 12.2)],
                   [[(CA, 0.55), (FT, 0.45)], [(FT, 1)], [(FT, 1)], [(FT, 1)]],
                   nu=20, sub=1, cap0=True, cap1=True, power=2.3, uvfun=boot_uv, part="boots")
        # padded collar at the top
        b.add_band(BOOTS, vadd(boot_top, vmul(calf_axis, 0.5)), calf_axis, 13.2, 13.0, 1.5, 2.2,
                   [(CA, 0.55), (FT, 0.45)], nu=20, nv=6, power=2.2, uv_rect=tx.B_LEATHER, part="boots")
        # sole slab under the foot (heel -> arch -> ball -> toe spring)
        heel_b = vadd(A, vmul(fdir, -13.5))
        ball_h = (T[0], 0.0, T[2])
        toe_h = vadd(ball_h, vmul(fdir, 13.0))
        sole_pts = [vadd(vadd(heel_b, vmul(fdir, -1.0)), (0.0, 3.1, 0.0)),
                    vadd(vadd(A, vmul(fdir, -6.0)), (0.0, 3.1, 0.0)),
                    vadd(vadd(A, vmul(fdir, 2.0)), (0.0, 3.1, 0.0)),
                    vadd(ball_h, (0.0, 3.1, 0.0)),
                    vadd(vadd(ball_h, vmul(fdir, 8.5)), (0.0, 3.3, 0.0)),
                    vadd(toe_h, (0.0, 3.8, 0.0))]
        sole_rr = [(6.4, 2.5), (7.4, 2.5), (7.8, 2.5), (8.0, 2.4), (7.2, 2.2), (5.6, 2.0)]
        sole_w = [[(FT, 1)], [(FT, 1)], [(FT, 1)], [(FT, 0.55), (TO, 0.45)], [(TO, 1)], [(TO, 1)]]

        def sole_uv(u, v, lu, lv, p):
            if 0.30 < u < 0.70:                            # underside tread (u=0.5 is down)
                return _sheet(tx.B_TREAD, (u - 0.30) / 0.40, v)
            return _sheet(tx.B_SOLE, (u * 3.0) % 1.0, v)

        b.add_tube(BOOTS, sole_pts, sole_rr, sole_w, nu=18, sub=1, cap0=True, cap1=True, power=4.2,
                   uvfun=sole_uv, part="boots")
        # heel block (gives the boot a real heel step)
        b.add_box(BOOTS, vadd(heel_b, (0.0, 1.7, 0.0)), (5.7, 1.5, 4.6), (bside, fdir, up),
                  [(FT, 1)], uv_rect=tx.B_TREAD, part="boots")
        # foot upper: heel -> arch -> instep -> ball -> toe
        foot_pts = [(heel_b[0], 10.2, heel_b[2]),
                    vadd(vadd(A, vmul(fdir, -6.0)), (0.0, 11.0, 0.0)),
                    vadd(vadd(A, vmul(fdir, 1.0)), (0.0, 11.6, 0.0)),
                    (ball_h[0], 10.2, ball_h[2]),
                    vadd(vadd(ball_h, vmul(fdir, 10.5)), (0.0, 8.8, 0.0))]
        foot_rr = [(6.8, 5.4), (7.5, 6.0), (7.8, 6.6), (8.0, 5.0), (6.4, 4.4)]

        def foot_uv(u, v, lu, lv, p):
            if 0.30 < u < 0.70:
                return _sheet(tx.B_SOLE, (u - 0.30) / 0.40, 0.1 + 0.2 * v)
            if 0.70 <= u < 0.90 or 0.10 < u <= 0.30:
                return _sheet(tx.B_LEATHER, (u * 2.0) % 1.0, v)
            return _sheet(tx.B_TOE, (u * 2.0) % 1.0, v)

        b.add_tube(BOOTS, foot_pts, foot_rr,
                   [[(FT, 1)], [(FT, 1)], [(FT, 1)], [(FT, 0.55), (TO, 0.45)], [(TO, 1)]],
                   nu=18, sub=1, cap0=True, cap1=True, power=2.6, uvfun=foot_uv, part="boots")
        # reinforced toe cap covering the toe end of the upper
        tc = vadd(vadd(ball_h, vmul(fdir, 10.0)), (0.0, 8.8, 0.0))
        b.add_ellipsoid(BOOTS, tc, (6.7, 4.6, 4.5), [(TO, 1)], axes=(bside, fdir, up), nu=14, nv=8, power=2.6,
                        uv_rect=tx.B_TOE, part="boots")

    # ── Belt, buckle, keepers, holster and pouches ──────────────────────────────
    belt_c = (-0.6, 222.5, -5.0)
    belt_rx, belt_rz = 32.4, 23.3
    bw = [("Bip01 Spine", 0.55), ("Bip01 Spine1", 0.45)]

    def belt_pt(s_deg, off=0.0):
        s = math.radians(s_deg)
        out = vnorm((-math.sin(s) / belt_rx, 0.0, -math.cos(s) / belt_rz))
        p = vadd(belt_c, (-belt_rx * math.sin(s), 0.0, -belt_rz * math.cos(s)))
        return vadd(p, vmul(out, off)), out

    b.add_band(PADS, belt_c, up, belt_rx, belt_rz, 1.7, 3.6, bw, nu=28, nv=8, power=3.2,
               uv_rect=tx.P_WEB, part="belt")
    p0, out0 = belt_pt(0.0, 2.2)
    b.add_box(PADS, p0, (4.4, 1.4, 3.6), ((1, 0, 0), (0, 0, 1), up), bw, uv_rect=tx.P_PLASTIC, part="belt")
    for s_deg in (-62, -32, 32, 62, 150, 205):
        kp, ko = belt_pt(s_deg, 2.0)
        tan = vnorm(vcross(up, ko))
        b.add_box(PADS, kp, (1.5, 1.0, 4.2), (tan, ko, up), bw, uv_rect=tx.P_WEB, part="belt")

    # belt pouches: two utility pouches (left, back) and the drop strap of the holster
    for s_deg, half in ((-66, (5.2, 2.8, 7.0)), (152, (5.6, 3.0, 7.6))):
        pp, po = belt_pt(s_deg, 4.6)
        tan = vnorm(vcross(up, po))
        cpos = vadd(pp, (0.0, -4.0, 0.0))
        b.add_box(PADS, cpos, half, (tan, po, up), bw, uv_rect=tx.P_WEB, part="belt_pouches")
        b.add_box(PADS, vadd(cpos, (0.0, half[2] - 1.2, 0.0)), (half[0] + 0.5, half[1] + 0.6, 1.8),
                  (tan, po, up), bw, uv_rect=tx.P_WEB, part="belt_pouches")
        b.add_box(PADS, vadd(vadd(cpos, vmul(po, half[1] + 0.7)), (0.0, 1.0, 0.0)), (1.6, 0.8, 2.0),
                  (tan, po, up), bw, uv_rect=tx.P_PLASTIC, part="belt_pouches")

    if cfg["vest"] != "bulk":
        # belt holster on the right hip with pistol grip and drop strap
        hp, ho = belt_pt(78.0, 2.0)
        tan = vnorm(vcross(up, ho))
        hc_pos = vadd(hp, vadd(vmul(ho, 3.6), (0.0, -13.0, 0.0)))
        b.add_box(PADS, hc_pos, (6.0, 2.9, 12.0), (tan, ho, up), bw, uv_rect=tx.P_PLASTIC, part="holster")
        b.add_box(PADS, vadd(hc_pos, vadd(vmul(tan, -3.0), (0.0, 14.0, 0.0))), (3.0, 2.3, 5.6),
                  (tan, ho, up), bw, uv_rect=tx.P_PLASTIC, part="holster")
        b.add_box(PADS, vadd(hc_pos, vadd(vmul(ho, 3.0), (0.0, 4.0, 0.0))), (1.0, 1.0, 8.0),
                  (tan, ho, up), bw, uv_rect=tx.P_PLASTIC, part="holster")
        strap = [vadd(hc_pos, (0.0, 12.0, 0.0)), vadd(hp, vmul(ho, 2.6))]
        b.add_tube(PADS, strap, [(2.0, 1.0), (2.0, 1.0)], [bw, bw], nu=8, sub=1, cap0=True, cap1=True,
                   power=5.0, uv_rect=tx.P_WEB, part="holster")

    # ── Plate carrier / chest rig ────────────────────────────────────────────────
    vest_style = cfg["vest"]
    if vest_style == "plate":
        ve = [
            (-1.0, 226.0, -4.5, 35.0, 25.5, [("Bip01 Spine1", 0.6), ("Bip01 Spine", 0.25), ("Bip01 Spine2", 0.15)]),
            (-2.0, 240.0, -10.5, 39.5, 28.0, [("Bip01 Spine1", 0.5), ("Bip01 Spine2", 0.5)]),
            (-4.0, 254.0, -18.5, 45.5, 31.0, [("Bip01 Spine2", 0.85), ("Bip01 Spine1", 0.15)]),
            (-6.2, 268.0, -28.0, 50.0, 33.0, [("Bip01 Spine2", 1)]),
            (-8.0, 281.0, -36.0, 51.5, 33.5, [("Bip01 Spine2", 1)]),
            (-9.4, 292.0, -42.0, 49.5, 31.0, [("Bip01 Spine2", 0.9), ("Bip01 Neck", 0.1)]),
            (-10.2, 299.0, -45.0, 42.0, 26.5, [("Bip01 Spine2", 0.8), ("Bip01 Neck", 0.2)]),
        ]
    elif vest_style == "bulk":
        ve = [
            (-1.0, 224.0, -4.0, 39.5, 29.5, [("Bip01 Spine1", 0.6), ("Bip01 Spine", 0.25), ("Bip01 Spine2", 0.15)]),
            (-2.0, 239.0, -10.5, 44.0, 32.5, [("Bip01 Spine1", 0.5), ("Bip01 Spine2", 0.5)]),
            (-4.0, 254.0, -18.5, 50.5, 35.5, [("Bip01 Spine2", 0.85), ("Bip01 Spine1", 0.15)]),
            (-6.2, 268.0, -28.0, 55.5, 37.5, [("Bip01 Spine2", 1)]),
            (-8.0, 281.0, -36.0, 57.0, 38.5, [("Bip01 Spine2", 1)]),
            (-9.4, 292.0, -42.0, 55.0, 36.0, [("Bip01 Spine2", 0.9), ("Bip01 Neck", 0.1)]),
            (-10.2, 300.0, -45.0, 46.0, 30.0, [("Bip01 Spine2", 0.8), ("Bip01 Neck", 0.2)]),
        ]
    else:  # chest rig: light, short, sits on the torso instead of a full carrier
        ve = [
            (-0.8, 236.0, -8.5, 35.5, 25.6, [("Bip01 Spine1", 0.6), ("Bip01 Spine2", 0.4)]),
            (-2.2, 248.0, -15.0, 39.5, 27.6, [("Bip01 Spine1", 0.4), ("Bip01 Spine2", 0.6)]),
            (-4.4, 262.0, -23.5, 43.0, 29.0, [("Bip01 Spine2", 0.9), ("Bip01 Spine1", 0.1)]),
            (-6.8, 276.0, -32.5, 45.0, 29.6, [("Bip01 Spine2", 1)]),
            (-8.8, 288.0, -39.5, 42.5, 27.6, [("Bip01 Spine2", 0.95), ("Bip01 Neck", 0.05)]),
            (-9.4, 294.0, -42.5, 36.0, 23.0, [("Bip01 Spine2", 0.85), ("Bip01 Neck", 0.15)]),
        ]
    v_pts = [r[:3] for r in ve]
    v_rr = [(r[3], r[4]) for r in ve]

    def vest_ws(lv):
        lv = clamp01(lv)
        t = lv * (len(ve) - 1)
        i = min(len(ve) - 2, int(t))
        f = t - i
        wa = dict(ve[i][5])
        wb = dict(ve[i + 1][5])
        out = {}
        for k in set(wa) | set(wb):
            out[k] = wa.get(k, 0.0) * (1 - f) + wb.get(k, 0.0) * f
        return [(k, x) for k, x in out.items() if x > 1e-6]

    def vest_at(lv, s_deg, off=0.0):
        """Point and outward normal on the vest surface at ring position lv and angle s
        (0 = front centre, +90 = character's right, 180 = back)."""
        t = clamp01(lv) * (len(ve) - 1)
        i = min(len(ve) - 2, int(t))
        f = t - i
        a, c = ve[i], ve[i + 1]
        cx, cy, cz = vlerp(a[:3], c[:3], f)
        rx = a[3] + (c[3] - a[3]) * f
        rz = a[4] + (c[4] - a[4]) * f
        tang = vnorm(vsub(c[:3], a[:3]))
        r = vnorm((-tang[1], tang[0], 0.0))
        fw = vnorm(vcross(tang, r))
        s = math.radians(s_deg)
        cs, sn = math.sin(s), -math.cos(s)
        p = vadd((cx, cy, cz), vadd(vmul(r, rx * cs), vmul(fw, rz * sn)))
        out = vnorm(vadd(vmul(r, cs / rx), vmul(fw, sn / rz)))
        return vadd(p, vmul(out, off)), out

    b.add_tube(VEST, v_pts, v_rr, [r[5] for r in ve], nu=30, sub=2, cap0=True, cap1=True, power=2.7,
               uvfun=lambda u, v, lu, lv, p: _sheet(tx.V_BODY, u, v), part="vest")

    rows = tx.V_MOLLE_ROWS

    def molle_row(lv, s0, s1, npts=7):
        pts = [vest_at(lv, s0 + (s1 - s0) * k / (npts - 1), 1.3)[0] for k in range(npts)]
        rr = [(2.5, 1.5)] * npts
        ww = [vest_ws(lv)] * npts
        b.add_tube(VEST, pts, rr, ww, nu=8, sub=1, cap0=True, cap1=True, power=7.0,
                   uv_rect=tx.V_STRAP, part="molle")

    if vest_style == "chest":
        # chest rig: four short webbing rows on the front panel only
        for k in range(4):
            molle_row((k + 0.25) / 4.2, -58, 58, 7)
    else:
        front_rows = range(rows)
        for k in front_rows:
            molle_row((k + 0.16) / rows, -64, 64, 7)
        for k in range(0, rows, 2):
            lv = (k + 0.16) / rows
            pts = [vest_at(lv, 180 - 60 + 120 * j / 6, 1.3)[0] for j in range(7)]
            b.add_tube(VEST, pts, [(2.5, 1.5)] * 7, [vest_ws(lv)] * 7, nu=8, sub=1, cap0=True, cap1=True,
                       power=7.0, uv_rect=tx.V_STRAP, part="molle")

    def add_pouch(lv, s_deg, half, out_off, mat, rect, nu=14, nv=8, power=5.0, part="vest_pouches"):
        p, out = vest_at(lv, s_deg, out_off)
        across = vnorm(vcross(up, out))
        w = vest_ws(lv)
        b.add_ellipsoid(mat, p, half, w, axes=(across, out, up), nu=nu, nv=nv, power=power,
                        uvfun=_uv_front(rect), part=part)
        return p, out, across, w

    # magazine pouches across the lower chest
    mag_s = (-27.0, 0.0, 27.0) if vest_style != "bulk" else (-34.0, -11.5, 11.5, 34.0)
    mag_lv = 0.28 if vest_style != "chest" else 0.22
    for s_deg in mag_s:
        p, out, across, w = add_pouch(mag_lv, s_deg, (8.2, 5.6, 12.0), 5.0, VEST, tx.V_POUCH)
        # flap
        b.add_ellipsoid(VEST, vadd(p, vadd((0.0, 8.6, 0.0), vmul(out, 1.0))), (8.6, 3.6, 4.6), w,
                        axes=(across, out, up), nu=14, nv=6, power=4.6, uvfun=_uv_front(tx.V_POUCH), part="vest_pouches")
        # magazine top sticking out
        b.add_box(PADS, vadd(p, vadd((0.0, 13.0, 0.0), vmul(out, -0.6))), (5.2, 2.4, 3.2), (across, out, up), w,
                  uv_rect=tx.P_PLASTIC, part="vest_pouches")
    # admin pouch on the upper chest
    add_pouch(0.56 if vest_style != "chest" else 0.74, 0.0, (16.0, 4.2, 9.2), 3.8, VEST, tx.V_ADMIN,
              nu=16, nv=8, part="vest_admin")
    # radio on the left chest strap
    rp, rout, rac, rw = add_pouch(0.74 if vest_style != "chest" else 0.50, -36.0, (5.6, 4.4, 10.0), 4.0,
                                  VEST, tx.V_RADIO, nu=12, nv=8, power=4.5, part="vest_radio")
    ant0 = vadd(rp, vadd((0.0, 9.5, 0.0), vmul(rout, 1.5)))
    b.add_tube(PADS, [ant0, vadd(ant0, (0.0, 9.0, -1.0)), vadd(ant0, (0.0, 18.0, -1.6))], [(1.1, 1.1), (0.8, 0.8), (0.6, 0.6)],
               [rw, rw, rw], nu=8, sub=1, cap0=True, cap1=True, uv_rect=tx.P_PLASTIC, part="vest_radio")
    # side utility pouches
    for s_deg in (88.0, -88.0):
        add_pouch(0.30, s_deg, (10.5, 5.4, 11.0), 4.6, VEST, tx.V_SIDE, nu=14, nv=8, power=4.8, part="vest_side")
    if vest_style != "chest":
        # back plate bag with pack fabric
        bp, bout = vest_at(0.52, 180.0, 3.2)
        bac = vnorm(vcross(up, bout))
        b.add_ellipsoid(VEST, bp, (21.0, 6.0, 22.0), vest_ws(0.52), axes=(bac, bout, up), nu=16, nv=8, power=4.0,
                        uvfun=_uv_front(tx.V_PACK), part="back_plate")
    else:
        # recon: small assault pack on the back with a lid and two compression straps
        bp, bout = vest_at(0.55, 180.0, 8.5)
        bac = vnorm(vcross(up, bout))
        bw2 = vest_ws(0.55)
        b.add_ellipsoid(VEST, bp, (17.0, 9.0, 21.0), bw2, axes=(bac, bout, up), nu=16, nv=8, power=3.6,
                        uvfun=_uv_front(tx.V_PACK), part="pack")
        b.add_ellipsoid(VEST, vadd(bp, (0.0, 17.0, 0.0)), (16.0, 8.6, 6.0), bw2, axes=(bac, bout, up), nu=14, nv=6,
                        power=3.6, uvfun=_uv_front(tx.V_PACK), part="pack")
        for sx in (-8.5, 8.5):
            cpos = vadd(bp, vadd(vmul(bac, sx), vmul(bout, 9.6)))
            b.add_box(PADS, cpos, (1.6, 0.9, 15.0), (bac, bout, up), bw2, uv_rect=tx.P_WEB, part="pack")
            b.add_box(PADS, vadd(cpos, (0.0, 2.0, 0.0)), (2.4, 1.4, 2.2), (bac, bout, up), bw2,
                      uv_rect=tx.P_PLASTIC, part="pack")

    # shoulder straps from the chest panel over the shoulders to the back
    for sgn in (1.0, -1.0):
        f_pt, f_out = vest_at(1.0, sgn * 24.0, 1.8)
        b_pt, b_out = vest_at(0.96, 180.0 - sgn * 24.0, 1.8)
        top = vadd((vlerp(f_pt, b_pt, 0.5)[0], 303.0, vlerp(f_pt, b_pt, 0.5)[2] + 1.0), vmul(f_out, 5.0))
        strap = [vadd(f_pt, vmul(f_out, 1.0)), vadd(vlerp(f_pt, top, 0.55), vmul(f_out, 3.4)),
                 vadd(top, (0.0, 3.0, 0.0)), vadd(vlerp(top, b_pt, 0.5), vmul(b_out, 3.4)),
                 vadd(b_pt, vmul(b_out, 1.0))]
        sw = [[("Bip01 Spine2", 0.6), ("Bip01 Neck", 0.4)]] * 5
        b.add_tube(VEST, strap, [(6.6, 3.0)] * 5, sw, nu=10, sub=2, cap0=True, cap1=True, power=3.2,
                   uv_rect=tx.V_STRAP, part="vest_straps")

    # collar around the neck base
    b.add_band(CAMO, (-10.2, 301.0, -45.5), head_up, 21.0, 18.0, 1.8, 2.8,
               [("Bip01 Spine2", 0.5), ("Bip01 Neck", 0.5)], nu=20, nv=6, power=2.6, uv_rect=(0.0, 0.0, 1.0, 1.0),
               part="collar")

    if vest_style == "bulk":
        # armoured collar ring, groin plate, thigh drop holster and magazine pouch
        b.add_band(PADS, (-10.4, 302.5, -46.0), head_up, 25.0, 22.0, 3.0, 5.0,
                   [("Bip01 Spine2", 0.6), ("Bip01 Neck", 0.4)], nu=22, nv=8, power=2.4,
                   uv_rect=tx.P_RUBBER, part="armor")
        gp, gout = belt_pt(0.0, 1.5)
        b.add_ellipsoid(PADS, vadd(gp, (0.0, -17.0, 0.0)), (13.0, 3.8, 14.0), [("Bip01 Pelvis", 0.7), ("Bip01 Spine", 0.3)],
                        axes=((1, 0, 0), (0, 0, 1), up), nu=14, nv=8, power=3.6, uv_rect=tx.P_RUBBER, part="armor")
        # drop-leg rig on the right thigh
        H = J["Bip01 R Thigh"]
        K = J["Bip01 R Calf"]
        THR = "Bip01 R Thigh"
        taxis = vnorm(vsub(K, H))
        tr, tf = frame_of(taxis)
        for t in (0.50, 0.70):
            cpos = vlerp(H, K, t)
            b.add_band(PADS, cpos, taxis, 25.0, 24.0, 1.4, 2.6, [(THR, 1)], nu=22, nv=6, power=2.6,
                       uv_rect=tx.P_WEB, part="thigh_rig")
        out = vnorm((vsub(K, H)[0] * 0.0 - 1.0, 0.0, -0.15))
        across = vnorm(vcross(out, (0.0, 1.0, 0.0)))
        plat = vadd(vlerp(H, K, 0.62), vmul(out, 23.0))
        b.add_box(PADS, plat, (6.4, 2.6, 13.0), (across, out, up), [(THR, 1)], uv_rect=tx.P_PLASTIC, part="thigh_rig")
        b.add_box(PADS, vadd(plat, vadd(vmul(across, -3.0), (0.0, 15.0, 0.0))), (3.0, 2.2, 5.6),
                  (across, out, up), [(THR, 1)], uv_rect=tx.P_PLASTIC, part="thigh_rig")
        b.add_box(PADS, vadd(plat, vadd(vmul(across, 11.0), vmul(out, 0.6))), (3.8, 2.8, 6.4),
                  (across, out, up), [(THR, 1)], uv_rect=tx.P_WEB, part="thigh_rig")

    # ── Head gear: helmet, hat, goggles, face shield ─────────────────────────────
    hs = head_side
    hf = head_front
    hu = head_up

    def add_helmet():
        helm_c = vadd(hc, vadd(vmul(hu, 6.5), vmul(hf, -1.5)))
        hrx, hrz, hry = 28.0, 29.5, 28.0

        def rim_phi(th):
            s = math.sin(th)
            c = abs(math.cos(th))
            rim = 0.24 * s if s > 0 else 0.55 * s
            return rim - 0.04 * c + 0.10 * c ** 4

        def hpt(th, ph):
            cph, sph = math.cos(ph), math.sin(ph)
            p = vadd(helm_c, vadd(vmul(hs, hrx * cph * math.cos(th)),
                                  vadd(vmul(hf, hrz * cph * math.sin(th)), vmul(hu, hry * sph))))
            hint = vnorm(vadd(vmul(hs, cph * math.cos(th) / hrx),
                              vadd(vmul(hf, cph * math.sin(th) / hrz), vmul(hu, sph / hry))))
            return p, hint

        def dome_fn(u, v):
            th = 2 * math.pi * u
            lo = rim_phi(th)
            ph = lo + (math.pi / 2 - lo) * v
            return hpt(th, ph)

        hw = lambda u, v: [("Bip01 Head", 1)]
        b.add_surface(HELMET, dome_fn, hw, 32, 14, True,
                      uvfun=lambda u, v, p: (u, v), part="helmet")

        def rim_fn(u, v):
            th = 2 * math.pi * u
            ph = rim_phi(th)
            base, hint = hpt(th, ph)
            radial = vnorm(vadd(vmul(hs, math.cos(th)), vmul(hf, math.sin(th))))
            ang = 2 * math.pi * v
            p = vadd(base, vadd(vmul(radial, 1.7 * math.cos(ang)), vmul(hu, 1.7 * math.sin(ang))))
            return p, vnorm(vadd(vmul(radial, math.cos(ang)), vmul(hu, math.sin(ang))))

        b.add_surface(HELMET, rim_fn, hw, 32, 5, True, uvfun=lambda u, v, p: (u, 0.03), part="helmet_rim")
        # elastic band riding on the shell above the rim
        b.add_band(PADS, vadd(helm_c, vmul(hu, hry * math.sin(0.32))), hu, hrx * math.cos(0.32) + 0.4,
                   hrz * math.cos(0.32) + 0.4, 0.75, 1.5, [("Bip01 Head", 1)],
                   nu=28, nv=6, power=3.0, uv_rect=tx.P_WEB, part="helmet_band")
        # side rails above the ear cut-outs
        for side_th in (0.0, math.pi):
            pts = []
            for k in range(9):
                ang = -0.62 + 1.24 * k / 8
                th = side_th + (ang if side_th == 0.0 else -ang)
                pts.append(hpt(th, 0.30)[0])
            b.add_tube(PADS, pts, [(2.6, 1.3)] * 9, [[("Bip01 Head", 1)]] * 9, nu=8, sub=1, cap0=True, cap1=True,
                       power=8.0, uv_rect=tx.P_PLASTIC, part="helmet_rails")
        # NVG shroud on the forehead
        fp, fout = hpt(math.pi / 2, 0.46)
        fh = vnorm(vsub(fout, vmul(hu, vdot(fout, hu))))
        fac = vnorm(vcross(fh, hu))
        b.add_box(PADS, vadd(fp, vmul(fout, 1.4)), (4.6, 1.6, 5.2), (fac, fout, hu), [("Bip01 Head", 1)],
                  uv_rect=tx.P_PLASTIC, part="helmet_nvg")
        b.add_box(PADS, vadd(fp, vmul(fout, 3.0)), (2.4, 1.0, 2.6), (fac, fout, hu), [("Bip01 Head", 1)],
                  uv_rect=tx.P_PLASTIC, part="helmet_nvg")
        # counterweight pouch at the back
        bp, bout = hpt(-math.pi / 2, 0.06)
        b.add_ellipsoid(PADS, vadd(bp, vmul(bout, 2.4)), (7.0, 3.2, 6.5), [("Bip01 Head", 1)],
                        axes=(hs, hf, hu), nu=12, nv=6, power=3.4, uv_rect=tx.P_WEB, part="helmet_acc")
        # chin strap + chin cup
        for sgn in (1.0, -1.0):
            a0, _ = hpt(sgn * 0.35 if sgn > 0 else math.pi - 0.35, rim_phi(sgn * 0.35 if sgn > 0 else math.pi - 0.35))
            st = [a0,
                  vadd(hc, vadd(vmul(hs, sgn * 19.0), vadd(vmul(hf, 2.0), vmul(hu, -12.0)))),
                  vadd(hc, vadd(vmul(hs, sgn * 9.0), vadd(vmul(hf, 11.0), vmul(hu, -25.0)))),
                  vadd(hc, vadd(vmul(hs, sgn * 0.5), vadd(vmul(hf, 14.0), vmul(hu, -29.0))))]
            b.add_tube(PADS, st, [(1.9, 0.9)] * 4, [[("Bip01 Head", 1)]] * 4, nu=8, sub=2, cap0=True, cap1=True,
                       power=3.0, uv_rect=tx.P_WEB, part="chin_strap")
        b.add_ellipsoid(PADS, vadd(hc, vadd(vmul(hf, 13.0), vmul(hu, -28.5))), (5.0, 2.8, 4.2), [("Bip01 Head", 1)],
                        axes=(hs, hf, hu), nu=10, nv=6, power=3.0, uv_rect=tx.P_RUBBER, part="chin_strap")
        return helm_c, hpt

    if cfg["hat"] == "boonie":
        # boonie hat: soft crown + wide drooping brim + band
        hat_c = vadd(hc, vadd(vmul(hu, 7.0), vmul(hf, -1.0)))

        def hpt(th, ph):
            cph, sph = math.cos(ph), math.sin(ph)
            p = vadd(hat_c, vadd(vmul(hs, 29.2 * cph * math.cos(th)),
                                 vadd(vmul(hf, 30.4 * cph * math.sin(th)), vmul(hu, 21.0 * sph))))
            hint = vnorm(vadd(vmul(hs, cph * math.cos(th) / 29.2),
                              vadd(vmul(hf, cph * math.sin(th) / 30.4), vmul(hu, sph / 21.0))))
            return p, hint

        rim_ph = -0.22  # radians below the equator

        def crown_fn(u, v):
            th = 2 * math.pi * u
            ph = rim_ph + (math.pi / 2 - rim_ph) * v
            return hpt(th, ph)

        hw = lambda u, v: [("Bip01 Head", 1)]
        b.add_surface(HELMET, crown_fn, hw, 28, 10, True, uvfun=lambda u, v, p: (u * 3.0, v * 0.8), part="hat")
        # brim: top and bottom sheets from the crown rim out and down
        def brim_fn(u, v, off):
            th = 2 * math.pi * u
            base, _ = hpt(th, rim_ph)
            radial = vnorm(vadd(vmul(hs, math.cos(th)), vmul(hf, math.sin(th))))
            wave = 1.5 * math.sin(th * 3.0 + 0.5) * v
            p = vadd(base, vadd(vmul(radial, 18.0 * v), vmul(hu, -7.5 * v * v - 1.0 * v + wave + off)))
            return p, hu

        b.add_surface(HELMET, lambda u, v: brim_fn(u, v, 0.6), hw, 28, 4, True,
                      uvfun=lambda u, v, p: (u * 3.0, 0.35), part="hat")
        b.add_surface(HELMET, lambda u, v: brim_fn(u, v, -0.6), hw, 28, 4, True,
                      uvfun=lambda u, v, p: (u * 3.0, 0.10), part="hat")
        b.add_band(PADS, vadd(hat_c, vmul(hu, -1.5)), hu, 29.7, 30.9, 0.9, 2.0, [("Bip01 Head", 1)],
                   nu=28, nv=6, power=3.0, uv_rect=tx.P_WEB, part="hat")
    else:
        helm_c, hpt = add_helmet()

    if cfg["goggles"]:
        # SWAT goggles over the eyes with a strap around the helmet
        g_c = vadd(hc, vadd(vmul(hf, 24.6), vmul(hu, 4.6)))
        b.add_ellipsoid(PADS, g_c, (20.5, 2.8, 8.0), [("Bip01 Head", 1)], axes=(hs, hf, hu), nu=18, nv=8,
                        power=3.4, uv_rect=tx.P_PLASTIC, part="goggles")
        for sgn in (1.0, -1.0):
            lc = vadd(hc, vadd(vmul(hs, sgn * 9.4), vadd(vmul(hf, 26.6), vmul(hu, 4.6))))
            b.add_ellipsoid(PADS, lc, (8.0, 2.4, 6.0), [("Bip01 Head", 1)], axes=(hs, hf, hu), nu=14, nv=8,
                            power=3.0, uv_rect=tx.P_LENS, part="goggles")
        b.add_band(PADS, vadd(helm_c, vmul(hu, 28.0 * math.sin(0.32))), hu, 28.0 * math.cos(0.32) + 0.6,
                   29.5 * math.cos(0.32) + 0.6, 0.9, 2.2, [("Bip01 Head", 1)],
                   nu=28, nv=6, power=3.0, uv_rect=tx.P_WEB, part="goggles")

    if cfg["face_shield"]:
        # heavy look: curved ballistic face shield from the helmet rim to the chin
        top_y, bot_y = 13.5, -31.0
        R = 29.5
        span = 1.05

        def shield_fn(u, v):
            ang = -span + 2 * span * u
            y = top_y + (bot_y - top_y) * v
            rad = vnorm(vadd(vmul(hf, math.cos(ang)), vmul(hs, math.sin(ang))))
            rr = R + 1.6 * math.cos(ang * 1.3) - 2.0 * v
            p = vadd(hc, vadd(vmul(rad, rr), vmul(hu, y)))
            return p, rad

        b.add_surface(EXTRA, shield_fn, lambda u, v: [("Bip01 Head", 1)], 22, 10, False,
                      uvfun=lambda u, v, p: (u, v), part="face_shield")
        # shield frame: top and bottom edge strips + side hinges
        for y in (top_y, bot_y):
            pts = []
            for k in range(9):
                ang = -span + 2 * span * k / 8
                rad = vnorm(vadd(vmul(hf, math.cos(ang)), vmul(hs, math.sin(ang))))
                rr = R + 1.6 * math.cos(ang * 1.3) - (2.0 if y == bot_y else 0.0) + 0.4
                pts.append(vadd(hc, vadd(vmul(rad, rr), vmul(hu, y))))
            b.add_tube(PADS, pts, [(1.5, 1.6)] * 9, [[("Bip01 Head", 1)]] * 9, nu=8, sub=1, cap0=True, cap1=True,
                       power=3.5, uv_rect=tx.P_PLASTIC, part="face_shield")
        for sgn in (1.0, -1.0):
            hpos = vadd(hc, vadd(vmul(hs, sgn * 24.5), vadd(vmul(hf, 13.0), vmul(hu, top_y - 3.0))))
            b.add_box(PADS, hpos, (1.8, 3.0, 3.4), (hs, hf, hu), [("Bip01 Head", 1)], uv_rect=tx.P_PLASTIC,
                      part="face_shield")

    return b
