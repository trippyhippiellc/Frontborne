#!/usr/bin/env python3
"""Frontborne model helpers: write LMA/FXA/FXM, compare files, and pose/skin them.

Built on sfcore.py's reader (a line-for-line mirror of the game's Shared/SF/Lma.cpp).
Python 3.12 standard library only.  The halves of the API live in two modules that this
file re-exports at its end:

  sfmodel_write.py  write_model and the chunk writers
  sfmodel_io.py     compare_models, summarize_model, the editable JSON form, skin sidecar

The file frame is the game's model frame: +Y up, +X along the barrel (weapons) or the
model's left/right axis (characters), +Z depth.  Shared/SF/Model.cpp maps it into the
engine frame with engine = (-z, y, x) and scales by 0.5 cm per unit (kSfToCm).
"""
from __future__ import annotations

import math
import struct
from sfcore import *  # noqa: F401,F403


def encode_name(name: str) -> bytes:
    """Reverse of sfcore.decode_name: cp949 first, then the 1:1 latin1 bytes a non-cp949 name
    came in as (some shipped weapon texture stems hold raw CP949 bytes that are not valid
    CP949 text), and only then a lossy ASCII fallback for hand-typed names."""
    try:
        return name.encode("cp949")
    except UnicodeEncodeError:
        pass
    try:
        return name.encode("latin1")
    except UnicodeEncodeError:
        return name.encode("ascii", "replace")


# ── 4x4 matrices and quaternions (row vectors: v' = v * M, translation in row 3) ──
def m_identity():
    return ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))


def m_mul(a, b):
    return tuple(tuple(a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] + a[i][3] * b[3][j] for j in range(4)) for i in range(4))


def m_point(m, v):
    x, y, z = v
    return (x * m[0][0] + y * m[1][0] + z * m[2][0] + m[3][0],
            x * m[0][1] + y * m[1][1] + z * m[2][1] + m[3][1],
            x * m[0][2] + y * m[1][2] + z * m[2][2] + m[3][2])


def m_vector(m, v):
    x, y, z = v
    return (x * m[0][0] + y * m[1][0] + z * m[2][0],
            x * m[0][1] + y * m[1][1] + z * m[2][1],
            x * m[0][2] + y * m[1][2] + z * m[2][2])


def m_translation(t):
    return ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (float(t[0]), float(t[1]), float(t[2]), 1.0))


def m_scale(s):
    return ((float(s[0]), 0.0, 0.0, 0.0), (0.0, float(s[1]), 0.0, 0.0), (0.0, 0.0, float(s[2]), 0.0), (0.0, 0.0, 0.0, 1.0))


def m_from_quat(q):
    """Mat4::from_quaternion in Shared/Engine/Core/Math.hpp."""
    x, y, z, w = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0.0),
            (2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0.0),
            (2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0.0),
            (0.0, 0.0, 0.0, 1.0))


def m_inverse_rigid(m):
    """Inverse of a rotation + translation matrix (row-vector convention)."""
    r = tuple(tuple(m[j][i] for j in range(3)) + (0.0,) for i in range(3))
    t = m[3]
    it = (-(t[0] * r[0][0] + t[1] * r[1][0] + t[2] * r[2][0]),
          -(t[0] * r[0][1] + t[1] * r[1][1] + t[2] * r[2][1]),
          -(t[0] * r[0][2] + t[1] * r[1][2] + t[2] * r[2][2]))
    return r + ((it[0], it[1], it[2], 1.0),)


def quat_normalize(q):
    l = math.sqrt(sum(float(c) * float(c) for c in q[:4]))
    if l <= 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (q[0] / l, q[1] / l, q[2] / l, q[3] / l)


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def quat_slerp(a, b, t):
    """eng::slerp in Shared/Engine/Core/Math.hpp."""
    d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
    if d < 0:
        d = -d
        b = (-b[0], -b[1], -b[2], -b[3])
    if d > 0.9995:
        return quat_normalize((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
                               a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t))
    theta = math.acos(max(-1.0, min(1.0, d)))
    s = math.sin(theta)
    wa, wb = math.sin((1 - t) * theta) / s, math.sin(t * theta) / s
    return quat_normalize((a[0] * wa + b[0] * wb, a[1] * wa + b[1] * wb, a[2] * wa + b[2] * wb, a[3] * wa + b[3] * wb))


