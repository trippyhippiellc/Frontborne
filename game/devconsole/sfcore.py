#!/usr/bin/env python3
"""Frontborne Dev Console asset engine: Soldier Front data <-> editable mesh files.

One codebase for the console (app.py) and the Blender scripts (blender/).

  * .sff / .mrg archives (SFSDK data/sff.hpp, data/mrg.hpp)
  * .lma / .fxa / .fxm models (Shared/SF/Lma.hpp, Lma.cpp) -- read and write
  * OBJ + MTL + PNG export and import, glTF 2.0 (.gltf / .glb) export and import
  * sidecar JSON per exported asset (source, scale, bones, textures)
  * the dev registry (game/bin/dev_registry.json) and the dev data layer
    (game/bin/devdata/<pack>/x001.sff, mounted by the game with --dev)

The engine is split into small modules beside this file and re-exported by sfexport.py:
  sfcore.py     archives, images, LMA/FXA/FXM read/write, stats (this file)
  sfgeo.py      OBJ/MTL/glTF export and OBJ/glTF import (raw -> LMA)
  sfdata.py     data folder index and texture lookup
  sfregistry.py dev registry, dev data layer, templates, weapon/character/prop import

Python 3.12 standard library only. No internet, no third-party modules.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import struct
import sys
import time
import zlib
from pathlib import Path

VERSION = "10.1"

# ── The game's numbers ──────────────────────────────────────────────────────────
WEAPON_CM_PER_UNIT = 0.233      # sf::derive_view_scale's reference for guns (Shared/SF/Model.cpp)
FORCE_CM_PER_UNIT = 0.5         # kSfToCm for characters, props and the world
PACK_FOLDERS = ("area", "weapon", "force", "lobby", "menu", "effect", "sound", "clan", "scr")
MODEL_EXTS = (".lma", ".fxa", ".fxm")
IMAGE_EXTS = (".dds", ".tga", ".jpg", ".jpeg", ".png", ".bmp")
SOUND_EXTS = (".wav", ".ogg", ".mp3", ".xa")
ARCHIVE_EXTS = (".sff", ".mrg")
MRG_XOR = 0x94

DEV_WEAPON_ID_BASE = 0xD000    # dev-added weapons (base: < 0x8000, server packs: 0x8000..)
DEV_FORCE_ID_BASE = 200        # dev-added characters (base: 0..127, server packs: 128..)
ALLOWED_IMAGE_EXT = (".dds", ".tga", ".jpg", ".png", ".bmp")


# ── Small helpers ───────────────────────────────────────────────────────────────
def sanitise(s: str) -> str:
    out = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in str(s))
    return out or "x"


def sanitise_path(name: str) -> str:  # noqa: D401
    """A safe relative path from an uploaded or zipped file name (no drive, no .., no leading slash)."""
    raw = str(name or "").replace("\\", "/")
    parts = []
    for bit in raw.split("/"):
        bit = bit.strip()
        if not bit or bit in (".", ".."):
            continue
        if ":" in bit:
            bit = bit.split(":", 1)[-1]
        if not bit or bit in (".", ".."):
            continue
        # Keep the extension on files; replace anything else that is not safe.
        head, dot, ext = bit.rpartition(".")
        if dot and head and len(ext) <= 8:
            bit = sanitise(head) + "." + sanitise(ext).lower()
        else:
            bit = sanitise(bit)
        parts.append(bit)
    return "/".join(parts)


# Prop behaviours the game knows (DevContent + the in-game placement key B cycles these).
PROP_BEHAVIOURS = ("static", "pickup", "weapon_spawn", "loot_spawn", "door", "cover")


def norm_key(name: str) -> str:
    """Archive entry name to the game's lookup key: forward slashes, lower case, no leading slash."""
    return name.replace("\\", "/").strip("/").lower()


def leaf_of(key: str) -> str:
    return key.rsplit("/", 1)[-1]


def folder_of(key: str) -> str:
    return key.rsplit("/", 1)[0] if "/" in key else ""


