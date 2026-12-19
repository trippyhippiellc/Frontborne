"""Small software rasteriser for the gun sample previews (pure Python, no third-party modules).

Renders a MeshBuilder with the generated atlas texture: perspective z-buffer, per-pixel
texture lookup, two diffuse lights, a rim light and specular from the atlas alpha channel.
"""
from __future__ import annotations

import math
from array import array

from gunlib import FONT, TEX, vcross, vdot, vnorm, vsub


def _text(rgba, W, H, x, y, text, scale, color):
    cx = x
    for ch in text:
        g = FONT.get(ch, FONT[" "])
        for ry in range(7):
            for rx in range(5):
                if g[ry][rx] == "#":
                    for dy in range(scale):
                        for dx in range(scale):
                            px, py = cx + rx * scale + dx, y + ry * scale + dy
                            if 0 <= px < W and 0 <= py < H:
                                o = (py * W + px) * 4
                                rgba[o], rgba[o + 1], rgba[o + 2] = color
        cx += 6 * scale
    return cx - x


def _rect(rgba, W, H, x0, y0, x1, y1, color, alpha=255):
    for py in range(max(0, y0), min(H, y1)):
        o = (py * W + max(0, x0)) * 4
        for px in range(max(0, x0), min(W, x1)):
            if alpha >= 255:
                rgba[o], rgba[o + 1], rgba[o + 2] = color
            else:
                a = alpha / 255.0
                rgba[o] = int(rgba[o] * (1 - a) + color[0] * a)
                rgba[o + 1] = int(rgba[o + 1] * (1 - a) + color[1] * a)
                rgba[o + 2] = int(rgba[o + 2] * (1 - a) + color[2] * a)
            o += 4


def _background(W, H):
    """Dark slate studio backdrop with a soft glow behind the gun."""
    buf = bytearray(W * H * 4)
    cx, cy = W * 0.5, H * 0.52
    inv = 1.0 / (W * 0.62)
    for y in range(H):
        t = y / float(H - 1)
        r0, g0, b0 = 30 - 14 * t, 34 - 15 * t, 41 - 17 * t
        dy = (y - cy) * (W / float(H)) * inv
        o = y * W * 4
        for x in range(W):
            dx = (x - cx) * inv
            glow = max(0.0, 1.0 - math.sqrt(dx * dx + dy * dy))
            glow = glow * glow * 26.0
            buf[o] = int(min(255, r0 + glow * 0.95))
            buf[o + 1] = int(min(255, g0 + glow))
            buf[o + 2] = int(min(255, b0 + glow * 1.1))
            buf[o + 3] = 255
            o += 4
    return buf


def camera(pos, target, fov_deg, W, H):
    fwd = vnorm(vsub(target, pos))
    right = vnorm(vcross(fwd, (0.0, 1.0, 0.0)))
    up = vcross(right, fwd)
    f = (H * 0.5) / math.tan(math.radians(fov_deg) * 0.5)
    return {"pos": pos, "right": right, "up": up, "fwd": fwd, "f": f, "W": W, "H": H}


