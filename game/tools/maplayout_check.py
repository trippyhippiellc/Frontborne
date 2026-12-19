#!/usr/bin/env python3
"""Source-level layout checks for the generated maps.

Builds each map with mapgen_lib (no files written) and checks:
  * no team / personal spawn sits inside a building, cover, wall, platform or landmark foot;
  * the walkable ground is connected: red spawns, blue spawns, personal spawns, bomb sites /
    loot and the ground just outside every building door are all reachable from one another
    (grid BFS, 1 m cells, water blocked except under piers/decks);
  * no red spawn has a straight eye-height sightline to a blue spawn on the TDM / S&D maps;
  * report cover counts (chest height 1.0-1.5 m, full height >= 2.0 m).

Usage: python game/tools/maplayout_check.py [--only id ...]
"""
from __future__ import annotations

import argparse
import math
import sys
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from mapgen_lib.pipeline import build_map          # noqa: E402
from mapgen_lib.catalog import rot_xz, point_in_rect, dist_point_segment  # noqa: E402
from mapgen_lib.builder_terrain import landmark_footprint  # noqa: E402


def oriented_rect_contains(x, z, cx, cz, w, d, yaw, margin=0.0):
    a = math.radians(yaw)
    dx, dz = x - cx, z - cz
    lx = dx * math.cos(a) - dz * math.sin(a)
    lz = dx * math.sin(a) + dz * math.cos(a)
    return abs(lx) <= w * 0.5 + margin and abs(lz) <= d * 0.5 + margin


def solids(b):
    """List of (kind, cx, cz, w, d, yaw, height) footprints that block a player at ground level."""
    out = []
    for bd in b.buildings:
        out.append(("building", bd["x"], bd["z"], bd["w"], bd["d"], bd.get("yaw", 0.0), bd["h"]))
    for c in b.covers:
        out.append(("cover", c["x"], c["z"], c["w"], c["d"], c.get("yaw", 0.0), c.get("h", 1.2)))
    for lm in b.landmarks:
        lw, ld = landmark_footprint(lm)
        out.append(("landmark", lm["x"], lm["z"], lw, ld, lm.get("yaw", 0.0), 5.0))
    for p in b.src.get("platforms", []):
        for (kind, cx, cz, w, d, yaw, h) in platform_solids(b, p):
            out.append((kind, cx, cz, w, d, yaw, h))
    return out


def platform_solids(b, p):
    """Deck and ramp footprints of a platform (deck is only solid at its own height, so for the
    ground BFS it is listed as 'plural' kind 'deck' and treated as walkable-under?  No: decks
    stand on posts; players can walk under a high deck, so only ramps and low posts block.)"""
    out = []
    yaw = p.get("yaw", 0.0)
    for r in p.get("ramps", []):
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
        out.append(("ramp", p["x"] + ox, p["z"] + oz, pw, pd, yaw, float(p["h"])))
    return out


def walls_block(b, x, z, margin=0.0):
    for wl in b.walls:
        pts = wl["points"]
        lim = wl.get("thick", 0.4) * 0.5 + margin
        for k in range(len(pts) - 1):
            if dist_point_segment(x, z, pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]) <= lim:
                return True
    return False


def deck_cover(b, x, z):
    """True if (x,z) is under a pier or a platform deck (walkable over water)."""
    for p in b.src.get("piers", []):
        if oriented_rect_contains(x, z, p["x"], p["z"], p["w"], p["d"], p.get("yaw", 0.0)):
            return True
    for p in b.src.get("platforms", []):
        if oriented_rect_contains(x, z, p["x"], p["z"], p["w"], p["d"], p.get("yaw", 0.0)):
            return True
    return False


def in_water(b, x, z):
    for w in b.waters:
        if point_in_rect(x, z, w["x"], w["z"], w["w"], w["d"]) and not deck_cover(b, x, z):
            return True
    return False


def blocked_at(b, sol, x, z, cell=0.9, ignore=None):
    """Cell is blocked for walking (ground-level check with a 0.4 m body radius)."""
    m = cell * 0.5
    if abs(x) > b.hx - 0.5 or abs(z) > b.hz - 0.5:
        return True
    if in_water(b, x, z):
        return True
    if walls_block(b, x, z, 0.35):
        return True
    for (kind, cx, cz, w, d, yaw, h) in sol:
        if kind == "building":
            if oriented_rect_contains(x, z, cx, cz, w, d, yaw, 0.4):
                if ignore and ignore(kind, cx, cz):
                    continue
                return True
        elif kind in ("cover", "landmark", "ramp"):
            if oriented_rect_contains(x, z, cx, cz, w, d, yaw, 0.35):
                return True
    return False


