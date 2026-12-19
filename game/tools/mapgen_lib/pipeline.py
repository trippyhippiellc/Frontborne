"""Build one map from its JSON source, verify textures/props against the data pack, self-check the bytes."""
from __future__ import annotations

import json
import struct
import math
from pathlib import Path

from .catalog import MATERIALS, SKY_FACES
from .builder_objects import MapBuilder
from .formats import (sector_grid_for, write_cft, write_map_file, write_msf, write_wld,
                      write_worldscript)

def load_source(src_path):
    """Read a map source JSON.  A source may list "parts": JSON files beside it whose list
    values are appended to the same top-level keys (Iron Valley keeps its source in pieces)."""
    p = Path(src_path)
    src = json.loads(p.read_text(encoding="utf-8"))
    for part in src.pop("parts", []):
        doc = json.loads((p.parent / part).read_text(encoding="utf-8"))
        for key, val in doc.items():
            if isinstance(val, list):
                src[key] = list(src.get(key, [])) + val
            else:
                src[key] = val
    return src


def build_map(src_path, verify=None):
    src = load_source(src_path)
    b = MapBuilder(src, Path(src_path).parent)
    b.collision_floor_at = None
    # geometry in a deterministic order
    b.build_props()           # props first so spawn scatter can avoid them
    b.build_terrain()
    b.build_water()
    b.build_roads()
    b.build_piers()
    for bd in b.buildings:
        b.build_building(bd)
    for wl in b.walls:
        b.build_wall(wl)
    for cv in b.covers:
        b.build_cover(cv)
    b.build_platforms()
    for lm in b.landmarks:
        b.build_landmark(lm)
    spawns = b.resolve_spawns()
    msf = write_msf(b.mats_used)
    map_bytes = write_map_file(b)
    cft = write_cft(b)
    wld = write_wld(b)
    xml = write_worldscript(b, spawns)
    folder = f"ground/sf_m_{b.id}"
    entries = [
        (f"{folder}/sf_m_{b.id}.map", map_bytes),
        (f"{folder}/sf_m_{b.id}.msf", msf),
        (f"{folder}/sf_m_{b.id}_c.cft", cft),
        (f"{folder}/sf_m_{b.id}.xml", xml),
        (f"world/sf_m_{b.id}.wld", wld),
    ]
    info = {
        "id": b.id, "title": b.title, "objective": src.get("objective", "Deathmatch"),
        "modes": src.get("modes", []), "size_m": [b.W, b.D], "playable_area_m2": round(b.W * b.D, 1),
        "grid_m": b.grid, "sky": src.get("sky", "morning"),
        "triangles_render": b.render.triangle_count(), "triangles_collision": b.collision.triangle_count(),
        "sectors": sector_grid_for(b)[0] * sector_grid_for(b)[1],
        "batches_render": _count_batches(b),
        "materials": len(b.mats_used), "props": len(b.props),
        "buildings": len(b.buildings), "covers": len(b.covers), "walls": len(b.walls), "landmarks": len(b.landmarks),
        "platforms": len(b.src.get("platforms", [])),
        "roads": len(b.roads), "loot_spots": len(src.get("loot", [])),
        "spawns": {"red": len(spawns["red"]), "blue": len(spawns["blue"]), "personal": len(spawns["personal"])},
        "bounds_cm": {"min": [-b.hx * 100, 0, -b.hz * 100], "max": [b.hx * 100, 60 * 100, b.hz * 100]},
        "files": {k.split("/")[-1]: len(v) for k, v in entries},
        "warnings": b.warnings,
    }
    # BR support file: spawn points, loot spots, named areas (engine cm)
    br = {
        "format": "frontborne.br_spawns.v1",
        "map": b.id,
        "title": b.title,
        "units": "engine centimetres; x east, y up (floor), z north; yaw degrees (0 faces +Z, grows right)",
        "map_size_m": [b.W, b.D],
        "match_seconds_suggested": 1800,
        "spawns": [
            {"id": i, "x": round(x * 100.0, 1), "y": round(b.height(x, z) * 100.0, 1), "z": round(z * 100.0, 1), "yaw": yaw}
            for i, (x, z, yaw) in enumerate(spawns["personal"])
        ],
        "loot_spots": [
            {"name": l.get("name", f"spot{ i}"), "x": round(l["x"] * 100.0, 1), "y": round(b.height(l["x"], l["z"]) * 100.0, 1),
             "z": round(l["z"] * 100.0, 1), "radius": round(l.get("radius", 12.0) * 100.0, 1), "tier": int(l.get("tier", 1))}
            for i, l in enumerate(src.get("loot", []))
        ],
        "areas": [
            {"name": a.get("name", ""), "x": round(a["x"] * 100.0, 1), "z": round(a["z"] * 100.0, 1),
             "width": round(a["w"] * 100.0, 1), "depth": round(a["d"] * 100.0, 1),
             "radius": round(0.5 * math.hypot(a["w"], a["d"]) * 100.0, 1)}
            for a in b.areas if a.get("name")
        ],
    }
    if verify is not None:
        verify_map(b, info, verify)
    return entries, info, br, b, spawns


