#!/usr/bin/env python3
"""Top-down preview PNGs for the generated maps (standard library only).

Builds every map with mapgen_lib (no files written by mapgen), rasterises the layout to a
small indexed-colour PNG (one per map, under 120 KB) and one overview sheet.

Usage:
  python game/tools/map_preview.py [--out DIR] [--only id ...]
Writes DIR/<id>.png and DIR/overview.png (default DIR: game/maps/out/previews).
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from mapgen_lib.pipeline import build_map          # noqa: E402
from mapgen_lib.catalog import rot_xz               # noqa: E402
from mapgen_lib.builder_terrain import landmark_footprint  # noqa: E402

# ── palette (indexed PNG, 8 bits per pixel) ────────────────────────────────────
PAL = [
    (0, 0, 0),          # 0 unused / outline
    (86, 116, 66),      # 1 grass
    (64, 94, 58),       # 2 grass2
    (150, 124, 86),     # 3 dirt
    (128, 106, 78),     # 4 dirt2
    (196, 182, 150),    # 5 sand / snow
    (138, 134, 128),    # 6 concrete
    (122, 120, 118),    # 7 concrete2
    (164, 160, 152),    # 8 pavement
    (58, 60, 64),       # 9 road
    (72, 70, 72),       # 10 road2
    (62, 108, 156),     # 11 water
    (150, 92, 74),      # 12 brick
    (124, 74, 62),      # 13 brick2
    (130, 128, 124),    # 14 wall concrete
    (112, 112, 110),    # 15 wall concrete2
    (110, 126, 138),    # 16 metal wall
    (98, 112, 122),     # 17 metal2 / harbor
    (150, 116, 76),     # 18 wood wall
    (100, 96, 90),      # 19 roof flat
    (90, 98, 104),      # 20 roof metal
    (128, 96, 66),      # 21 roof wood
    (70, 120, 84),      # 22 container green
    (62, 96, 150),      # 23 container blue
    (92, 100, 108),     # 24 cover metal
    (170, 132, 82),     # 25 cover wood / crate
    (56, 66, 46),       # 26 tree
    (58, 132, 74),      # 27 platform deck
    (226, 78, 70),      # 28 red spawn
    (72, 140, 232),     # 29 blue spawn
    (250, 214, 64),     # 30 objective
    (96, 226, 226),     # 31 loot
    (206, 200, 190),    # 32 landmark light
    (36, 38, 42),       # 33 land mark dark
    (198, 130, 96),     # 34 pier / wood floor
    (76, 80, 86),       # 35 wall boundary
    (250, 250, 250),    # 36 prop dot
    (170, 164, 150),    # 37 door gap
    (58, 124, 190),     # 38 ice water edge
    (180, 176, 168),    # 39 strip border
]

MAT_COLOR = {
    "grass": 1, "grass2": 2, "dirt": 3, "dirt2": 4, "sand": 5, "soil": 3,
    "concrete": 6, "concrete2": 7, "pavement": 8, "road": 9, "road2": 10, "water": 11,
    "wall_brick": 12, "wall_brick2": 13, "wall_concrete": 14, "wall_concrete2": 15,
    "wall_metal": 16, "wall_metal2": 17, "wall_harbor": 17, "wall_tower": 15, "wall_tower2": 14,
    "wall_wood": 18, "roof_flat": 19, "roof_flat2": 19, "roof_metal": 20, "roof_wood": 21,
    "roof_tower": 21, "floor_concrete": 6, "floor_metal": 24, "floor_wood": 34,
    "floor_desert": 3, "pier_wood": 34, "cover_container": 22, "cover_container2": 23,
    "cover_metal": 24, "cover_wood": 25,
}
PROP_COLOR = {
    "tree_01": 26, "tree_02": 26, "tree_03": 26, "harbortree_01": 26, "sentree_01": 26,
    "container_02": 22, "truck_01": 36, "armoredcar_01": 36, "fluidtank_01": 36,
    "streetlight_01": 36, "bench_01": 25, "rock_05": 33, "drum_01": 28,
    "weaponbox_03": 30, "horrorbox_01": 25, "villbox_01": 25,
}


def png_bytes(w, h, pixels):
    """Indexed-colour PNG (colour type 3, 8 bit) from a bytes object of palette indices."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += pixels[y * w:(y + 1) * w]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    plte = b"".join(bytes(c) for c in PAL[:40])
    out = b"\x89PNG\r\n\x1a\n"
    out += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0))
    out += chunk(b"PLTE", plte)
    out += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    out += chunk(b"IEND", b"")
    return out


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray([bg]) * (w * h)

    def pset(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y * self.w + x] = c

    def rect(self, x0, y0, x1, y1, c):
        x0, x1 = sorted((int(x0), int(x1)))
        y0, y1 = sorted((int(y0), int(y1)))
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.w - 1, x1), min(self.h - 1, y1)
        if x1 < x0 or y1 < y0:
            return
        row = bytes([c]) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            at = y * self.w + x0
            self.px[at:at + len(row)] = row

    def line(self, x0, y0, x1, y1, c, thick=1):
        steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        r = max(0, int(thick) // 2)
        for i in range(steps + 1):
            t = i / max(1, steps)
            x = int(round(x0 + (x1 - x0) * t))
            y = int(round(y0 + (y1 - y0) * t))
            if r == 0:
                self.pset(x, y, c)
            else:
                self.rect(x - r, y - r, x + r, y + r, c)


class View:
    def __init__(self, bw, bd, size=600, margin=14):
        self.size = size
        self.scale = (size - 2 * margin) / max(bw, bd)
        self.bw, self.bd = bw, bd
        self.ox = margin + (size - 2 * margin - bw * self.scale) * 0.5
        self.oy = margin + (size - 2 * margin - bd * self.scale) * 0.5

    def xy(self, x, z):
        # north (+z) is up
        return (self.ox + (x + self.bw * 0.5) * self.scale,
                self.oy + (self.bd * 0.5 - z) * self.scale)

    def fill_rect(self, cv, cx, cz, w, d, yaw, c):
        """Fill an oriented rectangle (centre cx,cz, size w,d, metres)."""
        if w <= 0 or d <= 0:
            return
        ext = 0.5 * math.hypot(w, d)
        x0, y0 = self.xy(cx - ext, cz + ext)
        x1, y1 = self.xy(cx + ext, cz - ext)
        X0, X1 = max(0, int(x0)), min(cv.w - 1, int(math.ceil(x1)))
        Y0, Y1 = max(0, int(y0)), min(cv.h - 1, int(math.ceil(y1)))
        if X1 < X0 or Y1 < Y0:
            return
        a = math.radians(yaw)
        ca, sa = math.cos(a), math.sin(a)
        hw, hd = w * 0.5, d * 0.5
        s = self.scale
        for py in range(Y0, Y1 + 1):
            wz = self.bd * 0.5 - (py + 0.5 - self.oy) / s
            for px in range(X0, X1 + 1):
                wx = (px + 0.5 - self.ox) / s - self.bw * 0.5
                dx, dz = wx - cx, wz - cz
                # inverse of rot_xz: local = R(-yaw) * world
                lx = dx * ca - dz * sa
                lz = dx * sa + dz * ca
                if -hw <= lx <= hw and -hd <= lz <= hd:
                    cv.px[py * cv.w + px] = c

    def outline_rect(self, cv, cx, cz, w, d, yaw, c, pad=0.0):
        for (lx, lz, pw, pd) in ((0, -d * 0.5, w, 0.35), (0, d * 0.5, w, 0.35),
                                 (-w * 0.5, 0, 0.35, d), (w * 0.5, 0, 0.35, d)):
            ox, oz = rot_xz(lx, lz, yaw)
            self.fill_rect(cv, cx + ox, cz + oz, pw + pad, pd + pad, yaw, c)

    def dot(self, cv, x, z, c, r=2):
        px, py = self.xy(x, z)
        cv.rect(int(px) - r, int(py) - r, int(px) + r, int(py) + r, c)


def render_map(b: dict, spawns, size=600):
    """Draw one map top-down. Returns an indexed canvas."""
    bg = MAT_COLOR.get(b.background, 1)
    # coarse terrain: sample the ground material on a grid, then overlay shapes
    cv = Canvas(size, size, bg)
    v = View(b.W, b.D, size)
    step = 4.0 if b.W > 500 else 1.5
    z = -b.hz
    while z < b.hz:
        x = -b.hx
        while x < b.hx:
            m = MAT_COLOR.get(b.ground_material(x + step * 0.5, z + step * 0.5), bg)
            p0 = v.xy(x, z + step)
            p1 = v.xy(x + step, z)
            if m != bg:
                cv.rect(p0[0], p0[1], p1[0], p1[1], m)
            x += step
        z += step
    # hills shading omitted (terrain colours carry the layout)
    # water
    for w in b.waters:
        c = MAT_COLOR.get(w.get("tex", "water"), 11)
        v.fill_rect(cv, w["x"], w["z"], w["w"], w["d"], 0.0, c)
    # roads
    for r in b.roads:
        c = MAT_COLOR.get(r.get("tex", "road"), 9)
        pts = r["points"]
        th = max(1, int(round(r.get("width", 8.0) * v.scale)))
        for k in range(len(pts) - 1):
            a = v.xy(pts[k][0], pts[k][1])
            d = v.xy(pts[k + 1][0], pts[k + 1][1])
            cv.line(a[0], a[1], d[0], d[1], c, th)
    # piers
    for p in b.src.get("piers", []):
        c = MAT_COLOR.get(p.get("tex", "pier_wood"), 34)
        v.fill_rect(cv, p["x"], p["z"], p["w"], p["d"], p.get("yaw", 0.0), c)
    # platforms (decks with ramps)
    for p in b.src.get("platforms", []):
        c = MAT_COLOR.get(p.get("tex", "floor_metal"), 27)
        v.fill_rect(cv, p["x"], p["z"], p["w"], p["d"], p.get("yaw", 0.0), c)
        for r in p.get("ramps", []):
            yaw = p.get("yaw", 0.0)
            sname = str(r.get("side", "south")).lower()
            rw = float(r.get("width", 3.0))
            rl = float(r.get("len", float(p["h"]) * 3.0))
            at = float(r.get("at", 0.0))
            if sname in ("south", "north"):
                dz = -1.0 if sname == "south" else 1.0
                lx, lz = at, dz * (p["d"] * 0.5 + rl * 0.5)
                pw, pd = rw, rl
            else:
                dx = -1.0 if sname == "west" else 1.0
                lx, lz = dx * (p["w"] * 0.5 + rl * 0.5), at
                pw, pd = rl, rw
            ox, oz = rot_xz(lx, lz, yaw)
            v.fill_rect(cv, p["x"] + ox, p["z"] + oz, pw, pd, yaw, 34)
    # buildings
    for bd in b.buildings:
        yaw = bd.get("yaw", 0.0)
        wall = MAT_COLOR.get(bd.get("wall", "wall_concrete"), 14)
        roof = MAT_COLOR.get(bd.get("roof", "roof_flat"), 19)
        if bd.get("open", False):
            v.fill_rect(cv, bd["x"], bd["z"], bd["w"], bd["d"], yaw, MAT_COLOR.get(bd.get("floor") or bd.get("wall"), 38))
            v.outline_rect(cv, bd["x"], bd["z"], bd["w"], bd["d"], yaw, wall)
        else:
            v.fill_rect(cv, bd["x"], bd["z"], bd["w"], bd["d"], yaw, roof)
            v.outline_rect(cv, bd["x"], bd["z"], bd["w"], bd["d"], yaw, wall, pad=0.2)
        for dr in bd.get("doors", []):
            side = str(dr.get("side", "south")).lower()
            dw = dr.get("width", 2.4)
            at = dr.get("at", 0.0)
            if side in ("south", "north"):
                lz = -(bd["d"] * 0.5) if side == "south" else (bd["d"] * 0.5)
                lx = at
                pw, pd = dw, 0.6
            else:
                lx = -(bd["w"] * 0.5) if side == "west" else (bd["w"] * 0.5)
                lz = at
                pw, pd = 0.6, dw
            ox, oz = rot_xz(lx, lz, yaw)
            v.fill_rect(cv, bd["x"] + ox, bd["z"] + oz, pw, pd, yaw, 37)
    # walls
    for wl in b.walls:
        c = MAT_COLOR.get(wl.get("tex", "wall_concrete"), 14)
        pts = wl["points"]
        th = max(1, int(round(wl.get("thick", 0.4) * v.scale)))
        for k in range(len(pts) - 1):
            a = v.xy(pts[k][0], pts[k][1])
            d = v.xy(pts[k + 1][0], pts[k + 1][1])
            cv.line(a[0], a[1], d[0], d[1], c, th)
    # cover
    for c in b.covers:
        col = MAT_COLOR.get(c.get("tex", "wall_concrete"), 14)
        v.fill_rect(cv, c["x"], c["z"], c["w"], c["d"], c.get("yaw", 0.0), col)
    # landmarks
    for lm in b.landmarks:
        lw, ld = landmark_footprint(lm)
        c = 33 if lm.get("type") in ("flare_stack", "crane") else 32
        v.fill_rect(cv, lm["x"], lm["z"], lw, ld, lm.get("yaw", 0.0), c)
        v.outline_rect(cv, lm["x"], lm["z"], lw, ld, lm.get("yaw", 0.0), 33)
    # props (small dots)
    for (name, x, y, z, yaw, scale) in b.props:
        c = PROP_COLOR.get(name, 36)
        v.dot(cv, x, z, c, 1 if b.W > 500 else 1)
    # loot
    for l in b.src.get("loot", []):
        v.dot(cv, l["x"], l["z"], 31, 1)
    # objectives
    for o in b.src.get("objectives", []):
        v.dot(cv, o["x"], o["z"], 30, 4)
    # spawns
    for (x, z, _yaw) in spawns["red"]:
        v.dot(cv, x, z, 28, 3)
    for (x, z, _yaw) in spawns["blue"]:
        v.dot(cv, x, z, 29, 3)
    for (x, z, _yaw) in spawns["personal"]:
        v.dot(cv, x, z, 36, 2)
    return cv


def thumb(cv, size):
    """Nearest-neighbour downscale of an indexed canvas."""
    out = bytearray(size * size)
    for y in range(size):
        sy = min(cv.h - 1, int((y + 0.5) * cv.h / size))
        for x in range(size):
            sx = min(cv.w - 1, int((x + 0.5) * cv.w / size))
            out[y * size + x] = cv.px[sy * cv.w + sx]
    return out


def make_overview(canvases, path, cols=4, cell=360, gap=10):
    rows = (len(canvases) + cols - 1) // cols
    W = cols * cell + (cols + 1) * gap
    H = rows * cell + (rows + 1) * gap
    px = bytearray([0]) * (W * H)
    for i, cv in enumerate(canvases):
        r, c = divmod(i, cols)
        t = thumb(cv, cell)
        x0 = gap + c * (cell + gap)
        y0 = gap + r * (cell + gap)
        for y in range(cell):
            at = (y0 + y) * W + x0
            px[at:at + cell] = t[y * cell:(y + 1) * cell]
    path.write_bytes(png_bytes(W, H, bytes(px)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Top-down map previews")
    game = HERE.parent
    ap.add_argument("--out", default=str(game / "maps" / "out" / "previews"))
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--size", type=int, default=600)
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sources = sorted((game / "maps").glob("*.json"))
    if args.only:
        sources = [s for s in sources if s.stem in args.only]
    canvases = []
    for sp in sources:
        _entries, _info, _br, b, spawns = build_map(sp, None)
        cv = render_map(b, spawns, args.size)
        p = out / f"{b.id}.png"
        p.write_bytes(png_bytes(cv.w, cv.h, bytes(cv.px)))
        canvases.append(cv)
        print(f"wrote {p} ({p.stat().st_size} bytes)")
    if len(canvases) == 7:
        op = out / "overview.png"
        make_overview(canvases, op)
        print(f"wrote {op} ({op.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
