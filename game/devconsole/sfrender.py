#!/usr/bin/env python3
"""Tiny pure-Python software renderer for Soldier Front models (LMA/FXA/FXM).

Python 3.12 standard library only (PNG reader/writer included; TGA/BMP/DDS come from
sfcore.py).  It is meant for quick previews of a model or of a model posed by a clip,
not for real-time use.

  * decode_png(data) -> (w, h, rgba bytes)
  * TextureSet         textures by material layer stem (PNG/TGA/BMP/DDS; JPEG only if
                       Pillow happens to be installed)
  * RenderItem         one model ready to draw: posed + skinned vertices, textured submeshes
  * render_scene(items, width, height, eye, target, ...) -> (w, h, rgba bytes)
  * save_png / hstack   write the result, join previews side by side

Model space is the file frame (+Y up, character faces -Z).  Vertices are posed with
sfmodel.sample_pose and deformed with sfmodel.skinning, the same maths Shared/SF/Model.cpp
uses, in the model's own units.
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

from sfcore import decode_bmp, decode_dds, decode_tga, png_encode
import sfmodel as sm

try:  # optional: only for JPEG game textures when Pillow is around (it is not required)
    from PIL import Image as _PILImage  # type: ignore
except Exception:  # pragma: no cover
    _PILImage = None


# ── PNG reader ──────────────────────────────────────────────────────────────────
def decode_png(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    at = 8
    idat = bytearray()
    w = h = depth = ctype = 0
    interlace = 0
    palette = None
    while at + 8 <= len(data):
        ln, tag = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + ln]
        at += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
        elif tag == b"PLTE":
            palette = body
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
    if depth != 8 or interlace != 0:
        raise ValueError(f"PNG: only 8-bit non-interlaced supported (depth {depth}, interlace {interlace})")
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if ch is None:
        raise ValueError(f"PNG: colour type {ctype} not supported")
    raw = zlib.decompress(bytes(idat))
    stride = w * ch
    out = bytearray(h * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        ft = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if ft == 1:
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        elif ft != 0:
            raise ValueError(f"PNG: bad filter {ft}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    if ctype == 6:
        return w, h, bytes(out)
    rgba = bytearray(w * h * 4)
    if ctype == 2:
        o = 0
        for i in range(0, len(out), 3):
            rgba[o:o + 4] = bytes((out[i], out[i + 1], out[i + 2], 255))
            o += 4
    elif ctype == 0:
        o = 0
        for i in range(len(out)):
            v = out[i]
            rgba[o:o + 4] = bytes((v, v, v, 255))
            o += 4
    elif ctype == 4:
        o = 0
        for i in range(0, len(out), 2):
            v = out[i]
            rgba[o:o + 4] = bytes((v, v, v, out[i + 1]))
            o += 4
    elif ctype == 3 and palette:
        o = 0
        for i in range(len(out)):
            k = out[i] * 3
            rgba[o:o + 4] = bytes((palette[k], palette[k + 1], palette[k + 2], 255))
            o += 4
    return w, h, bytes(rgba)


class Texture:
    def __init__(self, w, h, rgba, avg=None):
        self.w, self.h, self.rgba = w, h, rgba
        if avg is None:
            n = w * h or 1
            step = max(1, n // 4096)
            sr = sg = sb = cnt = 0
            for i in range(0, n, step):
                o = i * 4
                sr += rgba[o]
                sg += rgba[o + 1]
                sb += rgba[o + 2]
                cnt += 1
            avg = (sr // cnt, sg // cnt, sb // cnt)
        self.avg = avg

    def sample(self, u, v):
        u = u - math.floor(u)
        v = v - math.floor(v)
        x = int(u * self.w) % self.w
        y = int(v * self.h) % self.h
        if y < 0:
            y += self.h
        o = (y * self.w + x) * 4
        return self.rgba[o], self.rgba[o + 1], self.rgba[o + 2]


def load_texture(path: Path) -> Texture | None:
    """Any game image or PNG -> Texture (JPEG needs Pillow; otherwise None)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            w, h, rgba = decode_png(data)
            return Texture(w, h, rgba)
        if data[:2] == b"BM":
            w, h, rgba = decode_bmp(data)
            return Texture(w, h, rgba)
        if data[:4] == b"DDS ":
            w, h, rgba = decode_dds(data)
            return Texture(w, h, rgba)
        if data[:2] == b"\xff\xd8":
            if _PILImage is None:
                return None
            import io
            im = _PILImage.open(io.BytesIO(data)).convert("RGBA")
            return Texture(im.width, im.height, im.tobytes())
        w, h, rgba = decode_tga(data)
        return Texture(w, h, rgba)
    except Exception:
        return None