def render(mb, atlas, cam, W, H, ss=2, ambient=0.47, flat=False, bg="glow"):
    """Render MeshBuilder `mb` into a packed RGBA bytearray of W x H pixels."""
    w, h = W * ss, H * ss
    img = _background(w, h) if bg == "glow" else bytearray(bytes((23, 27, 33, 255)) * (w * h))
    depth = array("f", [0.0]) * (w * h)
    right, up, fwd, f = cam["right"], cam["up"], cam["fwd"], cam["f"] * ss
    px_, py_, pz_ = cam["pos"]
    hw, hh = w * 0.5, h * 0.5
    L1 = vnorm((-0.46, 0.62, -0.64))
    L2 = vnorm((0.78, 0.16, -0.46))
    RIM = vnorm((0.18, 0.42, 0.88))
    Hh = vnorm((L1[0], L1[1], L1[2] - 1.0))
    verts, normals, uvs, tris = mb.verts, mb.normals, mb.uvs, mb.tris
    # project all vertices once
    pv = []
    for (x, y, z), n in zip(verts, normals):
        dx, dy, dz = x - px_, y - py_, z - pz_
        xc = dx * right[0] + dy * right[1] + dz * right[2]
        yc = dx * up[0] + dy * up[1] + dz * up[2]
        zc = dx * fwd[0] + dy * fwd[1] + dz * fwd[2]
        if zc < 1.0:
            pv.append(None)
            continue
        iw = 1.0 / zc
        nr = n[0] * right[0] + n[1] * right[1] + n[2] * right[2]
        nu = n[0] * up[0] + n[1] * up[1] + n[2] * up[2]
        nf = n[0] * fwd[0] + n[1] * fwd[1] + n[2] * fwd[2]
        pv.append((hw + xc * iw * f, hh - yc * iw * f, iw, nr * iw, nu * iw, nf * iw))
    tex_w = TEX
    for t in range(0, len(tris), 3):
        a, b, c = pv[tris[t]], pv[tris[t + 1]], pv[tris[t + 2]]
        if a is None or b is None or c is None:
            continue
        x0, y0 = a[0], a[1]
        x1, y1 = b[0], b[1]
        x2, y2 = c[0], c[1]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-6:
            continue
        if area < 0:
            a, b, c = a, c, b
            x1, y1, x2, y2 = x2, y2, x1, y1
            area = -area
        minx = int(max(0, math.floor(min(x0, x1, x2))))
        maxx = int(min(w - 1, math.ceil(max(x0, x1, x2))))
        miny = int(max(0, math.floor(min(y0, y1, y2))))
        maxy = int(min(h - 1, math.ceil(max(y0, y1, y2))))
        if minx > maxx or miny > maxy:
            continue
        ia, ib, ic = 1.0 / area, 1.0 / area, 1.0 / area
        inv = 1.0 / area
        ua, va = uvs[tris[t]]
        ub, vb = uvs[tris[t + 1]]
        uc, vc = uvs[tris[t + 2]]
        a0, a1, a2, a3, a4, a5 = a[2], a[3], a[4], a[5], ua * a[2], va * a[2]
        b0, b1, b2, b3, b4, b5 = b[2], b[3], b[4], b[5], ub * b[2], vb * b[2]
        c0, c1, c2, c3, c4, c5 = c[2], c[3], c[4], c[5], uc * c[2], vc * c[2]
        for py in range(miny, maxy + 1):
            fy = py + 0.5
            node = py * w
            for px in range(minx, maxx + 1):
                fx = px + 0.5
                w0 = ((x1 - fx) * (y2 - fy) - (x2 - fx) * (y1 - fy)) * inv
                w1 = ((x2 - fx) * (y0 - fy) - (x0 - fx) * (y2 - fy)) * inv
                w2 = 1.0 - w0 - w1
                if w0 < -1e-4 or w1 < -1e-4 or w2 < -1e-4:
                    continue
                iw = w0 * a0 + w1 * b0 + w2 * c0
                di = node + px
                if iw <= depth[di]:
                    continue
                depth[di] = iw
                u = (w0 * a4 + w1 * b4 + w2 * c4) / iw
                v = (w0 * a5 + w1 * b5 + w2 * c5) / iw
                nx = w0 * a1 + w1 * b1 + w2 * c1
                ny = w0 * a2 + w1 * b2 + w2 * c2
                nz = w0 * a3 + w1 * b3 + w2 * c3
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                nx, ny, nz = nx / nl, ny / nl, nz / nl
                tx = int((u - math.floor(u)) * tex_w) % tex_w
                ty = int((v - math.floor(v)) * tex_w) % tex_w
                to = (ty * tex_w + tx) * 4
                br, bg, bb, ba = atlas[to], atlas[to + 1], atlas[to + 2], atlas[to + 3]
                d1 = nx * L1[0] + ny * L1[1] + nz * L1[2]
                d2 = nx * L2[0] + ny * L2[1] + nz * L2[2]
                rim = nx * RIM[0] + ny * RIM[1] + nz * RIM[2]
                lit = ambient + 0.92 * (d1 if d1 > 0 else 0.0) + 0.28 * (d2 if d2 > 0 else 0.0)
                rimf = (rim * rim * 0.10) if rim > 0 else 0.0
                sp = nx * Hh[0] + ny * Hh[1] + nz * Hh[2]
                spec = 0.0
                if sp > 0.0 and ba > 10:
                    spec = (sp ** 46) * (ba / 255.0) * 150.0
                k = lit + rimf
                o = di * 4
                img[o] = int(min(255, br * k + spec + rimf * 60))
                img[o + 1] = int(min(255, bg * k + spec + rimf * 66))
                img[o + 2] = int(min(255, bb * k + spec + rimf * 74))
    # downsample
    out = bytearray(W * H * 4)
    for y in range(H):
        ro = y * W * 4
        for x in range(W):
            r = g = b = 0
            for sy in range(ss):
                so = ((y * ss + sy) * w + x * ss) * 4
                for sx in range(ss):
                    r += img[so + sx * 4]
                    g += img[so + sx * 4 + 1]
                    b += img[so + sx * 4 + 2]
            n = ss * ss
            o = ro + x * 4
            out[o], out[o + 1], out[o + 2], out[o + 3] = r // n, g // n, b // n, 255
    return out


def label(rgba, W, H, text, sub="", accent=(214, 132, 48)):
    """Draw a left-top caption bar with an accent tick."""
    w = max(len(text) * 12, len(sub) * 6) + 26
    _rect(rgba, W, H, 0, 0, min(W, w), 40 if sub else 26, (12, 14, 17), 200)
    _rect(rgba, W, H, 0, 0, 4, 40 if sub else 26, accent)
    _text(rgba, W, H, 12, 6, text, 2, (236, 238, 240))
    if sub:
        _text(rgba, W, H, 12, 25, sub, 1, (168, 176, 184))


def stack(panels, W, H, gap=6, border=(214, 132, 48)):
    """Stack RGBA panels vertically with a thin gap."""
    Ht = len(panels) * H + (len(panels) - 1) * gap
    out = bytearray(W * Ht * 4)
    for i, p in enumerate(panels):
        y0 = i * (H + gap)
        out[y0 * W * 4:(y0 + H) * W * 4] = p
        if i and gap:
            for y in range(y0 - gap, y0):
                o = y * W * 4
                for x in range(W):
                    out[o] = border[0]
                    out[o + 1] = border[1]
                    out[o + 2] = border[2]
                    out[o + 3] = 255
                    o += 4
    return out, Ht
