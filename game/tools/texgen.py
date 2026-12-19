#!/usr/bin/env python3
"""Frontborne texture pack generator: code-made, seamless 512x512 map textures and skies.

Writes area_901.sff beside the maps' area_900.sff.  The client's data loader opens a folder's
archives highest number first, so every key in area_901 wins over the shipped texture of the
same name, and area_900.sff, the shipped archives (area_001..047) and all game data stay
untouched.  Remove bin\\data\\area\\area_901.sff to go back to the shipped look.

What goes in the archive (all DXT1 .dds with a full mip chain, the format the client uploads
to the graphics card as it is):
  * every texture path the map generator's material catalogue names (Texture\\SF_M_*\\*.jpg):
    the same key, new pixels: concrete, brick, plaster, corrugated metal, rusted steel,
    asphalt, dirt, sand, grass, wood planks, container paint and their variants;
  * sky\\<name>\\{right,left,top,bottom,back,front}.bmp for morning, morning2, afternoon and
    afternoon2 (the four skies the maps name);
  * Texture\\Frontborne\\{snow,ice,sandbag,camo_fabric}.dds, ready for future maps.

Usage (from the game folder, after mapgen.py --all --install bin\\data):
  py -3 tools\\texgen.py --install bin\\data          build the pack and install area_901.sff
  py -3 tools\\texgen.py --out build\\tex             build the pack only
  py -3 tools\\texgen.py --preview build\\tex\\preview  also write the contact sheet and mock-ups
  py -3 tools\\texgen.py --only brick --png DIR      dump one raw texture as a PNG (inspection)

Pure Python, standard library only.  The generator is deterministic: the same seed always
gives the same texture bytes.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from texgen_lib import materials                       # noqa: E402
from texgen_lib.sky import SKY_FACES, SKY_ORDER, sky_faces  # noqa: E402

PACK_NAME = "area_901.sff"
PACK_VERSION = "1.0"
TEX_SIZE = 512

# Shipped material keys the maps already name, mapped to the material we generate for them.
# (path -> material name in materials.SPECS).  These come from mapgen_lib.catalog.MATERIALS.
SHIPPED_KEYS = {
    "Texture\\SF_M_Grass\\Grass.jpg":            "grass",
    "Texture\\SF_M_Grass\\Grass2.jpg":           "grass2",
    "Texture\\SF_M_Ground\\Dirt.jpg":            "dirt",
    "Texture\\SF_M_Ground\\Dirt2.jpg":           "dirt2",
    "Texture\\SF_M_Ground\\Sand.jpg":            "sand",
    "Texture\\SF_M_Ground\\Soil.jpg":            "soil",
    "Texture\\SF_M_Ground\\Floor_desert.jpg":    "floor_desert",
    "Texture\\SF_M_Concrete\\Concrete.jpg":      "concrete",
    "Texture\\SF_M_Concrete\\Concrete2.jpg":     "concrete2",
    "Texture\\SF_M_Concrete\\Pavement.jpg":      "pavement",
    "Texture\\SF_M_Road\\Road.jpg":              "road",
    "Texture\\SF_M_Road\\Road2.jpg":             "road2",
    "Texture\\SF_M_Wall\\Concrete.jpg":          "wall_concrete",
    "Texture\\SF_M_Wall\\Concrete2.jpg":         "wall_concrete2",
    "Texture\\SF_M_Wall\\Brick01.jpg":           "wall_brick",
    "Texture\\SF_M_Wall\\Brick02.jpg":           "wall_brick2",
    "Texture\\SF_M_Wall\\Metal.jpg":             "wall_metal",
    "Texture\\SF_M_Wall\\Metal2.jpg":            "wall_metal2",
    "Texture\\SF_M_Wall\\Wood.jpg":              "wall_wood",
    "Texture\\SF_M_Wall\\Tower.jpg":             "wall_tower",
    "Texture\\SF_M_Wall\\Tower2.jpg":            "wall_tower2",
    "Texture\\SF_M_Wall\\Harbor.jpg":            "wall_harbor",
    "Texture\\SF_M_Roof\\Flat.jpg":              "roof_flat",
    "Texture\\SF_M_Roof\\Flat2.jpg":             "roof_flat2",
    "Texture\\SF_M_Roof\\Metal.jpg":             "roof_metal",
    "Texture\\SF_M_Roof\\Wood.jpg":              "roof_wood",
    "Texture\\SF_M_Roof\\Tower.jpg":             "roof_tower",
    "Texture\\SF_M_Floor\\Concrete.jpg":         "floor_concrete",
    "Texture\\SF_M_Floor\\Wood.jpg":             "floor_wood",
    "Texture\\SF_M_Floor\\Metal.jpg":            "floor_metal",
    "Texture\\SF_M_Floor\\Pier_wood.jpg":         "pier_wood",
    "Texture\\SF_M_Cover\\Container.jpg":        "cover_container",
    "Texture\\SF_M_Cover\\Container2.jpg":       "cover_container2",
    "Texture\\SF_M_Cover\\Metal.jpg":            "cover_metal",
    "Texture\\SF_M_Cover\\Wood.jpg":             "cover_wood",
}

# New keys (not named by any shipped map yet): snow, ice, sandbag, camo fabric.
NEW_KEYS = {
    "Texture\\Frontborne\\snow.dds":         "snow",
    "Texture\\Frontborne\\ice.dds":          "ice",
    "Texture\\Frontborne\\sandbag.dds":      "sandbag",
    "Texture\\Frontborne\\camo_fabric.dds":  "camo_fabric",
}


def build_entries(cache_dir=None, log=print):
    """Return a list of (key, rgb_bytes, kind) for every entry of the pack.
    kind is 'tex' or 'sky'.  Each material is built once even when two keys share it."""
    from texgen_lib.png import downsample_to
    entries = []
    built = {}
    jobs = []
    for key, name in SHIPPED_KEYS.items():
        jobs.append((key, name, "tex"))
    for key, name in NEW_KEYS.items():
        jobs.append((key, name, "tex"))
    for sky in SKY_ORDER:
        for face in SKY_FACES:
            jobs.append((f"sky\\{sky}\\{face}", sky, "sky"))
    t0 = time.time()
    done = 0
    for key, name, kind in jobs:
        if kind == "tex":
            if name not in built:
                p = Path(cache_dir) / (name + ".raw") if cache_dir else None
                if p is not None and p.exists() and p.stat().st_size == TEX_SIZE * TEX_SIZE * 3:
                    rgb = p.read_bytes()
                else:
                    rgb = bytes(materials.build(name, TEX_SIZE))
                    if p is not None:
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_bytes(rgb)
                built[name] = rgb
                done += 1
                log(f"  [{done:2d}] material {name}")
            entries.append((key, built[name], "tex"))
        else:
            if name not in built:
                built[name] = sky_faces(name, TEX_SIZE)
                done += 1
                log(f"  [{done:2d}] sky {name}")
            entries.append((key, built[name][face], "sky"))
    log(f"built {len(entries)} entries in {time.time() - t0:.1f}s")
    return entries


def write_pack(entries, out_path, log=print):
    """Encode every entry to DXT1 DDS and pack them into one SFF archive."""
    from texgen_lib import dds, sff
    blobs = []
    for key, rgb, _kind in entries:
        blobs.append((key, dds.encode_dxt1(rgb, TEX_SIZE, TEX_SIZE, mipmaps=True), 2883584))
    data = sff.build_sff(blobs, PACK_VERSION)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    log(f"wrote {out_path} ({len(data):,} bytes, {len(blobs)} entries)")
    return out_path


def write_previews(entries, prev_dir, log=print):
    """Write the contact sheet and the three mock-up images into prev_dir."""
    from texgen_lib import preview
    from texgen_lib.sky import Dome
    prev_dir = Path(prev_dir)
    prev_dir.mkdir(parents=True, exist_ok=True)
    tex = {}
    for key, rgb, kind in entries:
        if kind == "tex":
            # key -> short material name (for the preview library)
            for k, name in SHIPPED_KEYS.items():
                if k == key:
                    tex[name] = rgb
            for k, name in NEW_KEYS.items():
                if k == key:
                    tex[name] = rgb
    skies = {}
    sky_faces_map = {}
    for key, rgb, kind in entries:
        if kind == "sky":
            parts = key.split("\\")
            name, face = parts[1], parts[2]
            sky_faces_map.setdefault(name, {})[face] = rgb
    # Downscaled sky thumbnails for the contact sheet: the 'front' face of each sky.
    sky_thumbs = []
    for name in SKY_ORDER:
        faces = sky_faces_map.get(name, {})
        if "front.bmp" in faces:
            sky_thumbs.append((name, faces["front.bmp"]))
    log("  contact sheet")
    preview.contact_sheet(str(prev_dir / "texgen_contact_sheet.png"), tex, sky_thumbs, N=TEX_SIZE)
    dome = Dome("afternoon")
    log("  mockup wall corner")
    preview.mockup_wall_corner(str(prev_dir / "texgen_mockup_wall_corner.png"), tex, dome, N=TEX_SIZE)
    dome = Dome("morning")
    log("  mockup floor")
    preview.mockup_floor(str(prev_dir / "texgen_mockup_floor.png"), tex, dome, N=TEX_SIZE)
    for name in ("morning", "afternoon2"):
        if name in sky_faces_map:
            log(f"  mockup sky {name}")
            preview.mockup_sky(str(prev_dir / f"texgen_mockup_sky_{name}.png"), name, sky_faces_map[name], N=TEX_SIZE)
    log(f"previews written to {prev_dir}")


def install(entries, data_dir, log=print):
    """Build the pack and write it into <data_dir>/area/area_901.sff (beside area_900.sff)."""
    area_dir = Path(data_dir) / "area"
    area_dir.mkdir(parents=True, exist_ok=True)
    out = area_dir / PACK_NAME
    write_pack(entries, out, log)
    return out


def find_data_dir():
    """Guess the game data folder from the usual install layout."""
    for cand in (Path("bin/data"), Path("data"), Path("../bin/data")):
        if (cand / "area").is_dir():
            return cand
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Frontborne texture pack generator (code-made textures and skies)")
    ap.add_argument("--out", default=None, help="write the pack area_901.sff into this directory")
    ap.add_argument("--install", nargs="?", const="__auto__", default=None,
                    metavar="DATA_DIR", help="install into DATA_DIR/area/area_901.sff (default: bin/data)")
    ap.add_argument("--preview", default=None, metavar="DIR", help="also write the contact sheet and mock-ups to DIR")
    ap.add_argument("--only", default=None, metavar="NAME", help="build one material (inspection)")
    ap.add_argument("--png", default=None, metavar="DIR", help="with --only: write the raw texture as a PNG into DIR")
    ap.add_argument("--cache", default=None, metavar="DIR", help="keep raw RGB builds in DIR for quick rebuilds")
    ap.add_argument("--log", choices=("summary", "verbose"), default="verbose")
    args = ap.parse_args(argv)
    log = print if args.log == "verbose" else (lambda *a, **k: None)

    if args.only:
        from texgen_lib import materials
        if args.only not in materials.SPECS:
            ap.error(f"unknown material {args.only!r}; known: {', '.join(sorted(materials.SPECS))}")
            return 2
        log(f"building {args.only} ...")
        t0 = time.time()
        rgb = materials.build(args.only, TEX_SIZE)
        log(f"  {time.time() - t0:.1f}s")
        if args.png:
            from texgen_lib import png
            d = Path(args.png)
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{args.only}.png"
            n = png.write_png(p, TEX_SIZE, TEX_SIZE, rgb)
            log(f"wrote {p} ({n:,} bytes)")
        return 0

    if not args.out and args.install is None and not args.preview:
        ap.print_help()
        return 0

    cache = args.cache
    entries = build_entries(cache_dir=cache, log=log)

    if args.out:
        write_pack(entries, Path(args.out) / PACK_NAME, log)
    if args.install is not None:
        d = args.install
        if d == "__auto__":
            d = find_data_dir()
            if d is None:
                print("texgen: no data folder found (looked for bin/data/area); use --install PATH", file=sys.stderr)
                return 2
        install(entries, d, log)
    if args.preview:
        write_previews(entries, args.preview, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