def stem_of(key: str) -> str:
    leaf = leaf_of(key)
    dot = leaf.rfind(".")
    return leaf[:dot] if dot != -1 else leaf


def ext_of(key: str) -> str:
    leaf = leaf_of(key)
    dot = leaf.rfind(".")
    return leaf[dot:].lower() if dot != -1 else ""


def decode_name(raw: bytes) -> str:
    raw = raw.split(b"\0", 1)[0]
    had_nul = len(raw) < len(raw)  # noqa: F841 (kept for clarity)
    try:
        return raw.decode("cp949")
    except UnicodeDecodeError:
        return raw.decode("latin1", "replace")


def encode_name(name: str) -> bytes:
    try:
        return name.encode("cp949")
    except UnicodeEncodeError:
        return name.encode("ascii", "replace")


def default_export_scale(key_or_pack: str) -> float:
    """Export factor from native LMA units to Blender metres (the game's cm per unit / 100)."""
    k = key_or_pack.lower()
    if "/weapon/" in ("/" + k) or k.startswith("weapon/") or "bhw/" in k or "/bhw/" in k:
        return WEAPON_CM_PER_UNIT / 100.0
    return FORCE_CM_PER_UNIT / 100.0


class FormatError(ValueError):
    pass


# ── .sff / .mrg archives ────────────────────────────────────────────────────────
class ArchiveEntry:
    __slots__ = ("name", "key", "offset", "size")

    def __init__(self, name: str, offset: int, size: int):
        self.name = name
        self.key = norm_key(name)
        self.offset = offset
        self.size = size


def read_archive_index(path, payload_xor: bool | None = None):
    """Return (entries, data_base, xor_key). Reads only the table."""
    p = Path(path)
    data = p.read_bytes()
    if len(data) < 4:
        raise FormatError(f"{p.name}: too short for an archive table")
    count = struct.unpack_from("<I", data, 0)[0]
    if count > 100000:
        raise FormatError(f"{p.name}: {count} entries is not a plausible table")
    base = 4 + 136 * count
    if base > len(data):
        raise FormatError(f"{p.name}: table runs past the end ({count} entries)")
    entries = []
    for i in range(count):
        at = 4 + i * 136
        name = decode_name(data[at:at + 128])
        off, size = struct.unpack_from("<II", data, at + 128)
        abs_off = base + off
        if abs_off + size > len(data):
            raise FormatError(f"{p.name}: entry {name!r} runs past the end")
        entries.append(ArchiveEntry(name, abs_off, size))
    if payload_xor is None:
        payload_xor = p.suffix.lower() == ".mrg"
    return entries, base, (MRG_XOR if payload_xor else 0), data


def read_archive_all(path) -> list[tuple[str, bytes]]:
    entries, _base, xor_key, data = read_archive_index(path)
    out = []
    for e in entries:
        chunk = data[e.offset:e.offset + e.size]
        if xor_key:
            chunk = bytes(b ^ xor_key for b in chunk)
        out.append((e.name, chunk))
    return out


def read_archive_entry(path, entry: ArchiveEntry) -> bytes:
    p = Path(path)
    xor_key = MRG_XOR if p.suffix.lower() == ".mrg" else 0
    with open(p, "rb") as f:
        f.seek(entry.offset)
        chunk = f.read(entry.size)
    if xor_key:
        chunk = bytes(b ^ xor_key for b in chunk)
    return chunk


def build_archive(entries: list[tuple[str, bytes]], xor_payload: bool = False) -> bytes:
    """entries: [(name, payload)] -> complete .sff/.mrg bytes."""
    count = len(entries)
    table = bytearray()
    payload = bytearray()
    base = 4 + 136 * count
    for name, blob in entries:
        raw = encode_name(name.replace("/", "\\"))
        if len(raw) > 127:
            raise FormatError(f"archive entry name too long: {name}")
        slot = raw + b"\0"
        slot = slot + b"\xCC" * (128 - len(slot))
        table += slot
        table += struct.pack("<II", len(payload), len(blob))
        chunk = bytes(b ^ MRG_XOR for b in blob) if xor_payload else blob
        payload += chunk
    out = bytearray(struct.pack("<I", count))
    out += table
    out += payload
    assert len(out) == base + len(payload)
    return bytes(out)