def verify_map(b, info, index):
    """Check every texture and prop this map names exists in the shipped data pack."""
    keys = index["keys"]
    missing = []
    for name in b.mats_used:
        path = MATERIALS[name][0].replace("\\", "/").lower()
        leaf = path.rsplit("/", 1)[-1]
        stem = leaf.rsplit(".", 1)[0]
        if path in keys:
            continue
        # the loader resolves by exact key, then by extension-less key
        if any(k.startswith(path.rsplit(".", 1)[0] + ".") for k in keys if k.startswith("texture/")):
            continue
        if any(k.endswith("/" + leaf) for k in keys):
            continue
        if any(k.endswith("/" + stem + ".") or (k.endswith("/" + stem) and k.startswith("texture/")) for k in keys):
            continue
        missing.append(f"texture {name}: {path}")
    for (name, *_r) in b.props:
        if not any(k.startswith("object/") and k.endswith("/" + name + ".osf") for k in keys):
            missing.append(f"prop {name}: no .osf")
        if not any(k.startswith("object/") and k.endswith("/" + name + ".val") for k in keys):
            missing.append(f"prop {name}: no .val")
    sky = b.src.get("sky", "morning")
    for face in SKY_FACES:
        if f"sky/{sky.lower()}/{face}" not in keys:
            missing.append(f"sky {sky}/{face}")
    if missing:
        raise SystemExit(f"map {b.id}: data check failed:\n  " + "\n  ".join(missing))


def _count_batches(b):
    """Renderer batches: one per (sector, material) that has triangles."""
    nsx, nsz = sector_grid_for(b)
    pairs = set()
    for tri in b.render.tris:
        cx = (tri[1][0][0] + tri[2][0][0] + tri[3][0][0]) / 3.0
        cz = (tri[1][0][2] + tri[2][0][2] + tri[3][0][2]) / 3.0
        ix = min(nsx - 1, max(0, int((cx + b.hx) / b.W * nsx)))
        iz = min(nsz - 1, max(0, int((cz + b.hz) / b.D * nsz)))
        pairs.add((iz * nsx + ix, tri[0]))
    return len(pairs)