class TextureSet:
    """Textures by material layer stem, searched in the given folders."""

    EXTS = (".png", ".tga", ".jpg", ".jpeg", ".dds", ".bmp")

    def __init__(self, folders=None):
        self.folders = [Path(f) for f in (folders or [])]
        self.cache = {}

    def add_folder(self, folder):
        p = Path(folder)
        if p.is_file():
            p = p.parent
        self.folders.append(p)

    def find(self, stem: str) -> Texture | None:
        if not stem:
            return None
        leaf = stem.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if leaf in self.cache:
            return self.cache[leaf]
        tex = None
        for folder in self.folders:
            for ext in self.EXTS:
                cand = folder / (leaf + ext)
                if cand.is_file():
                    tex = load_texture(cand)
                    if tex is not None:
                        break
            if tex is not None:
                break
        self.cache[leaf] = tex
        return tex


# ── Scene items: model + pose + skin, flattened for the rasterizer ──────────────
class RenderItem:
    def __init__(self, model: dict, textures: TextureSet, clip: dict | None = None, t: float = 0.0,
                 palette: dict | None = None, tint: tuple | None = None):
        """Flatten a model's submeshes into triangles with colours and UVs for one pose.

        palette: {material index: (r,g,b)} flat colour when a texture is missing or when
        wanted instead (the old game pieces keep their colour scheme readable this way).
        """
        nodes = model.get("nodes", [])
        bind_world = sm.bone_worlds(nodes)
        posed_world = sm.sample_pose(nodes, clip, t) if clip else bind_world
        palette = palette or {}
        self.tris = []          # (p0, p1, p2, uv0, uv1, uv2, c0, c1, c2, tex)
        self.bounds_lo = [1e9, 1e9, 1e9]
        self.bounds_hi = [-1e9, -1e9, -1e9]
        for mesh in model.get("meshes", []):
            skinned = bool(mesh.get("skin"))
            node_i = mesh.get("node", 0)
            place = sm.m_identity() if skinned else (posed_world[node_i] if node_i < len(posed_world) else sm.m_identity())
            for sub in mesh.get("submeshes", []):
                verts = sub.get("vertices", [])
                idxs = sub.get("indices", [])
                if not verts or not idxs:
                    continue
                mi = sub.get("material", 0)
                mat = model["materials"][mi] if mi < len(model.get("materials", [])) else None
                layer = (mat.get("layers") or [""])[0] if mat else ""
                tex = textures.find(layer) if textures and layer else None
                flat = palette.get(mi)
                if flat is not None:
                    tex = None                     # a flat palette colour replaces the texture
                else:
                    if tex is not None:
                        flat = tex.avg
                    else:
                        h = (mi * 2654435761) & 0xFFFFFF
                        flat = (90 + (h & 63), 90 + ((h >> 8) & 63), 90 + ((h >> 16) & 63))
                if tint is not None:
                    flat = tint
                    tex = None
                if skinned:
                    posed = sm.skin_positions(mesh, verts, bind_world, posed_world)
                else:
                    posed = []
                    for v in verts:
                        p = sm.m_point(place, v["pos"])
                        n = sm.m_vector(place, v["normal"])
                        l = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
                        posed.append((p, (n[0] / l, n[1] / l, n[2] / l)))
                for k in range(0, len(idxs) - 2, 3):
                    a, b, c = idxs[k], idxs[k + 1], idxs[k + 2]
                    pa, na = posed[a]
                    pb, nb = posed[b]
                    pc, nc = posed[c]
                    for p in (pa, pb, pc):
                        for ax in range(3):
                            if p[ax] < self.bounds_lo[ax]:
                                self.bounds_lo[ax] = p[ax]
                            if p[ax] > self.bounds_hi[ax]:
                                self.bounds_hi[ax] = p[ax]
                    # face normal (for flat shading fallback and winding)
                    self.tris.append((pa, pb, pc,
                                      verts[a]["uv"], verts[b]["uv"], verts[c]["uv"],
                                      (na, nb, nc), flat, tex))


