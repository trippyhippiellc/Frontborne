#!/usr/bin/env python3
"""M4A1 first-person preview renderer and presentation math.

Split out of m4lib.py: engine camera space, ADS shift, WeaponMotion pose matrix, software
rasteriser, root-pose conversion and numeric metrics.  m4lib re-exports these names.
"""
from __future__ import annotations

import math

from m4lib import (sm, qaxis, qnorm, SCALE, lerp, SOCKET_FLAME, SOCKET_CARTRIDGE, SOCKET_DOT,
                   MAGAZINE, CHARGING_HANDLE, TRIGGER, LEFT_ROOT, GUN_BODY)

# ── First-person preview: engine camera space, ADS shift, WeaponMotion, near-plane clipping ──
NEAR_CM = 12.0
PIVOT = (0.0, -6.0, 38.0)


def _m_rot(axis, deg):
    return sm.m_from_quat(qaxis(axis, deg))


def wmot_matrix(mp):
    """Row-vector matrix for the WeaponMotion pose, exactly as GameWorld::pose_view_model builds L."""
    off = mp["offset"]
    M = sm.m_translation(off)
    M = sm.m_mul(M, sm.m_translation((-PIVOT[0], -PIVOT[1], -PIVOT[2])))
    M = sm.m_mul(M, _m_rot((1, 0, 0), mp["pitch"]))
    M = sm.m_mul(M, _m_rot((0, 1, 0), mp["yaw"]))
    M = sm.m_mul(M, _m_rot((0, 0, 1), mp["roll"]))
    M = sm.m_mul(M, sm.m_translation(PIVOT))
    return M


def raw_to_cam(p_raw, eye_raw):
    """Raw model point -> engine camera-space centimetres (right, up, forward)."""
    return (-(p_raw[2] - eye_raw[2]) * SCALE,
            (p_raw[1] - eye_raw[1]) * SCALE,
            (p_raw[0] - eye_raw[0]) * SCALE)


def raw_normal_to_cam(n_raw):
    nx, ny, nz = n_raw
    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (-nz / l, ny / l, nx / l)


def palette_for_part(part_name: str, material_i: int):
    """Readable flat colours for previews (the shipped gun JPEG/glove textures are not decoded)."""
    pn = part_name.lower()
    if "hand_right" in pn or "hand_left" in pn:
        if "band" in pn:
            return (44, 48, 52)
        return (158, 132, 104)          # glove / hand
    if "sf_a_g_m4a1_body" in pn:
        return (118, 124, 130)
    if "sf_a_g_m4a1_01" in pn:
        return (60, 62, 66)             # stock
    if "sf_a_g_m4a1_03" in pn:
        return (52, 54, 58)             # magazine
    if "sf_a_g_m4a1_06" in pn:
        return (66, 70, 72)             # handguard
    if "sf_a_g_m4a1_02" in pn:
        return (176, 148, 74)           # trigger (highlighted so its motion is readable)
    if "sf_a_g_m4a1_05" in pn:
        return (150, 152, 156)          # charging handle
    if "sf_a_g_m4a1_04" in pn:
        return (92, 96, 100)            # selector
    if "coupling" in pn:
        return (84, 88, 92)             # carry handle / rear sight
    return (70, 74, 78)


def pose_triangles(model: dict, clip: dict | None, t: float):
    """Flatten a posed, skinned merged model to raw-frame triangles with flat colours."""
    nodes = model["nodes"]
    bind_world = sm.bone_worlds(nodes)
    posed = sm.sample_pose(nodes, clip, t) if clip else bind_world
    tris = []
    for mesh in model["meshes"]:
        part = mesh.get("part_name", "")
        color = palette_for_part(part, mesh.get("material", 0))
        skinned = bool(mesh.get("skin"))
        node_i = mesh.get("node", 0)
        place = sm.m_identity() if skinned else (posed[node_i] if node_i < len(posed) else sm.m_identity())
        for sub in mesh.get("submeshes", []):
            verts, idxs = sub.get("vertices", []), sub.get("indices", [])
            if not verts or not idxs:
                continue
            if skinned:
                pv = sm.skin_positions(mesh, verts, bind_world, posed)
            else:
                pv = []
                for v in verts:
                    p = sm.m_point(place, v["pos"])
                    n = sm.m_vector(place, v["normal"])
                    pv.append((p, n))
            for k in range(0, len(idxs) - 2, 3):
                a, b, c = idxs[k], idxs[k + 1], idxs[k + 2]
                tris.append((pv[a][0], pv[b][0], pv[c][0], pv[a][1], pv[b][1], pv[c][1], color))
    return tris


