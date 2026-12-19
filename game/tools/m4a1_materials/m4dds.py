#!/usr/bin/env python3
"""Opaque BC1 (DXT1) block encoder and DDS writer with a full mip chain.

Layout matches `Shared/SF/Image.cpp` / D3D11: a 128-byte DDS header, then 8-byte
BC1 blocks for every mip level down to 1x1. No alpha/cutout flags are set, so the
engine's loader passes the bytes straight through to the GPU (see m4lib.py).
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np


# ── BC1 (DXT1) encoder and DDS writer with full mip chain ───────────────────────
_R5 = np.array([((v << 3) | (v >> 2)) for v in range(32)], dtype=np.float32)
_G6 = np.array([((v << 2) | (v >> 4)) for v in range(64)], dtype=np.float32)


def _rgb565_pack(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def _unpack565(c):
    r = _R5[(c >> 11) & 31]
    g = _G6[(c >> 5) & 63]
    b = _R5[c & 31]
    return r, g, b


def _encode_bc1_blocks(rgb):
    """rgb: uint8 (H, W, 3), H/W multiples of 4. Returns bytes (H/4*W/4*8)."""
    h, w, _ = rgb.shape
    bh, bw = h // 4, w // 4
    blocks = rgb.reshape(bh, 4, bw, 4, 3).transpose(0, 2, 1, 3, 4).reshape(bh * bw, 16, 3).astype(np.float32)
    out = bytearray(bh * bw * 8)
    n = blocks.shape[0]
    step = 32768
    for s in range(0, n, step):
        b = blocks[s:s + step]
        rmin = b[..., 0].min(axis=1); rmax = b[..., 0].max(axis=1)
        gmin = b[..., 1].min(axis=1); gmax = b[..., 1].max(axis=1)
        bmin = b[..., 2].min(axis=1); bmax = b[..., 2].max(axis=1)
        # inset endpoints by 1/16 of the range so the 4-colour fit lands closer
        ri = (rmax - rmin) / 16.0
        gi = (gmax - gmin) / 16.0
        bi = (bmax - bmin) / 16.0
        r0 = np.clip(rmax - ri, 0, 255).astype(np.uint16)
        g0 = np.clip(gmax - gi, 0, 255).astype(np.uint16)
        b0 = np.clip(bmax - bi, 0, 255).astype(np.uint16)
        r1 = np.clip(rmin + ri, 0, 255).astype(np.uint16)
        g1 = np.clip(gmin + gi, 0, 255).astype(np.uint16)
        b1 = np.clip(bmin + bi, 0, 255).astype(np.uint16)
        c0 = ((r0 >> 3) << 11) | ((g0 >> 2) << 5) | (b0 >> 3)
        c1 = ((r1 >> 3) << 11) | ((g1 >> 2) << 5) | (b1 >> 3)
        swap = c0 < c1
        c0s = np.where(swap, c1, c0).astype(np.int32)
        c1s = np.where(swap, c0, c1).astype(np.int32)
        # expand endpoints the way the game's decoder does
        p0r = _R5[(c0s >> 11) & 31]; p0g = _G6[(c0s >> 5) & 63]; p0b = _R5[c0s & 31]
        p1r = _R5[(c1s >> 11) & 31]; p1g = _G6[(c1s >> 5) & 63]; p1b = _R5[c1s & 31]
        p2r = (2 * p0r + p1r) / 3.0; p2g = (2 * p0g + p1g) / 3.0; p2b = (2 * p0b + p1b) / 3.0
        p3r = (p0r + 2 * p1r) / 3.0; p3g = (p0g + 2 * p1g) / 3.0; p3b = (p0b + 2 * p1b) / 3.0
        pal = np.stack([np.stack([p0r, p0g, p0b], axis=-1),
                        np.stack([p1r, p1g, p1b], axis=-1),
                        np.stack([p2r, p2g, p2b], axis=-1),
                        np.stack([p3r, p3g, p3b], axis=-1)], axis=1)  # (m, 4, 3)
        diff = b[:, :, None, :] - pal[:, None, :, :]  # (m, 16, 4, 3)
        dist = (diff * diff).sum(axis=-1)
        idx = dist.argmin(axis=2).astype(np.uint32)  # (m, 16)
        bits = np.zeros(b.shape[0], dtype=np.uint32)
        for t in range(16):
            bits |= (idx[:, t] & 3) << np.uint32(2 * t)
        rec = np.zeros((b.shape[0], 4), dtype=np.uint16)
        rec[:, 0] = c0s.astype(np.uint16)
        rec[:, 1] = c1s.astype(np.uint16)
        rec[:, 2] = (bits & 0xFFFF).astype(np.uint16)
        rec[:, 3] = (bits >> 16).astype(np.uint16)
        raw = rec.astype("<u2").tobytes()
        out[s * 8:(s + b.shape[0]) * 8] = raw
    return bytes(out)


def _mip_half(rgb):
    """2x2 box downsample (uint8 RGB, even sizes)."""
    a = rgb.astype(np.float32)
    h, w, _ = a.shape
    b = a.reshape(h // 2, 2, w // 2, 2, 3).mean(axis=(1, 3))
    return np.clip(b + 0.5, 0, 255).astype(np.uint8)


def encode_dds_bc1(rgb, mips=True):
    """Opaque BC1 DDS with full mip chain. `rgb` is uint8 (H, W, 3), H/W multiples of 4."""
    h, w, _ = rgb.shape
    if h % 4 or w % 4:
        raise ValueError("BC1 input needs dimensions in multiples of 4")
    levels = []
    cur = rgb
    while True:
        levels.append(_encode_bc1_blocks(cur))
        ch, cw = cur.shape[0], cur.shape[1]
        if not mips or (cw == 1 and ch == 1):
            break
        # stop at 4x4 for the encoded levels; BC1 needs 4-wide blocks
        if cw <= 4 and ch <= 4:
            break
        if cw < 4 or ch < 4:
            # pad tiny levels up to 4x4 so each level is a valid BC1 block
            pad = np.zeros((max(4, ch), max(4, cw), 3), dtype=np.uint8)
            pad[:ch, :cw] = cur
            pad[ch:, :] = cur[-1:, :]
            pad[:, cw:] = pad[:, cw - 1:cw]
            levels.append(_encode_bc1_blocks(pad))
            break
        cur = _mip_half(cur)
    # Add the smallest 4/2/1 mip levels for a complete chain, each a 4x4 block (8 bytes).
    last = cur
    while last.shape[0] > 1 or last.shape[1] > 1:
        nh = max(1, last.shape[0] // 2)
        nw = max(1, last.shape[1] // 2)
        if nh >= 4 and nw >= 4:
            last = _mip_half(last)
            levels.append(_encode_bc1_blocks(last))
        else:
            # box downsample the last 4x4 -> 2x2 -> 1x1 levels with numpy only
            last = _mip_half(last)
            pad = np.pad(last, ((0, 4 - nh), (0, 4 - nw), (0, 0)), mode="edge")
            levels.append(_encode_bc1_blocks(pad))
    nlev = len(levels)
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000 | (0x20000 if nlev > 1 else 0)
    caps = 0x1000 | (0x400008 if nlev > 1 else 0)
    hdr = bytearray(128)
    hdr[0:4] = b"DDS "
    # dwSize, dwFlags, dwHeight, dwWidth, dwPitchOrLinearSize, dwDepth, dwMipMapCount
    struct.pack_into("<IIIIIII", hdr, 4, 124, flags, h, w, w * 4, 0, nlev)
    # DDS_PIXELFORMAT: size 32, flags FOURCC, fourCC 'DXT1'
    struct.pack_into("<II", hdr, 76, 32, 0x4)
    hdr[84:88] = b"DXT1"
    struct.pack_into("<IIIII", hdr, 108, caps, 0, 0, 0, 0)
    out = bytearray(hdr)
    for blob in levels:
        out += blob
    return bytes(out), nlev, [len(x) for x in levels]


def save_png(path, rgb):
    """Write an 8-bit RGB PNG with the standard library only (no Pillow needed)."""
    a = np.ascontiguousarray(rgb, dtype=np.uint8)
    if a.ndim != 3 or a.shape[2] != 3:
        raise ValueError("save_png expects a uint8 RGB array")
    h, w, _ = a.shape
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        rows.extend(a[y].tobytes())

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))
    Path(path).write_bytes(blob)


def dds_memory_bytes(levels_len):
    """GPU memory for the mip chain (sum of level blocks, no 128-byte file header)."""
    return sum(levels_len)