def write_archive(path, entries: list[tuple[str, bytes]]):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    xor = p.suffix.lower() == ".mrg"
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_bytes(build_archive(entries, xor))
    os.replace(tmp, p)


# ── Images: PNG writer, TGA/BMP/DDS readers ─────────────────────────────────────
def png_encode(width: int, height: int, rgba: bytes) -> bytes:
    """RGBA8 -> PNG bytes (zlib deflate, stdlib only)."""
    if len(rgba) != width * height * 4:
        raise FormatError("png: pixel buffer size mismatch")

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw += rgba[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _rgba_from_bgr(rows: list[bytes], width: int, height: int) -> bytes:
    out = bytearray(width * height * 4)
    i = 0
    for row in rows:
        for x in range(width):
            b, g, r = row[x * 3], row[x * 3 + 1], row[x * 3 + 2]
            out[i:i + 4] = bytes((r, g, b, 255))
            i += 4
    return bytes(out)


def decode_bmp(data: bytes):
    if data[:2] != b"BM":
        raise FormatError("not a BMP")
    pixel_at, _dib, width, height, planes, bpp, comp = struct.unpack_from("<IiiHHI", data, 10)[0], 0, 0, 0, 0, 0, 0
    pixel_at = struct.unpack_from("<I", data, 10)[0]
    dib = struct.unpack_from("<I", data, 14)[0]
    if dib < 40:
        raise FormatError("BMP: OS/2 header not supported")
    width, height_s, planes, bpp, comp = struct.unpack_from("<iiHHI", data, 18)
    height = abs(height_s)
    top_down = height_s < 0
    if comp not in (0, 3) or bpp not in (24, 32):
        raise FormatError(f"BMP: unsupported compression {comp} / {bpp} bpp")
    stride = ((width * bpp + 31) // 32) * 4
    out = bytearray(width * height * 4)
    for y in range(height):
        src_y = y if top_down else height - 1 - y
        row = data[pixel_at + src_y * stride:pixel_at + src_y * stride + width * (bpp // 8)]
        for x in range(width):
            if bpp == 24:
                b, g, r = row[x * 3], row[x * 3 + 1], row[x * 3 + 2]
                a = 255
            else:
                b, g, r, a = row[x * 4], row[x * 4 + 1], row[x * 4 + 2], row[x * 4 + 3]
            o = (y * width + x) * 4
            out[o:o + 4] = bytes((r, g, b, a))
    return width, height, bytes(out)


def decode_tga(data: bytes):
    if len(data) < 18:
        raise FormatError("TGA too short")
    id_len, cmap, img_type = data[0], data[1], data[2]
    cmap_len, _cmap_first, cmap_depth = struct.unpack_from("<HHB", data, 5)
    _x, _y, width, height, bpp, desc = struct.unpack_from("<hhHHBB", data, 8)
    if cmap != 0 or img_type not in (2, 10) or bpp not in (24, 32):
        raise FormatError(f"TGA: only uncompressed/RLE true-colour supported (type {img_type}, {bpp} bpp)")
    at = 18 + id_len + cmap_len * ((cmap_depth + 7) // 8)
    bytes_pp = bpp // 8
    top_down = bool(desc & 0x20)
    total = width * height
    pixels = bytearray(total * bytes_pp)
    if img_type == 2:
        pixels[:] = data[at:at + total * bytes_pp]
    else:
        i = 0
        while i < total:
            if at >= len(data):
                raise FormatError("TGA: RLE data truncated")
            head = data[at]
            at += 1
            n = (head & 0x7F) + 1
            if head & 0x80:
                px = data[at:at + bytes_pp]
                at += bytes_pp
                for _ in range(min(n, total - i)):
                    pixels[i * bytes_pp:(i + 1) * bytes_pp] = px
                    i += 1
            else:
                take = min(n, total - i)
                pixels[i * bytes_pp:(i + take) * bytes_pp] = data[at:at + take * bytes_pp]
                at += take * bytes_pp
                i += take
    out = bytearray(width * height * 4)
    for y in range(height):
        sy = y if top_down else height - 1 - y
        for x in range(width):
            s = (sy * width + x) * bytes_pp
            o = (y * width + x) * 4
            if bytes_pp == 3:
                out[o:o + 4] = bytes((pixels[s + 2], pixels[s + 1], pixels[s], 255))
            else:
                out[o:o + 4] = bytes((pixels[s + 2], pixels[s + 1], pixels[s], pixels[s + 3]))
    return width, height, bytes(out)


def _dxt_color(c0: int, c1: int, dxt1: bool):
    def unpack(c):
        r = (c >> 11) & 31
        g = (c >> 5) & 63
        b = c & 31
        return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2), 255)

    a = unpack(c0)
    b = unpack(c1)
    if c0 > c1 or not dxt1:
        c2 = tuple((2 * a[i] + b[i]) // 3 for i in range(3)) + (255,)
        c3 = tuple((a[i] + 2 * b[i]) // 3 for i in range(3)) + (255,)
    else:
        c2 = tuple((a[i] + b[i]) // 2 for i in range(3)) + (255,)
        c3 = (0, 0, 0, 0)
    return a, b, c2, c3


def _decode_dxt_block(block: bytes, dxt1: bool, alpha_block: bytes | None, out: bytearray, w: int, h: int, bx: int, by: int):
    c0, c1, bits = struct.unpack_from("<HHI", block, 0)
    colors = _dxt_color(c0, c1, dxt1)
    alphas = [255, 255, 255, 255]
    if alpha_block is not None:
        a0, a1 = alpha_block[0], alpha_block[1]
        abits = int.from_bytes(alpha_block[2:8], "little")
        table = [a0, a1]
        if a0 > a1:
            table += [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
        else:
            table += [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
        alphas = [table[(abits >> (3 * k)) & 7] for k in range(16)]
    for py in range(4):
        for px in range(4):
            x, y = bx + px, by + py
            if x >= w or y >= h:
                continue
            idx = (bits >> (2 * (py * 4 + px))) & 3
            r, g, b, a = colors[idx]
            if alpha_block is not None:
                a = alphas[py * 4 + px]
            o = (y * w + x) * 4
            out[o:o + 4] = bytes((r, g, b, a))


def decode_dds(data: bytes):
    if data[:4] != b"DDS " or len(data) < 128:
        raise FormatError("not a DDS")
    height, width = struct.unpack_from("<II", data, 12)
    pf_size, pf_flags, fourcc, rgb_bits, rmask, gmask, bmask, amask = struct.unpack_from("<II4sIIIII", data, 76)
    fourcc = fourcc.decode("latin1")
    if fourcc in ("DXT1", "DXT2", "DXT3", "DXT4", "DXT5"):
        block_bytes = 8 if fourcc in ("DXT1", "DXT2") else 16
        at = 128
        out = bytearray(width * height * 4)
        bw = max(1, (width + 3) // 4)
        bh = max(1, (height + 3) // 4)
        for by in range(bh):
            for bx in range(bw):
                block = data[at:at + block_bytes]
                if len(block) < block_bytes:
                    raise FormatError("DDS: block data truncated")
                at += block_bytes
                if block_bytes == 8:
                    _decode_dxt_block(block, True, None, out, width, height, bx * 4, by * 4)
                elif fourcc in ("DXT3", "DXT4"):
                    alpha = block[:8]
                    abits = int.from_bytes(alpha, "little")
                    alphas = [((abits >> (4 * k)) & 15) * 17 for k in range(16)]
                    _decode_dxt_block(block[8:16], False, None, out, width, height, bx * 4, by * 4)
                    for py in range(4):
                        for px in range(4):
                            x, y = bx * 4 + px, by * 4 + py
                            if x < width and y < height:
                                out[(y * width + x) * 4 + 3] = alphas[py * 4 + px]
                else:
                    _decode_dxt_block(block[8:16], False, block[:8], out, width, height, bx * 4, by * 4)
        return width, height, bytes(out)
    if rgb_bits in (24, 32) and fourcc in ("", "\0\0\0\0"):
        bytes_pp = rgb_bits // 8
        at = 128
        out = bytearray(width * height * 4)
        for y in range(height):
            for x in range(width):
                o = at + (y * width + x) * bytes_pp
                b, g, r = data[o], data[o + 1], data[o + 2]
                a = data[o + 3] if bytes_pp == 4 else 255
                q = (y * width + x) * 4
                out[q:q + 4] = bytes((r, g, b, a))
        return width, height, bytes(out)
    raise FormatError(f"DDS: unsupported format fourcc={fourcc!r} bits={rgb_bits}")


def image_to_png(data: bytes):
    """Any game image the stdlib decodes -> ('png', png_bytes), or ('copy', original, ext) for JPEG."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "copy", data, ".png"
    if data[:2] == b"\xff\xd8":
        return "copy", data, ".jpg"
    if data[:2] == b"BM":
        w, h, rgba = decode_bmp(data)
        return "png", png_encode(w, h, rgba), ".png"
    if data[:4] == b"DDS ":
        w, h, rgba = decode_dds(data)
        return "png", png_encode(w, h, rgba), ".png"
    # TGA has no magic; try it last.
    w, h, rgba = decode_tga(data)
    return "png", png_encode(w, h, rgba), ".png"


# ── LMA / FXA / FXM ─────────────────────────────────────────────────────────────
class _Reader:
    def __init__(self, data: bytes, base: int = 0):
        self.data = data
        self.at = base

    def take(self, fmt: str):
        size = struct.calcsize(fmt)
        if self.at + size > len(self.data):
            raise FormatError("read past end of chunk")
        values = struct.unpack_from(fmt, self.data, self.at)
        self.at += size
        return values if len(values) > 1 else values[0]

    def fixed(self, size: int) -> str:
        if self.at + size > len(self.data):
            raise FormatError("read past end of chunk")
        raw = self.data[self.at:self.at + size]
        self.at += size
        return raw.split(b"\0", 1)[0].decode("latin1", "replace")

    def skip(self, size: int):
        if self.at + size > len(self.data):
            raise FormatError("read past end of chunk")
        self.at += size

    def left(self) -> int:
        return len(self.data) - self.at


def new_model(kind: str = "LMA") -> dict:
    return {"kind": kind, "nodes": [], "meshes": [], "materials": [], "motion": []}


def read_model_bytes(data: bytes) -> dict:
    """Parse an LMA, FXA or FXM file exactly as Shared/SF/Lma.cpp does."""
    fxa = len(data) >= 6 and data[:4] in (b"FXA ", b"FXM ")
    if not fxa and (len(data) < 7 or data[:4] != b"LMA "):
        raise FormatError("not an LMA, FXA or FXM file")
    m = new_model(data[:4].decode("latin1").strip())
    at = 6 if fxa else 7
    n = len(data)
    while at + 12 <= n:
        cid, csize, version = struct.unpack_from("<III", data, at)
        payload = at + 12
        if payload + csize > n:
            raise FormatError(f"chunk {cid} at {at} runs past the end")
        r = _Reader(data, payload)
        end = payload + csize
        if cid == 0:  # NODE
            if fxa or version >= 3:
                pos = r.take("<3f")
                rot = r.take("<4f")
                r.skip(16)
                scale = r.take("<3f")
                r.skip(12)
                ln = r.take("<I")
                name = r.fixed(min(ln, r.left()))
                ln = r.take("<I")
                parent = r.fixed(min(ln, r.left()))
                m["nodes"].append({"name": name, "parent": parent, "pos": tuple(pos), "rot": tuple(rot), "scale": tuple(scale)})
            elif csize >= 184:
                name = r.fixed(40)
                parent = r.fixed(40)
                pos = r.take("<3f")
                rot = r.take("<4f")
                scale = r.take("<3f")
                m["nodes"].append({"name": name, "parent": parent, "pos": tuple(pos), "rot": tuple(rot), "scale": tuple(scale)})
        elif cid == 3:  # MESH
            node, org_vertices, total_vertices, total_indices, submeshes, uv_sets, _unknown = struct.unpack_from("<7I", data, payload)
            if submeshes > 4096 or uv_sets > 8:
                raise FormatError("bad mesh header")
            r.skip(28)
            mesh = {"node": node, "original_vertices": org_vertices, "submeshes": []}
            seen_v = seen_i = 0
            for _ in range(submeshes):
                tag, index_count, vertex_count = r.take("<3I")
                if index_count % 3 != 0:
                    raise FormatError("bad submesh header")
                stride = 28 + 8 * uv_sets
                if vertex_count * stride + index_count * 4 > r.left():
                    raise FormatError("submesh is bigger than the chunk")
                sub = {"material": tag & 0xFF, "vertices": [], "indices": []}
                for _v in range(vertex_count):
                    orig = r.take("<I")
                    pos = r.take("<3f")
                    normal = r.take("<3f")
                    if uv_sets > 0:
                        uv = r.take("<2f")
                        r.skip(8 * (uv_sets - 1))
                    else:
                        uv = (0.0, 0.0)
                    sub["vertices"].append({"original": orig, "pos": pos, "normal": normal, "uv": uv})
                sub["indices"] = list(r.take("<%dI" % index_count)) if index_count else []
                for idx in sub["indices"]:
                    if idx >= vertex_count:
                        raise FormatError("submesh index out of range")
                seen_v += vertex_count
                seen_i += index_count
                mesh["submeshes"].append(sub)
            if seen_v != total_vertices or seen_i != total_indices:
                raise FormatError("submesh totals do not match the mesh header")
            m["meshes"].append(mesh)
        elif cid == 4:  # SKIN
            node = r.take("<I")
            mesh = None
            for cand in reversed(m["meshes"]):
                if cand["node"] == node:
                    mesh = cand
                    break
            if mesh is None:
                raise FormatError("skin for a mesh that is not there")
            skin = []
            for _ in range(mesh["original_vertices"]):
                count = r.take("<B")
                if count == 0 or count > 8:
                    raise FormatError("bad influence count")
                infl = []
                for _i in range(count):
                    bone = r.take("<H")
                    r.skip(2)
                    weight = r.take("<f")
                    if bone >= len(m["nodes"]):
                        raise FormatError("influence on a node that is not there")
                    infl.append([bone, weight])
                skin.append(infl)
            mesh["skin"] = skin
        elif cid == 1:  # MOTION PART
            if fxa and version >= 3:
                pos = r.take("<3f")
                rot = r.take("<4f")
                scale = r.take("<3f")
                r.skip(40)
                ln = r.take("<I")
                name = r.fixed(min(ln, r.left()))
            elif csize >= 80:
                name = r.fixed(40)
                pos = r.take("<3f")
                rot = r.take("<4f")
                scale = r.take("<3f")
            else:
                name = None
            if name is not None:
                m["motion"].append({"name": name, "pos": tuple(pos), "rot": tuple(rot), "scale": tuple(scale),
                                    "pos_times": [], "positions": [], "rot_times": [], "rotations": []})
        elif cid == 2:  # TRACK
            if not m["motion"]:
                raise FormatError("track before any motion part")
            keys, _unused = r.take("<2I")
            if keys == 0:
                raise FormatError("empty track")
            body = csize - 8
            if body % keys != 0:
                raise FormatError("track does not divide into its keys")
            part = m["motion"][-1]
            key_size = body // keys
            if key_size == 20:
                for _k in range(keys):
                    t = r.take("<f")
                    q = r.take("<4f")
                    part["rot_times"].append(t)
                    part["rotations"].append(tuple(q))
            elif key_size == 16:
                havent = bool(part["positions"])
                times, vals = [], []
                for _k in range(keys):
                    times.append(r.take("<f"))
                    vals.append(r.take("<3f"))
                if not havent:
                    part["pos_times"] = times
                    part["positions"] = vals
            else:
                raise FormatError(f"track key is {key_size} bytes")
        elif cid == 6:  # MATERIAL
            if fxa or version >= 5:
                r.skip(68)
                ln = r.take("<I")
                name = r.fixed(min(ln, r.left()))
            else:
                name = r.fixed(csize)
            m["materials"].append({"name": name, "layers": []})
        elif cid == 7:  # MATERIAL LAYER
            if fxa or version >= 4:
                r.skip(2)
                owner = r.take("<H")
                r.skip(24)
                ln = r.take("<I")
                name = r.fixed(min(ln, r.left()))
                if owner < len(m["materials"]):
                    m["materials"][owner]["layers"].append(name)
                elif m["materials"]:
                    m["materials"][-1]["layers"].append(name)
            elif m["materials"]:
                m["materials"][-1]["layers"].append(r.fixed(csize))
        at = end
    return m


def read_model(path_or_bytes) -> dict:
    if isinstance(path_or_bytes, (bytes, bytearray)):
        return read_model_bytes(bytes(path_or_bytes))
    return read_model_bytes(Path(path_or_bytes).read_bytes())


def _fixed40(s: str) -> bytes:
    raw = encode_name(s or "")[:39]
    return raw + b"\0" * (40 - len(raw))


def _chunk(cid: int, version: int, payload: bytes) -> bytes:
    return struct.pack("<III", cid, len(payload), version) + payload


def write_lma(m: dict) -> bytes:
    """Write a model as an LMA file (v1 nodes, v3 meshes/materials, v2 layers, v1 skins/clips)."""
    out = bytearray(b"LMA " + bytes((1, 0, 0)))
    nodes = m.get("nodes", [])
    # NODE v1, 184 bytes payload
    for n in nodes:
        payload = bytearray(184)
        payload[0:40] = _fixed40(n.get("name", ""))
        payload[40:80] = _fixed40(n.get("parent", ""))
        struct.pack_into("<3f", payload, 80, *[float(x) for x in n.get("pos", (0, 0, 0))])
        rot = list(n.get("rot", (0, 0, 0, 1)))
        struct.pack_into("<4f", payload, 92, *[float(x) for x in rot[:4]])
        struct.pack_into("<3f", payload, 108, *[float(x) for x in n.get("scale", (1, 1, 1))])
        out += _chunk(0, 1, bytes(payload))
    # MATERIALS first, each followed by its own layers: the game's loader gives a layer to the
    # material chunk just before it (Shared/SF/Lma.cpp).
    materials = m.get("materials", [])
    for mat in materials:
        name = encode_name(mat.get("name", "material"))
        out += _chunk(6, 3, name + b"\0")
        for layer in mat.get("layers", []):
            if not str(layer or ""):
                continue
            lname = encode_name(str(layer))
            out += _chunk(7, 2, lname + b"\0")
    # MESH + SKIN
    for mesh in m.get("meshes", []):
        subs = mesh.get("submeshes", [])
        has_subs = any(s.get("vertices") for s in subs)
        uv_sets = 1 if has_subs else 0
        total_v = sum(len(s.get("vertices", [])) for s in subs)
        total_i = sum(len(s.get("indices", [])) for s in subs)
        orig_count = mesh.get("original_vertices") or total_v or 1
        head = struct.pack("<7I", int(mesh.get("node", 0)), int(orig_count), total_v, total_i, len(subs), uv_sets, 0)
        body = bytearray(head)
        auto_orig = 0
        for sub in subs:
            verts = sub.get("vertices", [])
            idxs = sub.get("indices", [])
            if len(idxs) % 3 != 0:
                raise FormatError("submesh indices are not triangles")
            mat_i = int(sub.get("material", 0))
            tag = ((uv_sets & 0xFF) << 8) | (mat_i & 0xFF)
            body += struct.pack("<3I", tag, len(idxs), len(verts))
            for v in verts:
                orig = int(v.get("original", auto_orig))
                auto_orig += 1
                pos = v.get("pos", (0, 0, 0))
                nrm = v.get("normal", (0, 1, 0))
                uv = v.get("uv", (0.0, 0.0))
                body += struct.pack("<I", orig)
                body += struct.pack("<3f", *[float(x) for x in pos])
                body += struct.pack("<3f", *[float(x) for x in nrm])
                if uv_sets:
                    body += struct.pack("<2f", float(uv[0]), float(uv[1]))
                if orig >= orig_count:
                    raise FormatError("vertex original index past original_vertices")
            for i in idxs:
                if i < 0 or i >= len(verts):
                    raise FormatError(f"submesh index {i} out of range")
                body += struct.pack("<I", int(i))
        out += _chunk(3, 3, bytes(body))
        skin = mesh.get("skin")
        if skin:
            sp = bytearray(struct.pack("<I", int(mesh.get("node", 0))))
            if len(skin) != orig_count:
                raise FormatError("skin does not cover its mesh exactly")
            for infl in skin:
                if not infl or len(infl) > 8:
                    raise FormatError("bad influence count")
                sp += struct.pack("<B", len(infl))
                for bone, weight in infl:
                    if bone < 0 or bone >= len(nodes):
                        raise FormatError("influence on a node that is not there")
                    sp += struct.pack("<HHf", int(bone), 0, float(weight))
            out += _chunk(4, 1, bytes(sp))
    # MOTION (clip files)
    for part in m.get("motion", []):
        payload = bytearray(80)
        payload[0:40] = _fixed40(part.get("name", ""))
        struct.pack_into("<3f", payload, 40, *[float(x) for x in part.get("pos", (0, 0, 0))])
        struct.pack_into("<4f", payload, 52, *[float(x) for x in list(part.get("rot", (0, 0, 0, 1)))[:4]])
        struct.pack_into("<3f", payload, 68, *[float(x) for x in part.get("scale", (1, 1, 1))])
        out += _chunk(1, 1, bytes(payload))
        pos_t, positions = part.get("pos_times", []), part.get("positions", [])
        if positions:
            tr = bytearray(struct.pack("<2I", len(positions), 0))
            for k, val in enumerate(positions):
                t = pos_t[k] if k < len(pos_t) else k / 30.0
                tr += struct.pack("<f3f", float(t), *[float(x) for x in val])
            out += _chunk(2, 1, bytes(tr))
        rot_t, rotations = part.get("rot_times", []), part.get("rotations", [])
        if rotations:
            tr = bytearray(struct.pack("<2I", len(rotations), 0))
            for k, val in enumerate(rotations):
                t = rot_t[k] if k < len(rot_t) else k / 30.0
                tr += struct.pack("<f4f", float(t), *[float(x) for x in list(val)[:4]])
            out += _chunk(2, 1, bytes(tr))
    return bytes(out)


def model_stats(m: dict) -> dict:
    tris = sum(len(s["indices"]) // 3 for mesh in m["meshes"] for s in mesh["submeshes"])
    verts = sum(len(s["vertices"]) for mesh in m["meshes"] for s in mesh["submeshes"])
    return {
        "kind": m.get("kind", "LMA"), "nodes": len(m["nodes"]), "meshes": len(m["meshes"]),
        "materials": len(m["materials"]),
        "submeshes": sum(len(mesh["submeshes"]) for mesh in m["meshes"]),
        "vertices": verts, "triangles": tris,
        "skinned": any(mesh.get("skin") for mesh in m["meshes"]),
        "animations": len(m["motion"]),
    }


def model_textures(m: dict) -> list[str]:
    out = []
    for mat in m.get("materials", []):
        if mat.get("layers") and mat["layers"][0] and mat["layers"][0] not in out:
            out.append(mat["layers"][0])
    return out


def model_bones(m: dict) -> list[dict]:
    return [{"name": n.get("name", ""), "parent": n.get("parent", "")} for n in m.get("nodes", [])]