def _clip_near(poly, near):
    """Clip a camera-space polygon [(x,y,z,nx,ny,nz)] against z >= near."""
    out = []
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        ain, bin_ = a[2] >= near, b[2] >= near
        if ain:
            out.append(a)
        if ain != bin_:
            t = (near - a[2]) / (b[2] - a[2])
            out.append(tuple(a[k] + (b[k] - a[k]) * t for k in range(6)))
    return out


def render_camera_tris(tris_cam, width, height, fov_v_deg, near=NEAR_CM, bg=(22, 25, 30)):
    """Rasterize Gouraud-lit triangles given in engine camera space (cm).  Returns RGBA bytes."""
    w, h = width, height
    focal = (h * 0.5) / math.tan(math.radians(fov_v_deg) * 0.5)
    cx, cy = w * 0.5, h * 0.5
    img = bytearray(w * h * 4)
    top = bg
    bot = (10, 12, 15)
    for y in range(h):
        t = y / max(1, h - 1)
        row = bytes((int(top[0] + (bot[0] - top[0]) * t), int(top[1] + (bot[1] - top[1]) * t),
                     int(top[2] + (bot[2] - top[2]) * t), 255)) * w
        img[y * w * 4:(y + 1) * w * 4] = row
    zbuf = [1e30] * (w * h)
    light = (-0.35, 0.75, -0.55)
    ll = math.sqrt(sum(x * x for x in light))
    light = tuple(x / ll for x in light)

    def shade(n, col):
        nd = n[0] * light[0] + n[1] * light[1] + n[2] * light[2]
        k = 0.42 + 0.62 * max(0.0, nd) + 0.10 * max(0.0, 1.0 - abs(n[2]))
        return (min(255, col[0] * k), min(255, col[1] * k), min(255, col[2] * k))

    drawn = 0
    for pa, pb, pc, na, nb, nc, col in tris_cam:
        poly = [(pa[0], pa[1], pa[2], *na), (pb[0], pb[1], pb[2], *nb), (pc[0], pc[1], pc[2], *nc)]
        if not any(v[2] >= near for v in poly):
            continue
        if all(v[2] < near for v in poly):
            continue
        clipped = _clip_near(poly, near) if any(v[2] < near for v in poly) else poly
        if len(clipped) < 3:
            continue
        for i in range(1, len(clipped) - 1):
            tri = (clipped[0], clipped[i], clipped[i + 1])
            sx = [cx + v[0] * focal / v[2] for v in tri]
            sy = [cy - v[1] * focal / v[2] for v in tri]
            ax, bx_, cxx = sx
            ay, by_, cyy = sy
            ex0, ey0 = cxx - bx_, cyy - by_
            ex1, ey1 = ax - cxx, ay - cyy
            ex2, ey2 = bx_ - ax, by_ - ay
            area = (ax - bx_) * ey0 - (ay - by_) * ex0
            if abs(area) < 1e-9:
                continue
            inv_area = 1.0 / area
            minx = max(0, int(min(sx)))
            maxx = min(w - 1, int(max(sx)) + 1)
            miny = max(0, int(min(sy)))
            maxy = min(h - 1, int(max(sy)) + 1)
            if minx > maxx or miny > maxy:
                continue
            cols = [shade((v[3], v[4], v[5]), col) for v in tri]
            iz = [1.0 / v[2] for v in tri]
            z0, z1, z2 = tri[0][2], tri[1][2], tri[2][2]
            for py in range(miny, maxy + 1):
                syc = py + 0.5
                w0 = (minx + 0.5 - bx_) * ey0 - (syc - by_) * ex0
                w1 = (minx + 0.5 - cxx) * ey1 - (syc - cyy) * ex1
                w2 = (minx + 0.5 - ax) * ey2 - (syc - ay) * ex2
                row = py * w
                for px in range(minx, maxx + 1):
                    if (area > 0 and w0 >= 0 and w1 >= 0 and w2 >= 0) or (area < 0 and w0 <= 0 and w1 <= 0 and w2 <= 0):
                        b0, b1, b2 = w0 * inv_area, w1 * inv_area, w2 * inv_area
                        invz = b0 * iz[0] + b1 * iz[1] + b2 * iz[2]
                        z = 1.0 / invz
                        pi = row + px
                        if z < zbuf[pi]:
                            zbuf[pi] = z
                            # Perspective-correct depth; shade per vertex (Gouraud) via barycentrics.
                            pz0 = b0 / z0 * z
                            pz1 = b1 / z1 * z
                            pz2 = b2 / z2 * z
                            r = cols[0][0] * pz0 + cols[1][0] * pz1 + cols[2][0] * pz2
                            g = cols[0][1] * pz0 + cols[1][1] * pz1 + cols[2][1] * pz2
                            b = cols[0][2] * pz0 + cols[1][2] * pz1 + cols[2][2] * pz2
                            o = pi * 4
                            img[o] = 255 if r > 255 else int(r)
                            img[o + 1] = 255 if g > 255 else int(g)
                            img[o + 2] = 255 if b > 255 else int(b)
                    w0 += ey0
                    w1 += ey1
                    w2 += ey2
            drawn += 1
    return w, h, bytes(img), {"triangles_drawn": drawn}