def quat_from_axis_angle(axis, deg):
    x, y, z = axis
    l = math.sqrt(x * x + y * y + z * z) or 1.0
    h = math.radians(deg) * 0.5
    s = math.sin(h) / l
    return (x * s, y * s, z * s, math.cos(h))


def node_local(node) -> tuple:
    """Scale * rotation * translation, the bind local matrix of one LMA node."""
    rot = list(node.get("rot", (0, 0, 0, 1)))[:4]
    pos = node.get("pos", (0, 0, 0))
    sc = node.get("scale", (1, 1, 1))
    return m_mul(m_mul(m_scale(sc), m_from_quat(quat_normalize(rot))), m_translation(pos))


def bone_parents(nodes) -> list[int]:
    """Parent index per node, matched by name (lower case), -1 for a root or missing parent."""
    index = {}
    for i, n in enumerate(nodes):
        name = (n.get("name") or "").lower()
        if name and name not in index:
            index[name] = i
    out = []
    for i, n in enumerate(nodes):
        p = index.get((n.get("parent") or "").lower(), -1)
        out.append(-1 if p == i else p)
    return out


def bone_rest(model: dict) -> list[dict]:
    """Each node's bind-pose model-space position (native units) and parent, for rig rebuilds.

    head = translation of bone_worlds(nodes)[i] * (1,1,1,1): the origin of that node's local
    frame in model space.  A tool that rebuilds the skeleton (the Blender importer) places a
    bone there; it is enough to show the skeleton and to parent it, not to reproduce the local
    rotations of the bind pose.
    """
    nodes = model.get("nodes", [])
    worlds = bone_worlds(nodes)
    out = []
    for i, n in enumerate(nodes):
        w = worlds[i]
        out.append({"name": n.get("name", ""), "parent": n.get("parent", ""),
                    "head": [round(float(w[3][0]), 4), round(float(w[3][1]), 4), round(float(w[3][2]), 4)],
                    "pos": [round(float(c), 4) for c in n.get("pos", (0, 0, 0))[:3]],
                    "rot": [round(float(c), 6) for c in list(n.get("rot", (0, 0, 0, 1)))[:4]],
                    "scale": [round(float(c), 4) for c in n.get("scale", (1, 1, 1))[:3]]})
    return out


def bone_worlds(nodes) -> list[tuple]:
    """Bind-pose model-space matrix per node; a parent always resolves before its child."""
    parents = bone_parents(nodes)
    n = len(nodes)
    order, state = [], [0] * n

    def visit(i, depth=0):
        if state[i] == 2 or depth > n:
            return
        state[i] = 1
        p = parents[i]
        if p >= 0 and state[p] != 2:
            if state[p] == 1:  # a loop: treat as root
                parents[i] = -1
            else:
                visit(p, depth + 1)
        state[i] = 2
        order.append(i)

    for i in range(n):
        visit(i)
    world = [None] * n
    for i in order:
        local = node_local(nodes[i])
        p = parents[i]
        world[i] = m_mul(local, world[p]) if p >= 0 else local
    return world


# ── Animation sampling and skinning ────────────────────────────────────────────
def _sample_vec(times, values, t):
    if len(values) == 1 or t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    i = 1
    while i + 1 < len(times) and times[i] < t:
        i += 1
    span = times[i] - times[i - 1]
    f = (t - times[i - 1]) / span if span > 1e-8 else 0.0
    a, b = values[i - 1], values[i]
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)


def _sample_quat(times, values, t):
    if len(values) == 1 or t <= times[0]:
        return quat_normalize(values[0])
    if t >= times[-1]:
        return quat_normalize(values[-1])
    i = 1
    while i + 1 < len(times) and times[i] < t:
        i += 1
    span = times[i] - times[i - 1]
    f = (t - times[i - 1]) / span if span > 1e-8 else 0.0
    return quat_slerp(quat_normalize(values[i - 1]), quat_normalize(values[i]), f)


def clip_times(clip: dict) -> list[float]:
    """Every key time of a clip file, sorted (what Model.cpp's convert_clip shares out)."""
    stamps = set()
    for part in clip.get("motion", []):
        stamps.update(part.get("pos_times", []))
        stamps.update(part.get("rot_times", []))
    return sorted(stamps) or [0.0]


