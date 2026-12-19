#!/usr/bin/env python3
"""Shared helpers for the M4A1 first-person animation package.

Pure Python 3 standard library plus the project's game/devconsole modules
(sfcore, sfmodel, sfrender).  Frames:
  * raw file frame  : +X along the barrel, +Y up, +Z across (the model files)
  * engine frame    : engine = (-z, y, x) * scale, camera axes +X right, +Y up, +Z forward
The weapon view scale the game derives from its AK-74 reference is kSfToCm = 0.233 cm per unit.
"""
from __future__ import annotations

import copy
import json
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
DEV = GAME / "devconsole"
if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))

import sfcore  # noqa: E402
import sfmodel as sm  # noqa: E402

SCALE = 0.233
KFPS = 30

# M4A1 definitions (Shared/Game/SfWeapons.inl, Rules.cpp): used only for timings and previews.
M4A1_RPM = 720.0
M4A1_RELOAD_TIME = 2.4
M4A1_DRAW_TIME = 0.55

# Part names the authored clips drive.  The first group are gun parts (children of the gun body);
# the left arm chain is parented to the gun body, the right arm chain is the model root.
GUN_BODY = "sf_a_g_m4a1_body"
STOCK = "sf_a_g_m4a1_01"
TRIGGER = "sf_a_g_m4a1_02"
MAGAZINE = "sf_a_g_m4a1_03"
SELECTOR = "sf_a_g_m4a1_04"
CHARGING_HANDLE = "sf_a_g_m4a1_05"
HANDGUARD = "sf_a_g_m4a1_06"
CARRY_HANDLE = "sf_a_o_m4a1_coupling"
LEFT_ROOT = "SF_B_hand_left_01"
RIGHT_ROOT = "SF_B_hand_right_01"
SOCKET_FLAME = "flame"
SOCKET_CARTRIDGE = "cartridge"
SOCKET_DOT = "sf_a_o_m4a1_dot"

# Actions the engine's pose_view_model can actually play for the M4A1.  (reload_01 and wdraw are
# discovered by the engine but never selected by the view-model state machine.)
PLAYED_ACTIONS = ("draw", "idle", "move", "move_start", "move_end", "reload", "shoot")
ALL_AUTHORED = PLAYED_ACTIONS

CLIP_DURATIONS = {
    "draw": M4A1_DRAW_TIME,
    "idle": 3.0,
    "move": 0.60,
    "move_start": 0.14,
    "move_end": 0.24,
    "reload": M4A1_RELOAD_TIME,
    "shoot": 0.32,
}
LOOPING = {"idle", "move"}


# ── Quaternion / pose helpers ───────────────────────────────────────────────────
def qmul(a, b):
    return sm.quat_mul(a, b)


def qnorm(q):
    return sm.quat_normalize(q)


def qaxis(axis, deg):
    return sm.quat_from_axis_angle(axis, deg)


def qslerp(a, b, t):
    return sm.quat_slerp(qnorm(a), qnorm(b), t)


def load_base_pose(path: Path | None = None) -> dict:
    raw = json.loads(Path(path or (HERE / "base_pose.json")).read_text())
    return {name: {"pos": list(v["pos"]), "rot": list(v["rot"])} for name, v in raw["parts"].items()}


def new_pose(base: dict) -> dict:
    return {name: {"pos": list(v["pos"]), "rot": list(v["rot"])} for name, v in base.items()}


def translate(P: dict, name: str, delta) -> None:
    """Offset a bone's local position, expressed in its parent's axes (raw file units)."""
    d = P[name]["pos"]
    d[0] += float(delta[0])
    d[1] += float(delta[1])
    d[2] += float(delta[2])


def rotate(P: dict, name: str, axis, deg: float) -> None:
    """Rotate a bone about its own origin, around an axis in its parent's frame.

    Local = R(base) * R(delta) * T(pos); sfmodel's quaternion product order puts the parent-space
    rotation on the left (M(qmul(qd, q)) = M(q) * M(qd) for row vectors).
    """
    if abs(deg) < 1e-9:
        return
    P[name]["rot"] = qnorm(qmul(qaxis(axis, deg), P[name]["rot"]))


def clone_pose(P: dict) -> dict:
    return {n: {"pos": list(v["pos"]), "rot": list(v["rot"])} for n, v in P.items()}