def segment_hits_rect(ax, az, bx, bz, cx, cz, w, d, yaw, pad=0.0):
    """Liang-Barsky in the rectangle's local frame."""
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)

    def local(x, z):
        dx, dz = x - cx, z - cz
        return (dx * ca - dz * sa, dx * sa + dz * ca)
    p0 = local(ax, az)
    p1 = local(bx, bz)
    hw, hd = w * 0.5 + pad, d * 0.5 + pad
    dx, dz = p1[0] - p0[0], p1[1] - p0[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p0[0] + hw), (dx, hw - p0[0]), (-dz, p0[1] + hd), (dz, hd - p0[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return False
            t0 = max(t0, r)
        else:
            if r < t0:
                return False
            t1 = min(t1, r)
    return t0 <= t1


def check_map(sp):
    entries, info, br, b, spawns = build_map(sp, None)
    errs = []
    sol = solids(b)
    all_spawns = [("red", p) for p in spawns["red"]] + [("blue", p) for p in spawns["blue"]] + \
                 [("personal", p) for p in spawns["personal"]]
    # 1. spawns clear of solids
    for (team, (x, z, _yaw)) in all_spawns:
        for (kind, cx, cz, w, d, yaw, h) in sol:
            if oriented_rect_contains(x, z, cx, cz, w, d, yaw, 0.7):
                errs.append(f"{team} spawn ({x:.1f},{z:.1f}) inside {kind} at ({cx:.0f},{cz:.0f})")
        if walls_block(b, x, z, 0.8):
            errs.append(f"{team} spawn ({x:.1f},{z:.1f}) too close to a wall")
        if in_water(b, x, z):
            errs.append(f"{team} spawn ({x:.1f},{z:.1f}) in water")
    # 2. connectivity grid
    cell = 2.0 if b.W > 500 else 1.0
    nx = int(math.ceil(b.W / cell))
    nz = int(math.ceil(b.D / cell))

    def cell_of(x, z):
        return (min(nx - 1, max(0, int((x + b.hx) / cell))), min(nz - 1, max(0, int((z + b.hz) / cell))))

    def center(ci, cj):
        return (-b.hx + (ci + 0.5) * cell, -b.hz + (cj + 0.5) * cell)

    cache = {}

    def is_blocked(ci, cj):
        if ci < 0 or cj < 0 or ci >= nx or cj >= nz:
            return True
        k = (ci, cj)
        if k not in cache:
            x, z = center(ci, cj)
            cache[k] = blocked_at(b, sol, x, z, cell)
        return cache[k]

    def nearest_free(x, z):
        ci, cj = cell_of(x, z)
        if not is_blocked(ci, cj):
            return (ci, cj)
        for r in range(1, 8):
            for dj in range(-r, r + 1):
                for di in range(-r, r + 1):
                    if max(abs(di), abs(dj)) != r:
                        continue
                    if not is_blocked(ci + di, cj + dj):
                        return (ci + di, cj + dj)
        return None

    starts = [("red", nearest_free(*p[:2])) for p in spawns["red"]] + \
             [("blue", nearest_free(*p[:2])) for p in spawns["blue"]]
    for team, p in starts:
        if p is None:
            errs.append(f"{team} spawn has no free cell near it")
    start_cells = [p for _t, p in starts if p]
    if start_cells:
        seen = {start_cells[0]}
        dq = deque([start_cells[0]])
        while dq:
            ci, cj = dq.popleft()
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                k = (ci + di, cj + dj)
                if k in seen or is_blocked(*k):
                    continue
                seen.add(k)
                dq.append(k)
        for team, p in starts:
            if p and p not in seen:
                errs.append(f"{team} spawn at cell {p} is cut off from the red spawn")
        for p in spawns["personal"]:
            q = nearest_free(*p[:2])
            if q is None or q not in seen:
                errs.append(f"personal spawn ({p[0]:.0f},{p[1]:.0f}) is cut off")
        for o in b.src.get("objectives", []):
            inside = any(oriented_rect_contains(o["x"], o["z"], bd["x"], bd["z"], bd["w"], bd["d"], bd.get("yaw", 0.0))
                         for bd in b.buildings)
            if inside:
                continue          # bomb site inside a building: its doors are checked above
            q = nearest_free(o["x"], o["z"])
            if q is None or q not in seen:
                errs.append(f"objective ({o['x']:.0f},{o['z']:.0f}) is cut off")
        for l in b.src.get("loot", []):
            if any(oriented_rect_contains(l["x"], l["z"], bd["x"], bd["z"], bd["w"], bd["d"], bd.get("yaw", 0.0))
                   for bd in b.buildings):
                continue          # loot inside a building: its doors are checked above
            q = nearest_free(l["x"], l["z"])
            if q is None or q not in seen:
                errs.append(f"loot ({l['x']:.0f},{l['z']:.0f}) is cut off")
        # every building door must open onto a reachable outside cell
        for bd in b.buildings:
            yaw = bd.get("yaw", 0.0)
            for dr in bd.get("doors", []):
                side = str(dr.get("side", "south")).lower()
                at = dr.get("at", 0.0)
                dw = dr.get("width", 2.4)
                if side in ("south", "north"):
                    lz = (-(bd["d"] * 0.5) if side == "south" else bd["d"] * 0.5) + (-1.6 if side == "south" else 1.6)
                    lx = at
                else:
                    lx = (-(bd["w"] * 0.5) if side == "west" else bd["w"] * 0.5) + (-1.6 if side == "west" else 1.6)
                    lz = at
                ox, oz = rot_xz(lx, lz, yaw)
                q = nearest_free(bd["x"] + ox, bd["z"] + oz)
                if q is None or q not in seen:
                    errs.append(f"door {side}@{at} of building ({bd['x']:.0f},{bd['z']:.0f}) is blocked or cut off")
                if dw < 2.0:
                    errs.append(f"door too narrow: {dw} m")
        # 3. direct spawn sightline (TDM / S&D only)
        if "battleroyale" not in info["modes"]:
            tall = [(cx, cz, w, d, yaw) for (kind, cx, cz, w, d, yaw, h) in sol
                    if kind in ("building", "landmark") or (kind == "cover" and h >= 1.6)]
            for wl in b.walls:
                pts = wl["points"]
                if wl.get("h", 3.0) < 1.6:
                    continue
                for k in range(len(pts) - 1):
                    ax, az = pts[k][0], pts[k][1]
                    bx, bz = pts[k + 1][0], pts[k + 1][1]
                    L = math.hypot(bx - ax, bz - az)
                    if L > 0.1:
                        yaw = math.degrees(math.atan2(-(bz - az), bx - ax))
                        tall.append(((ax + bx) * 0.5, (az + bz) * 0.5, L, wl.get("thick", 0.4), yaw))
            bad_los = 0
            for (rx, rz, _) in spawns["red"]:
                for (bx, bz, _) in spawns["blue"]:
                    hit = False
                    for (cx, cz, w, d, yaw) in tall:
                        if segment_hits_rect(rx, rz, bx, bz, cx, cz, w, d, yaw, 0.05):
                            hit = True
                            break
                    if not hit:
                        # terrain that rises 4 m above the lower spawn also breaks the view
                        blocked = False
                        steps = 60
                        for i in range(1, steps):
                            t = i / steps
                            x, z = rx + (bx - rx) * t, rz + (bz - rz) * t
                            if b.height(x, z) > 3.0 + min(b.height(rx, rz), b.height(bx, bz)):
                                blocked = True
                                break
                        if not blocked:
                            bad_los += 1
                            if bad_los <= 3:
                                errs.append(f"direct sightline red({rx:.0f},{rz:.0f}) -> blue({bx:.0f},{bz:.0f})")
            if bad_los > 3:
                errs.append(f"... and {bad_los - 3} more direct spawn sightlines")
    # cover report
    chest = sum(1 for c in b.covers if 1.0 <= c.get("h", 1.2) <= 1.5)
    full = sum(1 for c in b.covers if c.get("h", 1.2) >= 2.0)
    return info, errs, {"chest": chest, "full": full, "covers": len(b.covers),
                        "platforms": len(b.src.get("platforms", []))}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Map layout checks")
    game = HERE.parent
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args(argv)
    sources = sorted((game / "maps").glob("*.json"))
    if args.only:
        sources = [s for s in sources if s.stem in args.only]
    failed = 0
    for sp in sources:
        info, errs, rep = check_map(sp)
        print(f"[{info['id']}] covers={rep['covers']} (chest {rep['chest']}, full {rep['full']}), "
              f"platforms={rep['platforms']}, tris={info['triangles_render']}, props={info['props']}: "
              f"{'OK' if not errs else 'FAILED'}")
        for e in errs[:15]:
            print("  " + e)
        if len(errs) > 15:
            print(f"  ... {len(errs) - 15} more")
        if errs:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