def clip_duration(clip: dict) -> float:
    return max(clip_times(clip))


def clip_part_names(clip: dict) -> list[str]:
    return [p.get("name", "") for p in clip.get("motion", [])]


def sample_pose(nodes, clip: dict | None, t: float) -> list[tuple]:
    """Model-space matrix per node at time t (seconds).  clip=None gives the bind pose.

    Same rule as sf::sample_animation: a clip part replaces its bone's position and
    rotation; the bone's bind scale stays; a bone the clip does not drive keeps its bind.
    Bones of `nodes` are matched to clip parts by exact name, then case-insensitive.
    """
    bind_world = bone_worlds(nodes)
    if clip is None:
        return bind_world
    by_name = {}
    for i, n in enumerate(nodes):
        nm = n.get("name", "")
        by_name.setdefault(nm, i)
        by_name.setdefault(nm.lower(), i)
    parents = bone_parents(nodes)
    # Order parents before children (bone_worlds already walks that way; mirror it here).
    order = sorted(range(len(nodes)), key=lambda i: _depth(parents, i))
    override = {}
    for part in clip.get("motion", []):
        i = by_name.get(part.get("name", ""), by_name.get(part.get("name", "").lower()))
        if i is None:
            continue
        pos = _sample_vec(part["pos_times"], part["positions"], t) if part.get("positions") else part.get("pos", (0, 0, 0))
        rot = _sample_quat(part["rot_times"], part["rotations"], t) if part.get("rotations") else quat_normalize(part.get("rot", (0, 0, 0, 1)))
        sc = nodes[i].get("scale", (1, 1, 1))
        override[i] = m_mul(m_mul(m_scale(sc), m_from_quat(rot)), m_translation(pos))
    world = [None] * len(nodes)
    for i in order:
        local = override.get(i) or node_local(nodes[i])
        p = parents[i]
        if p >= 0 and world[p] is not None:
            world[i] = m_mul(local, world[p])
        else:
            world[i] = m_mul(local, bind_world[i]) if i in override else bind_world[i]
    return world


def _depth(parents, i):
    d = 0
    while parents[i] >= 0 and d <= len(parents):
        i = parents[i]
        d += 1
    return d


def skin_positions(mesh: dict, vertices, bind_world, posed_world):
    """Deform submesh vertices [(pos, normal), ...] of one skinned mesh by a pose.

    bind_world/posed_world are per-node model-space matrices of the *skeleton* the mesh's
    skin indices point into (the mesh file's own node list, 0..n-1).
    """
    skin = mesh.get("skin")
    n = len(bind_world)
    inv = [m_inverse_rigid(bind_world[i]) for i in range(n)]
    out = []
    for v in vertices:
        orig = v.get("original", 0)
        infl = skin[orig] if skin and orig < len(skin) else None
        if not infl:
            out.append((tuple(v["pos"]), tuple(v["normal"])))
            continue
        acc = [0.0, 0.0, 0.0]
        nm = [0.0, 0.0, 0.0]
        tw = 0.0
        for bone, w in infl:
            if bone >= n or w <= 0:
                continue
            m = m_mul(inv[bone], posed_world[bone])
            p = m_point(m, v["pos"])
            nn = m_vector(m, v["normal"])
            acc[0] += p[0] * w
            acc[1] += p[1] * w
            acc[2] += p[2] * w
            nm[0] += nn[0] * w
            nm[1] += nn[1] * w
            nm[2] += nn[2] * w
            tw += w
        if tw <= 0:
            out.append((tuple(v["pos"]), tuple(v["normal"])))
            continue
        l = math.sqrt(nm[0] ** 2 + nm[1] ** 2 + nm[2] ** 2) or 1.0
        out.append(((acc[0] / tw, acc[1] / tw, acc[2] / tw), (nm[0] / l, nm[1] / l, nm[2] / l)))
    return out


# The rest of the public API lives in the modules below and is re-exported here:
#   sfmodel_write.py  write_model (LMA/FXA/FXM writer)
#   sfmodel_io.py     compare_models, summarize_model, model_to_json, model_from_json,
#                     skin_sidecar, apply_skin_table, node_tree_lines
from sfmodel_write import *  # noqa: E402,F401,F403
from sfmodel_io import *  # noqa: E402,F401,F403