def render_fp_frame(assets: WeaponAssets, model: dict, clip: dict | None, t: float, wmot: WeaponMotion,
                    ads: float = 0.0, width: int = 960, height: int = 540, eye_raw=None, sight_name=SOCKET_FLAME):
    """Render one first-person frame with the engine's own view-model presentation.

    ads: game ADS blend 0..1.  The engine centres `sight_name` (default: the muzzle socket, as
    GameWorld.cpp does); pass "sf_a_o_m4a1_dot" to preview the proposed sight-line alignment.
    """
    place = assets.read_place()
    if eye_raw is None:
        eye_raw = (-place[0], -place[1], -place[2])
    fov_x_hip = 80.0
    ads_zoom = 1.0
    ads_fov = max(20.0, min(fov_x_hip, 65.0 / ads_zoom))
    fov_x = fov_x_hip + (ads_fov - fov_x_hip) * ads
    world_fov_y = 2.0 * math.degrees(math.atan(math.tan(math.radians(fov_x * 0.5)) / (16.0 / 9.0)))
    vm_fov = lerp(56.0, world_fov_y, ads)

    raw_tris = pose_triangles(model, clip, t)
    # Pose the named sight/socket bone.
    nodes = model["nodes"]
    posed = sm.sample_pose(nodes, clip, t) if clip else sm.bone_worlds(nodes)
    idx = {n["name"]: i for i, n in enumerate(nodes)}
    sight_raw = (0.0, 0.0, 0.0)
    if sight_name in idx:
        sight_raw = sm.m_point(posed[idx[sight_name]], (0.0, 0.0, 0.0))
    cs0 = raw_to_cam(sight_raw, eye_raw)
    local = (-cs0[0] * ads, -cs0[1] * ads, 8.0 * ads)
    L = wmot_matrix(wmot.pose()) if wmot is not None else sm.m_identity()
    Lrot = ((L[0][0], L[0][1], L[0][2], 0.0), (L[1][0], L[1][1], L[1][2], 0.0), (L[2][0], L[2][1], L[2][2], 0.0), (0.0, 0.0, 0.0, 1.0))
    out = []
    for pa, pb, pc, na, nb, nc, col in raw_tris:
        cam_pts = []
        for p, n in ((pa, na), (pb, nb), (pc, nc)):
            cp = raw_to_cam(p, eye_raw)
            cn = raw_normal_to_cam(n)
            cp = (cp[0] + local[0], cp[1] + local[1], cp[2] + local[2])
            cp = sm.m_point(L, cp)
            cn = sm.m_vector(Lrot, cn)
            cam_pts.append((cp[0], cp[1], cp[2], cn[0], cn[1], cn[2]))
        out.append((cam_pts[0][:3], cam_pts[1][:3], cam_pts[2][:3],
                    cam_pts[0][3:], cam_pts[1][3:], cam_pts[2][3:], col))
    return render_camera_tris(out, width, height, vm_fov), {
        "fov_vm": vm_fov, "fov_world_x": fov_x, "ads_local": local, "eye_raw": eye_raw,
        "sight_raw": sight_raw, "sight_cam": cs0, "wmot": wmot.pose() if wmot else None,
    }