def _normalize(v):
    l = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1.0
    return (v[0] / l, v[1] / l, v[2] / l)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def render_scene(items, width=520, height=760, eye=None, target=(0.0, 185.0, -15.0), fov_deg=32.0,
                 bg_top=(30, 34, 40), bg_bottom=(14, 16, 20), light=(-0.35, 0.75, -0.55),
                 ambient=0.40, diffuse=0.60, rim=0.08, supersample=1):
    """Rasterize `items` with a z-buffer.  Returns (width, height, rgba bytes, stats)."""
    if eye is None:
        eye = (target[0], target[1] + 10.0, target[2] - 720.0)
    w, h = width * supersample, height * supersample
    fwd = _normalize((target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]))
    right = _normalize(_cross((0.0, 1.0, 0.0), fwd))
    up = _cross(fwd, right)
    focal = (h * 0.5) / math.tan(math.radians(fov_deg) * 0.5)
    cx, cy = w * 0.5, h * 0.5
    # backdrop
    img = bytearray(w * h * 4)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(bg_top[0] + (bg_bottom[0] - bg_top[0]) * t)
        g = int(bg_top[1] + (bg_bottom[1] - bg_top[1]) * t)
        b = int(bg_top[2] + (bg_bottom[2] - bg_top[2]) * t)
        row = bytes((r, g, b, 255)) * w
        img[y * w * 4:(y + 1) * w * 4] = row
    zbuf = [1e30] * (w * h)
    L = _normalize(light)
    light_cam = (L[0] * right[0] + L[1] * right[1] + L[2] * right[2],
                 L[0] * up[0] + L[1] * up[1] + L[2] * up[2],
                 L[0] * fwd[0] + L[1] * fwd[1] + L[2] * fwd[2])
    # camera-space light for normals transformed to camera space
    def to_cam(p):
        d = (p[0] - eye[0], p[1] - eye[1], p[2] - eye[2])
        return (d[0] * right[0] + d[1] * right[1] + d[2] * right[2],
                d[0] * up[0] + d[1] * up[1] + d[2] * up[2],
                d[0] * fwd[0] + d[1] * fwd[1] + d[2] * fwd[2])
    drawn = 0
    for item in items:
        for (pa, pb, pc, uva, uvb, uvc, normals, flat, tex) in item.tris:
            ca, cb, cc = to_cam(pa), to_cam(pb), to_cam(pc)
            if ca[2] < 40.0 or cb[2] < 40.0 or cc[2] < 40.0:
                continue
            # screen coords
            ax, ay = cx + ca[0] * focal / ca[2], cy - ca[1] * focal / ca[2]
            bx, by = cx + cb[0] * focal / cb[2], cy - cb[1] * focal / cb[2]
            cxs, cys = cx + cc[0] * focal / cc[2], cy - cc[1] * focal / cc[2]
            area = (bx - ax) * (cys - ay) - (by - ay) * (cxs - ax)
            if -1e-9 < area < 1e-9:
                continue
            ax, ay = cx + ca[0] * focal / ca[2], cy - ca[1] * focal / ca[2]
            bx, by = cx + cb[0] * focal / cb[2], cy - cb[1] * focal / cb[2]
            cxs, cys = cx + cc[0] * focal / cc[2], cy - cc[1] * focal / cc[2]
            area = (bx - ax) * (cys - ay) - (by - ay) * (cxs - ax)
            if abs(area) < 1e-9:
                continue
            minx = max(0, int(min(ax, bx, cxs)))
            maxx = min(w - 1, int(max(ax, bx, cxs)) + 1)
            miny = max(0, int(min(ay, by, cys)))
            maxy = min(h - 1, int(max(ay, by, cys)) + 1)
            if minx > maxx or miny > maxy:
                continue
            # camera-space vertex normals + Gouraud intensities
            cols = []
            for nn in normals:
                nc = (nn[0] * right[0] + nn[1] * right[1] + nn[2] * right[2],
                      nn[0] * up[0] + nn[1] * up[1] + nn[2] * up[2],
                      nn[0] * fwd[0] + nn[1] * fwd[1] + nn[2] * fwd[2])
                nd = nc[0] * light_cam[0] + nc[1] * light_cam[1] + nc[2] * light_cam[2]
                # two-sided: a surface lit from behind still gets a weaker fill light
                k = ambient + diffuse * max(0.0, nd) + rim * max(0.0, 1.0 - abs(nc[2]))
                cols.append(k)
            ia, ib, ic = 1.0 / ca[2], 1.0 / cb[2], 1.0 / cc[2]
            ua, va = uva
            ub, vb = uvb
            uc, vc = uvc
            # edge functions (barycentric): E_i = (p - P_i) x edge opposite i
            ex0, ey0 = cxs - bx, cys - by        # edge BC (opposite A)
            ex1, ey1 = ax - cxs, ay - cys        # edge CA (opposite B)
            ex2, ey2 = bx - ax, by - ay          # edge AB (opposite C)
            area = (ax - bx) * ey0 - (ay - by) * ex0
            if abs(area) < 1e-9:
                continue
            inv_area = 1.0 / area
            tr = flat
            tw, th, trgba = (tex.w, tex.h, tex.rgba) if tex else (0, 0, None)
            sample = tex.sample if tex else None
            for py in range(miny, maxy + 1):
                sy = py + 0.5
                px0 = minx
                # barycentric at row start: w_i = (x - P_i) x edge_i
                w0 = (px0 + 0.5 - bx) * ey0 - (sy - by) * ex0
                w1 = (px0 + 0.5 - cxs) * ey1 - (sy - cys) * ex1
                w2 = (px0 + 0.5 - ax) * ey2 - (sy - ay) * ex2
                row = py * w
                for px in range(px0, maxx + 1):
                    if (area > 0 and w0 >= 0 and w1 >= 0 and w2 >= 0) or (area < 0 and w0 <= 0 and w1 <= 0 and w2 <= 0):
                        b0, b1, b2 = w0 * inv_area, w1 * inv_area, w2 * inv_area
                        invz = b0 * ia + b1 * ib + b2 * ic
                        z = 1.0 / invz
                        pi = row + px
                        if z < zbuf[pi]:
                            zbuf[pi] = z
                            if sample is not None:
                                uu = (b0 * ua * ia + b1 * ub * ib + b2 * uc * ic) / invz
                                vv = (b0 * va * ia + b1 * vb * ib + b2 * vc * ic) / invz
                                uu = uu - math.floor(uu)
                                vv = vv - math.floor(vv)
                                tx = int(uu * tw) % tw
                                ty = int(vv * th) % th
                                if ty < 0:
                                    ty += th
                                to = (ty * tw + tx) * 4
                                ln = b0 * cols[0] + b1 * cols[1] + b2 * cols[2]
                                r0 = trgba[to] * ln
                                g0 = trgba[to + 1] * ln
                                b_ = trgba[to + 2] * ln
                            else:
                                ln = b0 * cols[0] + b1 * cols[1] + b2 * cols[2]
                                r0, g0, b_ = tr[0] * ln, tr[1] * ln, tr[2] * ln
                            o = pi * 4
                            img[o] = 255 if r0 > 255 else int(r0)
                            img[o + 1] = 255 if g0 > 255 else int(g0)
                            img[o + 2] = 255 if b_ > 255 else int(b_)
                    w0 += ey0
                    w1 += ey1
                    w2 += ey2
            drawn += 1
    if supersample > 1:
        img, w, h = _downsample(img, w, h, supersample)
    return w, h, bytes(img), {"triangles_drawn": drawn}


