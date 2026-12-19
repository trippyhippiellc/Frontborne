"""Command line of the map generator (python game/tools/mapgen.py --all)."""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

from .formats import build_sff, read_sff
from .pipeline import build_map, self_check

def data_index(data_dir):
    """Light index of the data pack (area archives): keys and which textures/objects exist."""
    area = Path(data_dir) / "area"
    keys = set()
    for p in sorted(area.glob("*.sff")):
        with open(p, "rb") as f:
            raw = f.read(4)
            if len(raw) < 4:
                continue
            count = struct.unpack("<I", raw)[0]
            if count > 100000:
                continue
            table = f.read(136 * count)
            if len(table) < 136 * count:
                continue
        for i in range(count):
            at = i * 136
            name = table[at:at + 128].split(b"\0", 1)[0].decode("cp949", "replace")
            keys.add(name.replace("\\", "/").lower())
    return {"keys": keys}


# ── Main ───────────────────────────────────────────────────────────────────────
def main(argv=None):
    here = Path(__file__).resolve().parent
    game = here.parent.parent          # game/tools/mapgen_lib/cli.py -> game
    ap = argparse.ArgumentParser(description="Frontborne map generator")
    ap.add_argument("--map", action="append", default=[], help="map source JSON (repeatable)")
    ap.add_argument("--all", action="store_true", help="build every game/maps/*.json")
    ap.add_argument("--out", default=str(game / "maps" / "out"), help="output folder")
    ap.add_argument("--archive-name", default="area_900.sff", help="archive file name in the data area folder")
    ap.add_argument("--install", default="", help="data folder to install into (e.g. game/bin/data)")
    ap.add_argument("--no-textures", action="store_true",
                    help="with --install: do not also install the procedural texture pack area_901.sff")
    ap.add_argument("--verify-data", default="", help="data folder to check textures/props against")
    args = ap.parse_args(argv)
    sources = [Path(p) for p in args.map]
    if args.all or not sources:
        sources = sorted((game / "maps").glob("*.json"))
    if not sources:
        ap.error("no map sources (use --map FILE or --all)")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = data_index(args.verify_data) if args.verify_data else None
    entries = []
    infos = []
    br_docs = {}
    for sp in sources:
        e, info, br, b, spawns = build_map(sp, index)
        self_check(e, info)
        entries += e
        infos.append(info)
        if "battleroyale" in info["modes"]:
            br_docs[info["id"]] = br
        print(f"[{info['id']}] {info['title']}: {info['size_m'][0]:.0f} x {info['size_m'][1]:.0f} m, "
              f"{info['triangles_render']} render tris in {info['batches_render']} batches, "
              f"{info['triangles_collision']} collision tris, {info['props']} props, "
              f"spawns r/b/p {info['spawns']['red']}/{info['spawns']['blue']}/{info['spawns']['personal']}")
        for wmsg in info["warnings"]:
            print(f"  warning: {wmsg}")
    # keys must be unique in the archive
    names = [n.lower() for n, _ in entries]
    assert len(names) == len(set(names)), "duplicate archive entry"
    archive = build_sff(entries)
    back = read_sff(archive)
    assert len(back) == len(entries)
    arc_path = out_dir / args.archive_name
    arc_path.write_bytes(archive)
    maps_doc = {
        "format": "frontborne.maps.v1",
        "archive": args.archive_name,
        "maps": [{k: v for k, v in i.items() if k not in ("warnings",)} for i in infos],
    }
    (out_dir / "maps.json").write_text(json.dumps(maps_doc, indent=2) + "\n", encoding="utf-8")
    for mid, doc in br_docs.items():
        (out_dir / f"{mid}_br_spawns.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {arc_path} ({len(archive)} bytes, {len(entries)} files) and maps.json")
    if args.install:
        data = Path(args.install)
        area = data / "area"
        if not (data / "area").is_dir():
            raise SystemExit(f"{data} is not a Soldier Front data folder (no area/ folder)")
        area.mkdir(parents=True, exist_ok=True)
        (area / args.archive_name).write_bytes(archive)
        fb = data / "frontborne"
        fb.mkdir(parents=True, exist_ok=True)
        (fb / "maps.json").write_text(json.dumps(maps_doc, indent=2) + "\n", encoding="utf-8")
        for mid, doc in br_docs.items():
            (fb / f"{mid}_br_spawns.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(f"installed into {area / args.archive_name} and {fb}/")
        if not args.no_textures:
            # The modern-look texture pack (texgen.py) goes beside the maps as area_901.sff.
            # It is a separate archive on purpose: the maps' area_900.sff and the shipped
            # archives are never overwritten, and deleting area_901.sff undoes the new look.
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
                import texgen
                texgen.install_texture_pack(data, say=lambda s: print(f"  texgen: {s}"))
            except Exception as ex:   # the maps are installed; a texture failure must not hide that
                print(f"  warning: texture pack not installed ({ex}); run game/tools/texgen.py --install {data}")
    return 0