# Camera-from-raw orthogonal map (row-vector): raw +X -> cam +Z, raw +Y -> cam +Y, raw -Z -> cam +X.
R_CAM_FROM_RAW = ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0))


def mat3_mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def mat3_transpose(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def quat_from_mat(m3):
    """Quaternion of a pure row-vector rotation matrix (see m_from_quat for the inverse)."""
    # The standard column-vector matrix is the transpose of the row-vector matrix.
    r00, r01, r02 = m3[0][0], m3[1][0], m3[2][0]
    r10, r11, r12 = m3[0][1], m3[1][1], m3[2][1]
    r20, r21, r22 = m3[0][2], m3[1][2], m3[2][2]
    tr = r00 + r11 + r22
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        q = ((r21 - r12) / s, (r02 - r20) / s, (r10 - r01) / s, 0.25 * s)
    elif r00 > r11 and r00 > r22:
        s = math.sqrt(1.0 + r00 - r11 - r22) * 2.0
        q = (0.25 * s, (r01 + r10) / s, (r02 + r20) / s, (r21 - r12) / s)
    elif r11 > r22:
        s = math.sqrt(1.0 + r11 - r00 - r22) * 2.0
        q = ((r01 + r10) / s, 0.25 * s, (r12 + r21) / s, (r02 - r20) / s)
    else:
        s = math.sqrt(1.0 + r22 - r00 - r11) * 2.0
        q = ((r02 + r20) / s, (r12 + r21) / s, 0.25 * s, (r10 - r01) / s)
    return qnorm(q)


# Camera eye in raw model units from the shipped BHW/sf_a_m4a1/sf_a_m4a1.sfc view place.
EYE_RAW_DEFAULT = (167.76699829101562, 87.58409881591797, 58.37009811401367)


def camera_matrix_to_root_pose(M, eye_raw=EYE_RAW_DEFAULT):
    """Turn a camera-space rigid transform (row-vector, cm) into a raw model-root (pos, rot).

    A clip can rotate/translate the whole first-person rig by giving SF_B_hand_right_01 (the
    parentless model root) a local transform.  raw_to_cam(p) = p * R_CAM_FROM_RAW * SCALE + c0,
    so a camera-space p' = p * Rcam + tc is realised by:
        R_root = R_C * Rcam * R_C^-1
        t_root = (c0 * Rcam - c0 + tc) * R_C^-1 / SCALE
    which rotates the rig about the camera, not about the raw file origin.
    """
    Rcam = ((M[0][0], M[0][1], M[0][2]), (M[1][0], M[1][1], M[1][2]), (M[2][0], M[2][1], M[2][2]))
    Rc_inv = mat3_transpose(R_CAM_FROM_RAW)
    Rraw = mat3_mul(mat3_mul(R_CAM_FROM_RAW, Rcam), Rc_inv)
    q = quat_from_mat(Rraw)
    c0 = (eye_raw[2] * SCALE, -eye_raw[1] * SCALE, -eye_raw[0] * SCALE)
    tc = (M[3][0], M[3][1], M[3][2])
    v = [sum(c0[i] * Rcam[i][j] for i in range(3)) - c0[j] + tc[j] for j in range(3)]
    tr = [sum(v[i] * Rc_inv[i][j] for i in range(3)) / SCALE for j in range(3)]
    return (tr, list(q))


def measured_metrics(model: dict, clip: dict | None, t: float, place=(-167.767, -87.584, -58.370)):
    """Numeric presentation metrics used by validate.py (screen-space and socket checks)."""
    nodes = model["nodes"]
    posed = sm.sample_pose(nodes, clip, t) if clip else sm.bone_worlds(nodes)
    idx = {n["name"]: i for i, n in enumerate(nodes)}
    eye_raw = (-place[0], -place[1], -place[2])
    def rawpos(name, local=(0, 0, 0)):
        return sm.m_point(posed[idx[name]], local) if name in idx else None
    out = {"raw": {}, "engine_cm": {}}
    for name in (SOCKET_FLAME, SOCKET_CARTRIDGE, SOCKET_DOT, MAGAZINE, CHARGING_HANDLE, TRIGGER, LEFT_ROOT, GUN_BODY):
        p = rawpos(name)
        if p is not None:
            out["raw"][name] = p
            out["engine_cm"][name] = raw_to_cam(p, eye_raw)
    return out