def blend_pose(a: dict, b: dict, t: float) -> dict:
    """Interpolate every bone (position linear, rotation slerp).  t=0 -> a, t=1 -> b."""
    t = max(0.0, min(1.0, float(t)))
    out = {}
    for name, pa in a.items():
        if name not in b:
            continue
        pb = b[name]
        out[name] = {
            "pos": [pa["pos"][k] + (pb["pos"][k] - pa["pos"][k]) * t for k in range(3)],
            "rot": list(qslerp(pa["rot"], pb["rot"], t)),
        }
    return out


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def ease_io(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def pulse(a: float, b: float, x: float) -> float:
    if x <= a or x >= b:
        return 0.0
    return math.sin(math.pi * (x - a) / (b - a))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# ── Clip reading / writing ──────────────────────────────────────────────────────
def read_clip_bytes(blob: bytes) -> dict:
    return sfcore.read_model_bytes(blob)


def clip_duration(clip: dict) -> float:
    return sm.clip_duration(clip)


def sample_local(clip: dict, t: float) -> dict:
    """Local (pos, rot) per motion part at time t; static fields for parts without tracks."""
    out = {}
    for p in clip.get("motion", []):
        pos = sm._sample_vec(p.get("pos_times", []), p.get("positions", []), t) if p.get("positions") else p.get("pos", (0, 0, 0))
        rot = sm._sample_quat(p.get("rot_times", []), p.get("rotations", []), t) if p.get("rotations") else p.get("rot", (0, 0, 0, 1))
        out[p["name"]] = (tuple(pos), qnorm(rot))
    return out


def build_clip_model(base: dict, duration: float, pose_fn, fps: int = KFPS) -> dict:
    """Bake pose_fn(t) into an engine clip model (motion parts with pos/rot tracks).

    Parts that do not change from the t=0 pose stay as static parts.  Every base part is written
    with its t=0 transform so the clip is self-contained on the merged weapon rig.
    """
    nkeys = max(1, int(round(duration * fps)))
    times = [round(i * duration / nkeys, 6) for i in range(nkeys + 1)]
    samples = [pose_fn(t) for t in times]
    start = samples[0]
    motion = []
    for name, p0 in start.items():
        pos_track, rot_track = [], []
        varying_pos = varying_rot = False
        for P in samples[1:]:
            q = P[name]
            if max(abs(q["pos"][k] - p0["pos"][k]) for k in range(3)) > 1e-3:
                varying_pos = True
            if abs(sum(q["rot"][k] * p0["rot"][k] for k in range(4))) < 1.0 - 1e-6:
                varying_rot = True
        if varying_pos:
            pos_track = [list(P[name]["pos"]) for P in samples]
        if varying_rot:
            rot_track = [list(P[name]["rot"]) for P in samples]
        motion.append({
            "name": name,
            "pos": list(p0["pos"]),
            "rot": list(p0["rot"]),
            "scale": (1.0, 1.0, 1.0),
            "pos_times": times if varying_pos else [],
            "positions": pos_track,
            "rot_times": times if varying_rot else [],
            "rotations": rot_track,
        })
    return {"kind": "LMA", "nodes": [], "meshes": [], "materials": [], "motion": motion}


def write_clip_bytes(clip: dict) -> bytes:
    blob = sfcore.write_lma(clip)
    return b"LMA " + bytes((1, 1, 0)) + blob[7:]


def build_sfm(entries: list[tuple[str, float]]) -> bytes:
    """Build the .sfm clip manifest the engine reads with read_clip_speeds."""
    out = bytearray(struct.pack("<I", len(entries)))
    for name, speed in entries:
        raw = name.encode("ascii")
        out += struct.pack("<I", len(raw)) + raw + struct.pack("<f", float(speed))
    return bytes(out)


# ── Weapon archive access ───────────────────────────────────────────────────────
def norm_key(name: str) -> str:
    return name.replace("\\", "/").lstrip("/").lower()


class WeaponAssets:
    """M4A1 entries read straight from one or more .sff archives (earlier archive wins)."""

    def __init__(self, archives):
        self.entries: dict[str, tuple[str, bytes]] = {}
        for archive in archives:
            if archive is None:
                continue
            for name, blob in sfcore.read_archive_all(archive):
                key = norm_key(name)
                if key not in self.entries:
                    self.entries[key] = (name, blob)

    def find(self, suffix: str) -> tuple[str, bytes] | None:
        s = norm_key(suffix)
        for key, val in self.entries.items():
            if key.endswith(s):
                return val
        return None

    def require(self, suffix: str) -> tuple[str, bytes]:
        got = self.find(suffix)
        if got is None:
            raise FileNotFoundError(f"entry matching {suffix!r} not found in archive")
        return got

    def find_clip(self, action: str) -> bytes | None:
        got = self.find(f"sf_a_m4a1/sf_a_m_m4a1_{action}.lma")
        if got is None:
            # Any leaf ending with *_<action>.LMA inside the M4A1 folder.
            for key, val in self.entries.items():
                if key.startswith("bhw/sf_a_m4a1/") and key.endswith(f"_{action}.lma"):
                    return val[1]
            return None
        return got[1]

    def load_merged(self) -> dict:
        """Merge rig + hands + gun exactly like Model.cpp's load_weapon()."""
        pieces = []
        for tag, suffix in (("rig:", "sf_a_b_m4a1.lma"), ("hands:", "sf_a_hand_m4a1.lma"), ("gun:", "sf_a_g_m4a1.lma")):
            got = self.find(f"sf_a_m4a1/{suffix}")
            if got is None:
                raise FileNotFoundError(f"missing M4A1 piece {suffix}")
            pieces.append((tag, sfcore.read_model_bytes(got[1])))
        nodes, index, mapped = [], {}, []
        for tag, m in pieces:
            remap = [None] * len(m["nodes"])
            for i, n in enumerate(m["nodes"]):
                key = n["name"].lower()
                if key in index:
                    remap[i] = index[key]
                else:
                    index[key] = len(nodes)
                    remap[i] = len(nodes)
                    nodes.append(copy.deepcopy(n))
            mapped.append((tag, m, remap))
        out = {"kind": "LMA", "nodes": nodes, "meshes": [], "materials": [], "motion": []}
        for tag, m, remap in mapped:
            mi0 = len(out["materials"])
            out["materials"].extend(copy.deepcopy(m.get("materials", [])))
            for me in m.get("meshes", []):
                me2 = copy.deepcopy(me)
                me2["node"] = remap[me["node"]]
                for s in me2["submeshes"]:
                    s["material"] = s.get("material", 0) + mi0
                if me2.get("skin"):
                    me2["skin"] = [[[remap[b], w] for b, w in infl] for infl in me2["skin"]]
                node_name = m["nodes"][me["node"]]["name"] if me["node"] < len(m["nodes"]) else ""
                me2["part_name"] = tag + node_name
                out["meshes"].append(me2)
        return out

    def read_place(self) -> tuple[float, float, float]:
        raw = self.require("sf_a_m4a1.sfc")[1]
        if len(raw) < 281 + 12:
            raise ValueError("sfc too short to hold the view place")
        return struct.unpack_from("<3f", raw, 267 + 14)

    def read_speeds(self) -> dict[str, float]:
        got = self.find("sf_a_m4a1.sfm")
        if got is None:
            return {}
        b = got[1]
        if len(b) < 4:
            return {}
        count = struct.unpack_from("<I", b, 0)[0]
        at, out = 4, {}
        for _ in range(count):
            if at + 4 > len(b):
                break
            ln = struct.unpack_from("<I", b, at)[0]
            at += 4
            if ln > 256 or at + ln + 4 > len(b):
                break
            name = b[at:at + ln].decode("latin1")
            at += ln
            speed = struct.unpack_from("<f", b, at)[0]
            at += 4
            stem = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if "." in stem:
                stem = stem.rsplit(".", 1)[0]
            out[stem] = speed
        return out


# ── WeaponMotion.hpp port (exact formulas, used to reproduce first-person presentation) ──
def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _step_spring(x, v, target, omega, zeta, dt):
    if not (dt > 0.0):
        return (x if math.isfinite(x) else target), (v if math.isfinite(v) else 0.0)
    n = min(25, max(1, int(math.ceil(dt / 0.004))))
    h = dt / n
    k = omega * omega
    c = 2.0 * zeta * omega
    for _ in range(n):
        v += (-k * (x - target) - c * v) * h
        x += v * h
    if not (math.isfinite(x) and math.isfinite(v)):
        return target, 0.0
    return x, v


class WeaponMotion:
    """Python port of Shared/Game/WeaponMotion.hpp (patches 0820-0859)."""

    def __init__(self):
        self.time = 0.0
        self.bob_phase = 0.0
        self.ads_vis = self.ads_vel = 0.0
        self.sway_x = self.sway_y = 0.0
        self.kick_x = self.kick_x_v = 0.0
        self.kick_back = self.kick_back_v = 0.0
        self.kick_pitch = self.kick_pitch_v = 0.0
        self.kick_yaw = self.kick_yaw_v = 0.0
        self.kick_roll = self.kick_roll_v = 0.0
        self.dip = self.dip_v = 0.0
        self.sprint = self.tac = self.strafe = self.scope = 0.0
        self.last = {"offset": [0.0, 0.0, 0.0], "pitch": 0.0, "yaw": 0.0, "roll": 0.0}

    def kick(self, recoil_up, recoil_side, side, ads, heavy_barrel=False):
        steady = 1.0 - 0.45 * _clamp(ads, 0.0, 1.0)
        up = max(0.0, recoil_up) / 0.38
        sd = max(0.0, recoil_side) / 0.22 * steady
        sg = -1.0 if side < 0 else 1.0
        settle = 0.65 if heavy_barrel else 1.0
        self.kick_back_v = _clamp(self.kick_back_v + 24.0 * up * steady * settle, -90, 90)
        self.kick_pitch_v = _clamp(self.kick_pitch_v + 68.0 * up * steady * settle, -260, 260)
        self.kick_x_v = _clamp(self.kick_x_v + 15.0 * sd * sg, -90, 90)
        self.kick_yaw_v = _clamp(self.kick_yaw_v - 26.0 * sd * sg * settle, -160, 160)
        self.kick_roll_v = _clamp(self.kick_roll_v - 24.0 * sd * sg * settle, -160, 160)
        self.last = {"offset": [0.0, 0.0, 0.0], "pitch": 0.0, "yaw": 0.0, "roll": 0.0}

    def update(self, inp: dict, dt: float):
        d = _clamp(dt, 0.0, 0.1) if math.isfinite(dt) else 0.0
        if d > 0:
            self.time += d
        if not math.isfinite(self.time) or self.time > 1.0e6:
            self.time = 0.0
        alive = inp.get("alive", True)
        ads_target = _clamp(inp.get("ads", 0.0), 0.0, 1.0) if alive else 0.0
        self.ads_vis, self.ads_vel = _step_spring(self.ads_vis, self.ads_vel, ads_target, 23.0, 0.62, d)
        if abs(self.ads_vis - ads_target) < 1e-4 and abs(self.ads_vel) < 1e-3:
            self.ads_vis, self.ads_vel = ads_target, 0.0
        yaw_rate = pitch_rate = 0.0
        if d > 1e-4 and alive:
            yaw_rate = _clamp(inp.get("look_yaw", 0.0) / d, -720, 720)
            pitch_rate = _clamp(inp.get("look_pitch", 0.0) / d, -720, 720)
        sway_tx = _clamp(-yaw_rate * 0.0075, -2.2, 2.2)
        sway_ty = _clamp(pitch_rate * 0.0055, -1.6, 1.6)
        if d > 0:
            k = 1.0 - math.exp(-d / 0.055)
            self.sway_x += (sway_tx - self.sway_x) * k
            self.sway_y += (sway_ty - self.sway_y) * k
        heavy = inp.get("heavy", False)
        kw = 19.0 if heavy else 25.0
        for nm, om in (("kick_back", kw), ("kick_pitch", kw), ("kick_x", kw), ("kick_yaw", kw), ("kick_roll", kw), ("dip", 17.0)):
            x, v = _step_spring(getattr(self, nm), getattr(self, nm + "_v"), 0.0, om, 0.74 if nm != "dip" else 0.60, d)
            setattr(self, nm, x)
            setattr(self, nm + "_v", v)
        speed = max(0.0, inp.get("speed", 0.0)) if math.isfinite(inp.get("speed", 0.0)) else 0.0
        bob_amp = 0.0
        on_ground = inp.get("on_ground", True)
        if on_ground and speed > 10.0:
            self.bob_phase += speed * 0.032 * d
            if self.bob_phase > math.tau * 256.0:
                self.bob_phase = math.fmod(self.bob_phase, math.tau)
            bob_amp = _clamp(speed / 385.0, 0.0, 1.35) * (0.40 if inp.get("walking", False) else 1.0)
        if not alive:
            bob_amp = 0.0
        fwd = inp.get("forward_speed", 0.0)
        if not math.isfinite(fwd):
            fwd = 0.0
        strafe_s = _clamp(inp.get("strafe_speed", 0.0) / 385.0, -1.0, 1.0) if math.isfinite(inp.get("strafe_speed", 0.0)) else 0.0
        run_goal = alive and on_ground and not inp.get("walking", False) and not inp.get("ducked", False) and not inp.get("scoped", False) and inp.get("ads", 0.0) < 0.25 and fwd > 0.55 * 385.0 and fwd > 0.5 * speed
        sprint_goal = 1.0 if run_goal else 0.0
        tac_goal = 1.0 if (alive and inp.get("tac_sprint", False)) else 0.0
        if d > 0:
            self.sprint += (sprint_goal - self.sprint) * (1.0 - math.exp(-d / 0.09))
            if sprint_goal == 0.0 and self.sprint < 0.002:
                self.sprint = 0.0
            self.tac += (tac_goal - self.tac) * (1.0 - math.exp(-d / 0.07))
            if tac_goal == 0.0 and self.tac < 0.002:
                self.tac = 0.0
            str_goal = strafe_s if alive else 0.0
            self.strafe += (str_goal - self.strafe) * (1.0 - math.exp(-d / 0.08))
            if str_goal == 0.0 and abs(self.strafe) < 0.002:
                self.strafe = 0.0
        scope_goal = 1.0 if inp.get("scoped", False) else 0.0
        if d > 0:
            self.scope += (scope_goal - self.scope) * (1.0 - math.exp(-d / 0.065))
            if scope_goal == 0.0 and self.scope < 0.002:
                self.scope = 0.0
        self.last = self._compose(inp, bob_amp)
        return self.last

    def _compose(self, inp, bob_amp):
        # (pitch/yaw/roll are passed to Mat4 rotations as written in WeaponMotion.hpp)
        t = self.time
        bx = 0.14 * math.sin(t * 1.05) + 0.05 * math.sin(t * 0.47 + 1.1)
        by = 0.20 * math.sin(t * 0.82 + 0.6) + 0.04 * math.sin(t * 1.70 + 0.3)
        b_pitch = 0.28 * math.sin(t * 0.68 + 0.9) + 0.06 * math.sin(t * 1.30)
        b_yaw = 0.22 * math.sin(t * 0.55 + 0.2)
        b_roll = 0.30 * math.sin(t * 0.73 + 1.7)
        a = _clamp(self.ads_vis, 0.0, 1.0)
        steady = 1.0 - 0.92 * a
        kick_keep = 1.0 - 0.50 * a
        dip_keep = 1.0 - 0.60 * a
        ox = (self.sway_x - bx) * steady
        oy = (self.sway_y - by) * steady
        oz = 0.0
        pitch = (-0.55 * self.sway_y - b_pitch) * steady
        yaw = (0.60 * self.sway_x - b_yaw) * steady
        roll = (0.55 * self.sway_x - b_roll) * steady
        if bob_amp > 0.0:
            s = math.sin(self.bob_phase)
            c2 = 1.0 - math.cos(self.bob_phase * 2.0)
            ox += s * 0.42 * bob_amp * steady
            oy += -0.28 * c2 * bob_amp * steady
            roll += s * 0.60 * bob_amp * steady
            pitch += math.sin(self.bob_phase * 2.0) * 0.35 * bob_amp * steady
        tac_p = self.tac * steady
        sp = self.sprint * steady * (1.0 - tac_p)
        if sp > 0.0:
            ox -= 2.6 * sp
            oy -= 4.2 * sp
            oz -= 2.4 * sp
            pitch -= 14.0 * sp
            yaw += 10.0 * sp
            roll += 6.0 * sp
        if tac_p > 0.0:
            ox -= 1.4 * tac_p
            oy += 1.2 * tac_p
            oz += 4.2 * tac_p
            pitch += 5.0 * tac_p
            yaw -= 3.0 * tac_p
            roll -= 3.5 * tac_p
        roll -= 2.8 * self.strafe * steady
        ox += 0.35 * self.strafe * steady
        if self.dip != 0.0:
            oy += self.dip * dip_keep
            pitch += self.dip * 0.80 * dip_keep
            roll += self.dip * 0.14 * dip_keep
        mid = 4.0 * self.ads_vis * (1.0 - self.ads_vis)
        roll += 3.5 * mid
        yaw += 1.2 * mid
        pitch -= 0.8 * mid
        oy -= 0.35 * mid
        oz -= 0.25 * mid
        reload_left = inp.get("reload_left", 0.0)
        reload_total = inp.get("reload_total", 0.0)
        if reload_left > 0.0 and reload_total > 1e-3:
            u = _clamp(1.0 - reload_left / reload_total, 0.0, 1.0)
            tilt = smoothstep(0.0, 0.16, u) * (1.0 - smoothstep(0.84, 1.0, u))
            oy -= 5.4 * tilt
            ox -= 2.4 * tilt
            oz -= 2.0 * tilt
            pitch -= 20.0 * tilt
            yaw += 13.0 * tilt
            roll += 10.0 * tilt
            mag_out = pulse(0.17, 0.27, u)
            mag_in = pulse(0.43, 0.58, u)
            oy -= 1.8 * mag_out + 1.0 * mag_in
            oz -= 1.2 * mag_out
            pitch -= 4.5 * mag_out + 4.0 * mag_in
            roll += 3.0 * mag_out - 1.5 * mag_in
            act = pulse(0.63, 0.84, u)
            if act > 0.0:
                if inp.get("bolt_gun", False):
                    roll -= 21.0 * act
                    yaw += 9.0 * act
                    oz -= 3.0 * act
                    oy -= 1.0 * act
                    pitch -= 3.0 * act
                elif inp.get("pump_gun", False):
                    back = pulse(0.63, 0.735, u)
                    fwd2 = pulse(0.735, 0.84, u)
                    oz -= 3.6 * back
                    oz += 3.2 * fwd2
                    pitch += 2.6 * back - 1.8 * fwd2
                    roll += 3.5 * back
                else:
                    oz -= 2.0 * act
                    pitch += 1.6 * act
                    oy -= 0.5 * act
            up = pulse(0.84, 1.0, u)
            oy += 0.45 * up
            pitch += 1.2 * up
        draw_left = inp.get("draw_left", 0.0)
        draw_total = inp.get("draw_total", 0.0)
        if draw_left > 0.0 and draw_total > 1e-3:
            q = _clamp(1.0 - draw_left / draw_total, 0.0, 1.0)
            low = (1.0 - q) ** 3
            oy -= 9.0 * low
            oz -= 4.5 * low
            ox -= 1.8 * low
            pitch -= 26.0 * low
            roll += 9.0 * low
            yaw += 10.0 * low
        bolt_left = inp.get("bolt_left", 0.0)
        bolt_total = inp.get("bolt_total", 0.0)
        if bolt_left > 0.0 and bolt_total > 1e-3:
            bp = _clamp(1.0 - bolt_left / bolt_total, 0.0, 1.0)
            if inp.get("bolt_gun", False):
                env = math.sin(math.pi * bp)
                roll -= 15.0 * env
                yaw += 11.0 * env
                oz -= 4.0 * env
                oy -= 1.4 * env
                pitch -= 4.0 * env
            elif inp.get("pump_gun", False):
                back = pulse(0.05, 0.50, bp)
                fwd2 = pulse(0.50, 0.95, bp)
                oz -= 3.8 * back
                oz += 3.4 * fwd2
                pitch += 3.2 * back - 2.2 * fwd2
                roll += 4.0 * back
        if self.scope > 0.0:
            oy -= 16.0 * self.scope
            oz -= 7.0 * self.scope
            pitch -= 22.0 * self.scope
            roll += 5.0 * self.scope
        oz -= self.kick_back * kick_keep
        ox += self.kick_x * kick_keep
        oy += self.kick_pitch * 0.035 * kick_keep
        pitch += self.kick_pitch * kick_keep
        yaw += self.kick_yaw * kick_keep
        roll += self.kick_roll * kick_keep
        ox = _clamp(ox, -9.0, 9.0) if math.isfinite(ox) else 0.0
        oy = _clamp(oy, -26.0, 14.0) if math.isfinite(oy) else 0.0
        oz = _clamp(oz, -13.0, 9.0) if math.isfinite(oz) else 0.0
        pitch = _clamp(pitch, -46.0, 28.0) if math.isfinite(pitch) else 0.0
        yaw = _clamp(yaw, -32.0, 32.0) if math.isfinite(yaw) else 0.0
        roll = _clamp(roll, -26.0, 26.0) if math.isfinite(roll) else 0.0
        return {"offset": [ox, oy, oz], "pitch": pitch, "yaw": yaw, "roll": roll}

    def pose(self):
        return self.last


# The first-person preview renderer and presentation math live in m4view.py; re-export them so
# callers keep using one module (m4lib.render_fp_frame, m4lib.measured_metrics, ...).
from m4view import *  # noqa: E402,F401,F403
