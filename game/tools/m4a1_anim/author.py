#!/usr/bin/env python3
"""Author the M4A1 first-person animation set in the engine's own LMA clip format.

Run from anywhere:
    python3 game/tools/m4a1_anim/author.py

Outputs (relative to this folder):
    out/clips/sf_a_m_m4a1_<action>.LMA   draw, idle, move, move_start, move_end, reload, shoot
    out/sf_a_m4a1.sfm                    all clip speeds 1.0 (clip durations are the real times)
    out/author_report.json               per-clip key counts and part travel

All clips pose the 52 motion parts of the shipped first-person rig from base_pose.json (the
shipped idle grip):  gun parts are children of sf_a_g_m4a1_body, the left arm chain hangs off the
gun body and the right arm chain is the model root.  Units are the model files' raw units;
1 unit = 0.233 cm in the engine's view-model scale.  The engine's procedural WeaponMotion.hpp
already adds whole-gun breathing, bob, sprint pose, reload tilt, draw raise and recoil kick, so
these clips supply gun-local part motion, hand placement and recoil body motion that does not
double those camera-axis effects.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import m4lib as ml  # noqa: E402

BASE = ml.load_base_pose()
TAU = math.tau
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)

# Left arm chain parts (the palm joint is SF_B_hand_left_16).
L17 = "SF_B_hand_left_17"
L16 = "SF_B_hand_left_16"
PALM_CHAIN = [ml.LEFT_ROOT, L17, L16]

# Gun part anchors in gun-body space (raw units), read from the shipped merged rig:
#   magazine node local pos (64.5, 2.6, -26.1), mesh x[45..84] y[-28.5..33.7] z[-31..-21]
#   charging handle node local pos (-3.5, 56.9, -26.2), mesh x[-5.6..35.8] y[55..59] z[-38..-14]
MAG_NODE_POS = (64.5, 2.6, -26.1)
CHARGE_NODE_POS = (-3.5, 56.9, -26.2)


def _node_local(p):
    return ml.sm.m_mul(ml.sm.m_from_quat(ml.qnorm(p["rot"])), ml.sm.m_translation(p["pos"]))


def chain_point(P: dict, chain, local=(0.0, 0.0, 0.0)):
    """Point in the parent-of-first-bone space (gun body for PALM_CHAIN).

    Engine/sfmodel local matrices are applied as local * world_parent (row vectors), so the chain
    from a bone up to its parent is multiplied in reverse order.
    """
    M = ml.sm.m_identity()
    for name in reversed(chain):
        M = ml.sm.m_mul(M, _node_local(P[name]))
    return ml.sm.m_point(M, local)


def place_palm(P: dict, target):
    """Move SF_B_hand_left_01 in gun-body space so the wrist joint SF_B_hand_left_16 hits target."""
    palm = chain_point(P, PALM_CHAIN)
    cur = P[ml.LEFT_ROOT]["pos"]
    off = (palm[0] - cur[0], palm[1] - cur[1], palm[2] - cur[2])
    P[ml.LEFT_ROOT]["pos"] = [target[0] - off[0], target[1] - off[1], target[2] - off[2]]


def add_root(P: dict, delta):
    ml.translate(P, ml.RIGHT_ROOT, delta)


def add_left(P: dict, delta):
    ml.translate(P, ml.LEFT_ROOT, delta)


# ── New M4A1 production model compatibility ─────────────────────────────────────
# The rebuilt Blender M4A1 (game/tools/m4a1, installed by install_m4a1.py as weapon_902.sff)
# replaces only the gun mesh.  Its nodes are SF_B_root + flame/cartridge + seven component bones
# (FB_M4_bolt, FB_M4_charge, FB_M4_mag, FB_M4_trigger, FB_M4_cover, FB_M4_selector,
# FB_M4_stock) parented to SF_B_root, and it has no geometry on the shipped sf_a_g_m4a1_body
# node that the shipped rig/clips move.  Every authored clip therefore also carries tracks for
# SF_B_root and the seven component bones, computed from the same frame pose: SF_B_root is put
# where the shipped gun body puts the new model's trigger, and the component bones mirror the
# shipped magazine / charging handle / trigger / bolt motion.  When only the shipped gun is
# installed these extra tracks collect as unused bones and change nothing.  Bind data below is
# from game/assets/m4a1/m4a1_manifest.json (component_bones; LMA frame: +X forward, +Y up,
# +Z left of the shooter, the same as the shipped M4A1).
NEW_GUN_ROOT = "SF_B_root"
NEW_GUN_BIND = {
    "FB_M4_bolt": (42.9185, 0.0, -3.4335),
    "FB_M4_charge": (0.0, 7.2961, 0.0),
    "FB_M4_mag": (54.0773, -12.8755, 0.0),
    "FB_M4_trigger": (25.7511, -15.8798, 0.0),
    "FB_M4_cover": (68.0258, -4.721, -6.9528),
    "FB_M4_selector": (18.0258, -14.5923, 6.6524),
    "FB_M4_stock": (-45.0644, -4.721, 0.0),
}
NEW_GUN_ALIGN = (0.0, 0.0, 0.0)   # computed below: new root position in shipped gun-body space
RIGHT_CHAIN = [ml.RIGHT_ROOT, "SF_B_hand_right_17", "SF_B_hand_right_16",
               "SF_B_coupling_hand_right_14", ml.GUN_BODY]


def _world_chain(P: dict, chain):
    """World transform of the last bone in a parent chain that starts at the model root."""
    M = ml.sm.m_identity()
    for name in reversed(chain):
        M = ml.sm.m_mul(M, _node_local(P[name]))
    return M


def _new_gun_align():
    # Put the new trigger bone where the shipped trigger node sits in gun-body space, so the grip
    # and trigger guard stay with the right hand; the bore line and magazine follow.
    old_trigger = BASE[ml.TRIGGER]["pos"]
    new_trigger = NEW_GUN_BIND["FB_M4_trigger"]
    return (old_trigger[0] - new_trigger[0], old_trigger[1] - new_trigger[1],
            old_trigger[2] - new_trigger[2])


NEW_GUN_ALIGN = _new_gun_align()


def finish_new_gun(P: dict, bolt=0.0, cover=0.0, trigger=0.0, mag=(0.0, 0.0, 0.0),
                   mag_tilt=(0.0, 0.0), charge=0.0) -> None:
    """Add SF_B_root and the seven new-model component tracks for a frame pose."""
    W = _world_chain(P, RIGHT_CHAIN)
    W3 = ((W[0][0], W[0][1], W[0][2]), (W[1][0], W[1][1], W[1][2]), (W[2][0], W[2][1], W[2][2]))
    P[NEW_GUN_ROOT] = {"pos": list(ml.sm.m_point(W, NEW_GUN_ALIGN)),
                       "rot": list(ml.quat_from_mat(W3))}
    for name, bind in NEW_GUN_BIND.items():
        P[name] = {"pos": list(bind), "rot": [0.0, 0.0, 0.0, 1.0]}
    # New-gun frame: +X forward, +Y up, +Z left, the same frame as the shipped rig.
    ml.translate(P, "FB_M4_mag", (mag[0], mag[1], mag[2]))
    ml.rotate(P, "FB_M4_mag", X, mag_tilt[0])
    ml.rotate(P, "FB_M4_mag", Z, mag_tilt[1])
    ml.translate(P, "FB_M4_charge", (-22.0 * charge, 0.0, 0.0))
    ml.translate(P, "FB_M4_bolt", (-14.0 * bolt, 0.0, 0.0))
    ml.rotate(P, "FB_M4_trigger", Z, -17.0 * trigger)
    ml.rotate(P, "FB_M4_cover", X, 3.2 * cover)


# ── Left-hand grip poses (body-local placement) ─────────────────────────────────
# Support-arm aim: where the arm root (elbow/forearm base) sits relative to the wrist, in gun-body
# space.  (-130, -152, +132) puts the forearm root down-left and behind in the camera, so the
# sleeve enters from the lower-left corner instead of crossing the lens.
ARM_ROOT_PALM = (-80.0, -191.0, 135.0)


def _arc_from_to(a, b):
    """Shortest rotation quaternion taking vector a onto vector b."""
    la = math.sqrt(sum(x * x for x in a)) or 1.0
    lb = math.sqrt(sum(x * x for x in b)) or 1.0
    ax = (a[1] / la, a[2] / la, a[0] / la)
    dot = sum((a[i] / la) * (b[i] / lb) for i in range(3))
    dot = max(-1.0, min(1.0, dot))
    cross = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    cl = math.sqrt(sum(x * x for x in cross))
    if cl < 1e-9:
        return (0.0, 0.0, 0.0, 1.0) if dot > 0 else ml.qaxis((0, 0, 1), 180.0)
    axis = (cross[0] / cl, cross[1] / cl, cross[2] / cl)
    return ml.qaxis(axis, math.degrees(math.acos(dot)))


def _grip_pose(target_palm, arm_root_palm=ARM_ROOT_PALM, roll_deg=0.0):
    """Left-hand grip pose: wrist at target_palm (body space), arm aimed at the root offset.

    roll_deg turns the hand about the forearm axis (positive rolls the fingers over the top).
    """
    P = ml.new_pose(BASE)
    base_palm = chain_point(BASE, PALM_CHAIN)
    v0 = tuple(BASE[ml.LEFT_ROOT]["pos"][i] - base_palm[i] for i in range(3))   # root - palm
    q = _arc_from_to(v0, arm_root_palm)
    if abs(roll_deg) > 1e-9:
        la = math.sqrt(sum(x * x for x in arm_root_palm)) or 1.0
        axis = tuple(x / la for x in arm_root_palm)
        q = ml.qmul(ml.qaxis(axis, roll_deg), q)
    P[ml.LEFT_ROOT]["rot"] = ml.qnorm(ml.qmul(q, BASE[ml.LEFT_ROOT]["rot"]))
    moved = ml.sm.m_vector(ml.sm.m_from_quat(q), v0)
    P[ml.LEFT_ROOT]["pos"] = [target_palm[i] + moved[i] for i in range(3)]
    # Because rotating the root rotates the whole chain rigidly, palm lands on target_palm; snap any
    # numerical residue so authored targets are exact.
    place_palm(P, target_palm)
    return P


def left_mag_pose():
    """Support hand wrapped around the magazine, palm on its left/front face."""
    return _grip_pose((MAG_NODE_POS[0] - 23.0, MAG_NODE_POS[1] - 17.0, MAG_NODE_POS[2] + 15.0))


CHARGE_HAND_ROLL = -80.0


def left_charge_pose():
    """Support hand on the charging handle latch at the rear top of the receiver."""
    return _grip_pose((CHARGE_NODE_POS[0] + 2.0, CHARGE_NODE_POS[1] + 3.0, CHARGE_NODE_POS[2] + 16.0),
                      roll_deg=CHARGE_HAND_ROLL)


MAG_GRIP = left_mag_pose()
CHARGE_GRIP = left_charge_pose()


def _select_left(P: dict, pose: dict) -> None:
    """Copy the left arm chain transforms from pose into P."""
    for name in BASE:
        if name == ml.LEFT_ROOT or name.startswith("SF_B_hand_left_") or name == "sf_a_hand_band":
            P[name] = {"pos": list(pose[name]["pos"]), "rot": list(pose[name]["rot"])}


# ── idle ────────────────────────────────────────────────────────────────────────
def idle_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["idle"]
    w = TAU * t / dur
    P = ml.new_pose(BASE)
    # Small mass settle that the engine's own breathing drift does not duplicate.
    add_root(P, (0.35 * math.sin(w), 0.55 * math.sin(w + 0.7), 0.0))
    ml.rotate(P, ml.GUN_BODY, X, 0.22 * math.sin(w + 1.9))
    ml.rotate(P, ml.GUN_BODY, Y, 0.18 * math.sin(w + 0.4))
    ml.rotate(P, ml.CARRY_HANDLE, X, 0.16 * math.sin(w + 2.2))
    ml.rotate(P, ml.HANDGUARD, Z, 0.15 * math.sin(w + 0.9))
    ml.rotate(P, ml.STOCK, Z, 0.10 * math.sin(w + 1.2))
    # Support hand keeps a little life on the handguard.
    add_left(P, (0.0, 0.45 * math.sin(w + 0.3), 0.25 * math.sin(w + 1.4)))
    ml.rotate(P, ml.LEFT_ROOT, X, 0.25 * math.sin(w + 0.2))
    finish_new_gun(P)
    return P


# ── run / sprint carry (engine calls this clip when running fast on the ground) ──
def move_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["move"]           # 0.60 s = two 0.30 s steps
    step = TAU * t / 0.30 + math.pi * 0.5     # t=0 sits at the low half of a step
    cycle = TAU * t / dur + math.pi * 0.5
    bounce = -1.0 * (1.0 - math.cos(step))    # 0 at apex, -2 at foot plant (raw units)
    P = ml.new_pose(BASE)
    # Whole rig spring: vertical absorb at each foot plant, lateral weight shift per stride.
    add_root(P, (0.9 * math.sin(cycle), 1.55 * bounce, 0.6 * math.sin(cycle + 0.6)))
    # Gun rocks in the hands with the step; support hand counter-holds it.
    ml.rotate(P, ml.GUN_BODY, Z, -0.95 * math.sin(step + 0.25))   # muzzle nod (raw Z = pitch)
    ml.rotate(P, ml.GUN_BODY, X, 0.85 * math.sin(cycle))           # side-to-side roll
    ml.rotate(P, ml.GUN_BODY, Y, 0.55 * math.sin(cycle + 0.8))     # small yaw
    ml.rotate(P, ml.CARRY_HANDLE, Z, 0.55 * math.sin(step + 0.9))
    ml.rotate(P, ml.HANDGUARD, X, 0.55 * math.sin(cycle + 0.3))
    ml.rotate(P, ml.STOCK, Z, 0.70 * math.sin(step + 0.5))
    # Support hand rides the handguard while the gun rocks.
    add_left(P, (0.5 * math.sin(cycle + 0.5), 0.9 * (1.0 - math.cos(step)), -0.4 * math.sin(cycle)))
    ml.rotate(P, ml.LEFT_ROOT, Z, 0.55 * math.sin(step + 0.4))
    finish_new_gun(P)
    return P


MOVE_PHASE0 = move_pose(0.0)


def move_start_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["move_start"]
    u = ml.ease_io(t / dur)
    P = ml.blend_pose(BASE, MOVE_PHASE0, u)
    finish_new_gun(P)
    return P


def move_end_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["move_end"]
    u = max(0.0, min(1.0, t / dur))
    P = ml.blend_pose(MOVE_PHASE0, BASE, ml.ease_io(u))
    # A small settle as the gun comes back up to the idle carry.
    settle = math.exp(-5.0 * u) * math.sin(TAU * 1.15 * u) * (1.0 - u)
    add_root(P, (0.0, 1.1 * settle, 0.0))
    finish_new_gun(P)
    return P


# ── equip / draw ────────────────────────────────────────────────────────────────
DRAW_LEFT_START = ml.clone_pose(BASE)
ml.translate(DRAW_LEFT_START, ml.LEFT_ROOT, (-30.0, -17.0, 10.0))
ml.rotate(DRAW_LEFT_START, ml.LEFT_ROOT, Y, -12.0)
ml.rotate(DRAW_LEFT_START, ml.LEFT_ROOT, X, -10.0)


def draw_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["draw"]
    q = max(0.0, min(1.0, t / dur))
    low = (1.0 - q) ** 2
    hand_u = ml.smoothstep(0.0, 0.62, q)
    settle = math.sin(math.pi * max(0.0, min(1.0, (q - 0.52) / 0.48))) if q > 0.52 else 0.0
    P = ml.new_pose(BASE)
    # The engine's equip raise already drops and tilts the whole view-model; this adds the gun
    # settling in the hands and the support hand coming up onto the handguard.
    add_root(P, (-6.5 * low, -7.0 * low, 0.0))
    ml.rotate(P, ml.GUN_BODY, Z, -9.0 * low)         # muzzle down while low
    ml.rotate(P, ml.GUN_BODY, Y, 4.0 * low)
    ml.rotate(P, ml.GUN_BODY, X, 3.0 * low)
    ml.rotate(P, ml.STOCK, Z, 1.2 * settle)
    ml.rotate(P, ml.CARRY_HANDLE, Z, 0.9 * settle)
    # Support hand sweeps up from beside the receiver to its handguard grip.
    L = ml.blend_pose(DRAW_LEFT_START, BASE, hand_u)
    _select_left(P, L)
    # New model's Equip action cycles the charging handle and bolt on the way up.
    finish_new_gun(P, charge=ml.pulse(0.24, 0.44, t), bolt=ml.pulse(0.26, 0.40, t))
    return P


# ── fire / recoil ───────────────────────────────────────────────────────────────
def _trigger_pull(t: float) -> float:
    # Pulled by 20 ms, held through 110 ms, back out by 175 ms; a small slack bounce after.
    if t < 0.0:
        return 0.0
    if t < 0.020:
        return ml.ease_io(t / 0.020)
    if t < 0.105:
        return 1.0
    if t < 0.175:
        return 1.0 - ml.ease_io((t - 0.105) / 0.070)
    if t < 0.250:
        return 0.0
    tail = 0.10 * math.exp(-(t - 0.250) / 0.030) * math.sin(TAU * (t - 0.250) / 0.070)
    return max(0.0, tail)


def _shot_body(t: float) -> float:
    if t <= 0.0:
        return 0.0
    attack = ml.smoothstep(0.0, 0.014, t)
    return attack * math.exp(-t / 0.065) * (1.0 - ml.smoothstep(0.20, 0.32, t))


def shoot_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["shoot"]
    k = _shot_body(t)
    trig = _trigger_pull(t)
    P = ml.new_pose(BASE)
    # Trigger blade pivots in the gun-body XY plane: negative Z rotation pulls its tip rearward.
    ml.rotate(P, ml.TRIGGER, Z, -15.0 * trig)
    # The WeaponMotion kick already moves the whole view-model; this is the gun answering in the
    # hands (a touch of rearward travel, muzzle rise and stock/handguard spring).
    add_root(P, (-5.0 * k, 1.4 * k, 0.0))
    ml.rotate(P, ml.GUN_BODY, Z, 1.4 * math.sin(math.pi * 0.5 * min(1.0, k)) if k > 0 else 0.0)
    spring = math.exp(-t / 0.16) * math.sin(TAU * (t / 0.19)) * (1.0 - ml.smoothstep(0.24, dur, t)) if t > 0 else 0.0
    ml.rotate(P, ml.STOCK, Z, 1.6 * (k + 0.4 * spring))
    ml.rotate(P, ml.HANDGUARD, Z, 1.2 * k)
    ml.rotate(P, ml.CARRY_HANDLE, Z, 0.8 * k)
    # Support hand stays planted on the handguard and absorbs a little.
    add_left(P, (0.0, -0.7 * k, 0.2 * spring))
    ml.rotate(P, ml.LEFT_ROOT, Z, -0.8 * k)
    finish_new_gun(P, bolt=k, cover=k, trigger=trig)
    return P


# ── reload ──────────────────────────────────────────────────────────────────────
def _mag_offset(t: float) -> tuple[float, float, float]:
    """Magazine travel in gun-body space (raw units) and its small tilt envelope."""
    # t = seconds, 2.4 s reload.  Key beats line up with the engine's WeaponMotion reload pulses:
    # hold tilt 0.384-2.016 s, mag_out pulse 0.408-0.648 s, mag_in pulse 1.032-1.392 s,
    # action pulse 1.512-2.016 s, settle 2.016-2.400 s.
    if t <= 0.40:
        return (0.0, 0.0, 0.0)
    if t <= 0.92:
        u = ml.ease_io((t - 0.40) / 0.52)      # rip the old magazine out and down
        return (-4.0 * u, -112.0 * u, 5.0 * u)
    if t <= 1.14:
        return (-4.0, -112.0, 5.0)             # off-screen: swap for the fresh magazine
    if t <= 1.44:
        u = ml.ease_io((1.44 - t) / 0.30)      # bring the fresh magazine up and seat it
        return (-4.0 * u, -112.0 * u, 5.0 * u)
    if t <= 1.52:
        u = ml.pulse(1.44, 1.52, t)            # palm bump seats it
        return (0.0, 3.0 * u, 0.0)
    return (0.0, 0.0, 0.0)


def _charge_pull(t: float) -> float:
    if t <= 1.72:
        return 0.0
    if t <= 1.85:
        return ml.ease_io((t - 1.72) / 0.13)
    if t <= 1.89:
        return 1.0
    if t <= 1.93:
        return 1.0 - ml.ease_io((t - 1.89) / 0.04)   # springs home
    return 0.0


def reload_wmot_parts(t: float):
    """The reload component of WeaponMotion.hpp (no idle breathing), seconds -> offset/pitch/yaw/roll."""
    u = max(0.0, min(1.0, t / ml.CLIP_DURATIONS["reload"]))
    tilt = ml.smoothstep(0.0, 0.16, u) * (1.0 - ml.smoothstep(0.84, 1.0, u))
    ox, oy, oz = -2.4 * tilt, -5.4 * tilt, -2.0 * tilt
    pitch, yaw, roll = -20.0 * tilt, 13.0 * tilt, 10.0 * tilt
    mo = ml.pulse(0.17, 0.27, u)
    mi = ml.pulse(0.43, 0.58, u)
    oy -= 1.8 * mo + 1.0 * mi
    oz -= 1.2 * mo
    pitch -= 4.5 * mo + 4.0 * mi
    roll += 3.0 * mo - 1.5 * mi
    act = ml.pulse(0.63, 0.84, u)
    if act > 0.0:
        oz -= 2.0 * act
        pitch += 1.6 * act
        oy -= 0.5 * act
    up = ml.pulse(0.84, 1.0, u)
    oy += 0.45 * up
    pitch += 1.2 * up
    return (ox, oy, oz), pitch, yaw, roll


# The engine's reload hold (pitch -20, yaw +13, roll +10, y -5.4 cm around (0,-6,38)) pitches the
# muzzle up, which drops the magazine well below the bottom edge of the first-person picture and
# makes the reload unreadable.  The clip compensates at the model root so the final camera-space
# pose is this designed hold instead: the gun comes up a little and tips the magazine well toward
# the camera (muzzle down), keeping the magazine, support hand and charging handle in frame.
RELOAD_TARGET_HOLD = {"offset": (0.0, 9.0, 0.5), "pitch": 10.0, "yaw": -6.0, "roll": 8.0}


def reload_target_parts(t: float):
    """Designed final (after WeaponMotion) hold pose, with light beats on the engine's reload clock."""
    u = max(0.0, min(1.0, t / ml.CLIP_DURATIONS["reload"]))
    hold = ml.smoothstep(0.0, 0.16, u) * (1.0 - ml.smoothstep(0.84, 1.0, u))
    h = RELOAD_TARGET_HOLD
    ox, oy, oz = (h["offset"][0] * hold, h["offset"][1] * hold, h["offset"][2] * hold)
    pitch, yaw, roll = h["pitch"] * hold, h["yaw"] * hold, h["roll"] * hold
    mo = ml.pulse(0.17, 0.27, u)
    mi = ml.pulse(0.43, 0.58, u)
    oy += 0.8 * mo + 0.6 * mi          # magazine out / in beats lift slightly with the hand
    pitch += 2.0 * mo + 1.5 * mi
    roll += 1.5 * mo - 1.0 * mi
    act = ml.pulse(0.63, 0.84, u)
    # Action beat: bring the receiver's rear down toward the support hand so the charging handle
    # can be worked without the forearm crossing the middle of the picture.
    oz += 14.0 * act
    oy -= 2.0 * act
    pitch -= 18.0 * act
    yaw += 3.0 * act
    roll -= 5.0 * act
    return (ox, oy, oz), pitch, yaw, roll