def self_check(entries, info):
    """Read back our own files with an independent reader and check every format rule."""
    by_name = {n.replace("\\", "/").lower(): blob for n, blob in entries}
    mid = info["id"]
    folder = f"ground/sf_m_{mid}"
    # .map
    m = by_name[f"{folder}/sf_m_{mid}.map"]
    ver, typ, ns = struct.unpack_from("<3I", m, 0)
    assert (ver, typ, ns) == (6, 1, info["sectors"]), (ver, typ, ns)
    at = 12
    for s in range(ns):
        secname = m[at:at + 256].split(b"\0", 1)[0].decode()
        assert secname == f"SECTOR_{s + 1:02d}", secname
        at += 256 + 16
        rc = struct.unpack_from("<I", m, at)[0]; at += 4 + 20 * rc
        lc = struct.unpack_from("<I", m, at)[0]; at += 4
        for _ in range(lc):
            at += 256
    pc = struct.unpack_from("<I", m, at)[0]; at += 4
    assert pc == 0
    tris = 0
    batches = 0
    for s in range(ns):
        vc = struct.unpack_from("<I", m, at)[0]; at += 4
        assert vc <= 65535, vc
        for i in range(vc):
            vals = struct.unpack_from("<10f", m, at + i * 40)
            assert all(math.isfinite(v) for v in vals), "non-finite vertex"
        at += 40 * vc
        gc = struct.unpack_from("<I", m, at)[0]; at += 4
        for _ in range(gc):
            mat, ic = struct.unpack_from("<2I", m, at); at += 8
            assert ic % 3 == 0 and ic > 0
            idx = struct.unpack_from(f"<{ic}H", m, at); at += 2 * ic
            assert all(i < vc for i in idx), "index out of range"
            fc = struct.unpack_from("<I", m, at)[0]; at += 4
            assert fc == ic // 3, "normal count"
            for k in range(fc * 3):
                assert math.isfinite(struct.unpack_from("<f", m, at + k * 4)[0])
            at += 12 * fc
            tris += fc
            batches += 1
    assert at == len(m), (at, len(m))
    assert tris == info["triangles_render"], (tris, info["triangles_render"])
    assert batches == info["batches_render"], (batches, info["batches_render"])
    # .msf
    msf = by_name[f"{folder}/sf_m_{mid}.msf"].decode("ascii")
    lines = [l for l in msf.splitlines() if l.strip()]
    decl = int(lines[1].split(":")[-1])
    assert decl == len(lines) - 2 == info["materials"], (decl, len(lines))
    # .cft
    c = by_name[f"{folder}/sf_m_{mid}_c.cft"]
    cver, cm = struct.unpack_from("<2I", c, 0)
    assert (cver, cm) == (6, 1)
    at = 8 + 256 + 12
    cv = struct.unpack_from("<I", c, at)[0]; at += 4 + 12 * cv
    ci = struct.unpack_from("<I", c, at)[0]; at += 4
    assert ci % 3 == 0
    idx = struct.unpack_from(f"<{ci}H", c, at); at += 2 * ci
    assert all(i < cv for i in idx)
    cf = struct.unpack_from("<I", c, at)[0]; at += 4
    assert cf == ci // 3 == info["triangles_collision"], (cf, ci // 3, info["triangles_collision"])
    # .wld
    w = by_name[f"world/sf_m_{mid}.wld"]
    assert w[0] == 15
    at = 1 + 256
    nn = struct.unpack_from("<I", w, at)[0]; at += 4 + 256 * nn
    nsec = struct.unpack_from("<I", w, at)[0]; at += 4
    assert nsec == 1
    at += 100
    no = struct.unpack_from("<I", w, at)[0]; at += 4
    assert no == info["props"], (no, info["props"])
    for i in range(no):
        rec = w[at + i * 128: at + (i + 1) * 128]
        ni = struct.unpack_from("<I", rec, 124)[0]
        assert ni < nn
        wm = struct.unpack_from("<16f", rec, 36)
        assert all(math.isfinite(v) for v in wm)
    at += 128 * no
    ns2 = struct.unpack_from("<I", w, at)[0]; at += 4 + 116 * ns2
    assert ns2 == 0
    g0 = struct.unpack_from("<I", w, at)[0]; at += 4
    g1 = struct.unpack_from("<I", w, at)[0]; at += 4
    g2 = struct.unpack_from("<I", w, at)[0]; at += 4
    assert (g0, g1, g2) == (0, 0xFFFFFFFF, 0)
    npth = struct.unpack_from("<I", w, at)[0]; at += 4 + 256 * npth
    nl = struct.unpack_from("<I", w, at)[0]; at += 4 + nl
    sky_en = struct.unpack_from("<I", w, at)[0]; at += 4
    assert sky_en == 1
    at += 6 * 256
    env = w[at:at + 0x1458]
    assert len(env) == 0x1458
    assert struct.unpack_from("<I", env, 0)[0] == 1
    assert struct.unpack_from("<I", env, 4)[0] == 3
    at += 0x1458 + 16
    assert at == len(w), (at, len(w))
    # .xml
    x = by_name[f"{folder}/sf_m_{mid}.xml"].decode("utf-8")
    assert "<SFWorldScript>" in x and "</SFWorldScript>" in x
    assert x.count("<SpawnData") == sum(info["spawns"].values()), x.count("<SpawnData")
    return True