def _downsample(img, w, h, s):
    ow, oh = w // s, h // s
    out = bytearray(ow * oh * 4)
    for y in range(oh):
        for x in range(ow):
            r = g = b = 0
            for dy in range(s):
                base = ((y * s + dy) * w + x * s) * 4
                for dx in range(s):
                    o = base + dx * 4
                    r += img[o]
                    g += img[o + 1]
                    b += img[o + 2]
            n = s * s
            o = (y * ow + x) * 4
            out[o:o + 4] = bytes((r // n, g // n, b // n, 255))
    return bytes(out), ow, oh


def save_png(path, w, h, rgba):
    Path(path).write_bytes(png_encode(w, h, rgba))


def hstack(images, gap=8, bg=(18, 20, 24)):
    """Join (w, h, rgba) images left to right with a small gap."""
    hs = max(im[1] for im in images)
    ws = sum(im[0] for im in images) + gap * (len(images) - 1)
    out = bytearray(bytes((bg[0], bg[1], bg[2], 255)) * (ws * hs))
    x0 = 0
    for (w, h, rgba) in images:
        for y in range(h):
            src = rgba[y * w * 4:(y + 1) * w * 4]
            dst = (y * ws + x0) * 4
            out[dst:dst + w * 4] = src
        x0 += w + gap
    return ws, hs, bytes(out)