def reload_root_compensation(t: float):
    off, pitch, yaw, roll = reload_wmot_parts(t)
    if max(abs(v) for v in off) < 1e-9 and max(abs(pitch), abs(yaw), abs(roll)) < 1e-9:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)
    Lw = ml.wmot_matrix({"offset": list(off), "pitch": pitch, "yaw": yaw, "roll": roll})
    toff, tp, ty, tr = reload_target_parts(t)
    Lt = ml.wmot_matrix({"offset": list(toff), "pitch": tp, "yaw": ty, "roll": tr})
    C = ml.sm.m_mul(Lt, ml.sm.m_inverse_rigid(Lw))       # clip root transform in camera space (row-vector)
    return ml.camera_matrix_to_root_pose(C)


def reload_pose(t: float) -> dict:
    dur = ml.CLIP_DURATIONS["reload"]
    P = ml.new_pose(BASE)
    t = max(0.0, min(dur, t))
    # Root-level compensation for the engine's camera-axis reload hold (identity at t=0 and t=dur).
    rpos, rrot = reload_root_compensation(t)
    P[ml.RIGHT_ROOT] = {"pos": list(rpos), "rot": list(rrot)}
    # --- magazine (independent part) ---
    mx, my, mz = _mag_offset(t)
    ml.translate(P, ml.MAGAZINE, (mx, my, mz))
    tilt = max(-1.0, min(1.0, my / 60.0))          # 0 seated .. 1 fully out
    ml.rotate(P, ml.MAGAZINE, X, -6.0 * tilt)
    ml.rotate(P, ml.MAGAZINE, Z, 4.0 * tilt)
    # --- charging handle (independent part) ---
    cpull = _charge_pull(t)
    ml.translate(P, ml.CHARGING_HANDLE, (-31.0 * cpull, 0.0, 0.0))
    # --- support hand timeline ---
    # Key windows:
    #   0.00-0.30 base -> magazine grip        0.40-0.92 rides the old magazine down
    #   0.92-1.14 off-screen with the magazine 1.14-1.44 rides the fresh magazine up
    #   1.44-1.50 seats it                    1.50-1.68 magazine grip -> charging handle
    #   1.68-1.89 rides the charging handle back
    #   1.89-1.96 releases while the handle flies home
    #   1.96-2.30 returns to the handguard     2.30-2.40 settles to idle base
    if t <= 0.30:
        u = ml.ease_io(t / 0.30)
        L = ml.blend_pose(BASE, MAG_GRIP, u)
    elif t <= 1.50:
        L = ml.clone_pose(MAG_GRIP)
        # The hand rides the magazine in gun-body space; add the magazine's small tilt too.
        ml.translate(L, ml.LEFT_ROOT, (mx, my, mz))
        ml.rotate(L, ml.LEFT_ROOT, X, -6.0 * tilt)
        ml.rotate(L, ml.LEFT_ROOT, Z, 4.0 * tilt)
    elif t <= 1.68:
        u = ml.ease_io((t - 1.50) / 0.18)
        L = ml.blend_pose(MAG_GRIP, CHARGE_GRIP, u)
    elif t <= 1.89:
        L = ml.clone_pose(CHARGE_GRIP)
        ml.translate(L, ml.LEFT_ROOT, (-31.0 * cpull, 0.0, 0.0))
    elif t <= 1.97:
        # Hand stays where the handle was pulled to, then lifts off as the handle snaps forward.
        u = ml.ease_io((t - 1.89) / 0.08)
        L = ml.clone_pose(CHARGE_GRIP)
        ml.translate(L, ml.LEFT_ROOT, (-31.0, 0.0, 0.0))
        ml.translate(L, ml.LEFT_ROOT, (0.0, 7.0 * u, 8.0 * u))
    elif t <= 2.30:
        u = ml.ease_io((t - 1.97) / 0.33)
        lift = ml.clone_pose(CHARGE_GRIP)
        ml.translate(lift, ml.LEFT_ROOT, (-31.0, 7.0, 8.0))
        L = ml.blend_pose(lift, BASE, u)
    else:
        u = ml.ease_io((t - 2.30) / 0.10)
        settle = math.sin(math.pi * u) if u < 1.0 else 0.0
        L = ml.clone_pose(BASE)
        ml.translate(L, ml.LEFT_ROOT, (0.0, -1.4 * settle, 0.0))
    _select_left(P, L)
    # --- small arcs while the hand travels across the receiver (avoid dragging through it) ---
    if 0.0 < t < 0.30:
        u = t / 0.30
        add_arc = math.sin(math.pi * u)
        ml.translate(P, ml.LEFT_ROOT, (0.0, 6.0 * add_arc, 16.0 * add_arc))
    if 1.50 < t < 1.68:
        u = (t - 1.50) / 0.18
        arc = math.sin(math.pi * u)
        ml.translate(P, ml.LEFT_ROOT, (-4.0 * arc, 12.0 * arc, 18.0 * arc))
    if 1.97 < t < 2.30:
        u = (t - 1.97) / 0.33
        arc = math.sin(math.pi * u)
        ml.translate(P, ml.LEFT_ROOT, (10.0 * arc, 12.0 * arc, 22.0 * arc))
    # --- tiny gun hand-inertia: rifle stays mostly still under the engine's reload hold ---
    work = ml.pulse(0.38, 1.95, t) if 0.38 < t < 1.95 else 0.0
    ml.rotate(P, ml.HANDGUARD, Z, 0.6 * work)
    ml.rotate(P, ml.STOCK, Z, 0.4 * work)
    # Engine's own "action" beat also nudges the view-model; add a light charging-handle tug.
    if t >= 2.40:
        P = ml.new_pose(BASE)
    finish_new_gun(P, bolt=cpull, charge=cpull, mag=(mx, my, -mz), mag_tilt=(-6.0 * tilt, -4.0 * tilt))
    return P


CLIPS = {
    "draw": draw_pose,
    "idle": idle_pose,
    "move": move_pose,
    "move_start": move_start_pose,
    "move_end": move_end_pose,
    "reload": reload_pose,
    "shoot": shoot_pose,
}


def build_all(out_dir: Path) -> dict:
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    report = {"base_parts": len(BASE), "clips": {}}
    sfm_entries = []
    for action in ml.ALL_AUTHORED:
        dur = ml.CLIP_DURATIONS[action]
        fn = CLIPS[action]
        # Looping clips must start and end on the same pose.
        if action in ml.LOOPING:
            p0, p1 = fn(0.0), fn(dur)
            worst = max(
                max(abs(p1[n]["pos"][k] - p0[n]["pos"][k]) for k in range(3)) for n in p0
            )
            qworst = max(1.0 - abs(sum(p1[n]["rot"][k] * p0[n]["rot"][k] for k in range(4))) for n in p0)
            if worst > 1e-4 or qworst > 1e-5:
                raise RuntimeError(f"{action}: loop does not close (pos {worst:.4g}, rot {qworst:.4g})")
        clip = ml.build_clip_model(BASE, dur, fn)
        blob = ml.write_clip_bytes(clip)
        path = clips_dir / f"sf_a_m_m4a1_{action}.LMA"
        path.write_bytes(blob)
        motion = clip["motion"]
        tracked = [p for p in motion if p["positions"] or p["rotations"]]
        keys = max((len(p["positions"]) + len(p["rotations"]) for p in tracked), default=0)
        report["clips"][action] = {
            "duration": round(ml.clip_duration(clip), 4),
            "bytes": len(blob),
            "parts": len(motion),
            "tracked_parts": [p["name"] for p in tracked],
            "max_keys": keys,
            "loop": action in ml.LOOPING,
        }
        sfm_entries.append((f"sf_a_m_m4a1_{action}.LMA", 1.0))
    (out_dir / "sf_a_m4a1.sfm").write_bytes(ml.build_sfm(sfm_entries))
    (out_dir / "author_report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(HERE / "out"))
    args = ap.parse_args()
    report = build_all(Path(args.out))
    for action, info in report["clips"].items():
        print(f"{action:10s} {info['duration']:.2f}s {info['bytes']:6d} bytes  tracked={len(info['tracked_parts']):2d}  keys={info['max_keys']}")
    print("wrote", Path(args.out).resolve())


if __name__ == "__main__":
    main()
