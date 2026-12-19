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
import json
import struct
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from mapgen_lib.catalog import MATERIALS          # shipped texture paths (single source of truth)
from mapgen_lib.formats import build_sff, read_sff

from texgen_lib import materials, sky
from texgen_lib.dds import make_dds
from texgen_lib import png as tgpng

ARCHIVE_NAME = "area_901.sff"
SIZE = 512
EXTRA_SURFACES = ("snow", "ice", "sandbag", "camo_fabric")


# ── What goes in the archive ─────────────────────────────────────────────────────────────────
def texture_entries():
    """(archive key, material name) for every surface the pack replaces or adds."""
    out = []
    seen = set()
    for name, (path, _sound, _tile) in MATERIALS.items():
        if name == "water":
            continue                      # water is the shipped animated/liquid texture, leave it
        if name not in materials.SPECS:
            continue
        key = path.lower()
        if key in seen:
            continue                      # two catalogue names share one shipped path (soil, floor_desert)
        seen.add(key)
        out.append((path, name))
    for name in EXTRA_SURFACES:
        out.append((r"Texture\Frontborne" + "\\" + name + ".dds", name))
    return out


def sky_entries():
    out = []
    for name in sky.SKY_ORDER:
        for face in sky.SKY_FACES:
            out.append((f"sky\\{name}\\{face}", (name, face)))
    return out


# ── Generation ───────────────────────────────────────────────────────────────────────────────
def generate(say=print, make_sky=True, make_surface=True, cache=None):
    """Build every surface (name -> RGB bytes) and every sky face (name -> {face: RGB}).
    `cache` is a folder for the raw RGB of each one (a development speed-up, not needed)."""
    t0 = time.time()
    cache = Path(cache) if cache else None
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    textures = {}
    if make_surface:
        for i, name in enumerate(materials.SHEET_ORDER, 1):
            t = time.time()
            cf = cache / f"{name}.raw" if cache else None
            if cf and cf.exists():
                textures[name] = cf.read_bytes()
            else:
                textures[name] = materials.build(name, SIZE)
                if cf:
                    cf.write_bytes(textures[name])
            say(f"  [{i:2d}/{len(materials.SHEET_ORDER)}] {name:<16} {time.time() - t:5.1f}s")
    skies = {}
    if make_sky:
        for name in sky.SKY_ORDER:
            t = time.time()
            faces = {}
            for face in sky.SKY_FACES:
                cf = cache / f"sky_{name}_{face.split('.')[0]}.raw" if cache else None
                if cf and cf.exists():
                    faces[face] = cf.read_bytes()
                else:
                    faces[face] = None
            if any(v is None for v in faces.values()):
                faces = sky.sky_faces(name, SIZE)
                if cache:
                    for face, blob in faces.items():
                        (cache / f"sky_{name}_{face.split('.')[0]}.raw").write_bytes(blob)
            skies[name] = faces
            say(f"  [sky] {name:<14} {time.time() - t:5.1f}s")
    say(f"generated in {time.time() - t0:.1f}s")
    return textures, skies


def pack_bytes(textures, skies, say=print):
    """All archive entries as (name, DDS bytes), in a stable order."""
    entries = []
    for key, name in texture_entries():
        if name not in textures:
            continue
        entries.append((key, make_dds(textures[name], SIZE, SIZE, mips=True)))
    for key, (sname, face) in sky_entries():
        if sname not in skies:
            continue
        entries.append((key, make_dds(skies[sname][face], SIZE, SIZE, mips=True)))
    return entries


def write_pack(out_dir, textures, skies, say=print):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = pack_bytes(textures, skies, say)
    blob = build_sff(entries)
    back = read_sff(blob)
    assert len(back) == len(entries), "archive round trip mismatch"
    path = out_dir / ARCHIVE_NAME
    path.write_bytes(blob)
    say(f"wrote {path} ({len(blob)} bytes, {len(entries)} entries)")
    return path


def install_texture_pack(data_dir, say=print, make_preview=None):
    """Build the pack and install it as <data_dir>/area/area_901.sff.  Nothing else is touched."""
    data = Path(data_dir)
    if not (data / "area").is_dir():
        raise SystemExit(f"{data} is not a Soldier Front data folder (no area/ folder)")
    textures, skies = generate(say)
    path = write_pack(data / "area", textures, skies, say)
    say(f"installed {path} beside the shipped archives (delete this one file to undo)")
    if make_preview:
        write_previews(make_preview, textures, skies, say)
    return path


# ── Previews ─────────────────────────────────────────────────────────────────────────────────
def write_previews(preview_dir, textures, skies, say=print):
    from texgen_lib import preview as pv
    preview_dir = Path(preview_dir)
    preview_dir.mkdir(parents=True, exist_ok=True)
    say("writing previews ...")
    thumbs = [(name, skies[name]["front.bmp"]) for name in sky.SKY_ORDER if name in skies]
    p = preview_dir / "texgen_contact_sheet.png"
    n = pv.contact_sheet(str(p), textures, thumbs, SIZE)
    say(f"  {p.name}: {n} bytes")
    if "morning" in skies:
        dome = sky.Dome("morning")
        p = preview_dir / "texgen_mockup_wall_corner.png"
        n = pv.mockup_wall_corner(str(p), textures, dome, SIZE)
        say(f"  {p.name}: {n} bytes")
    if "morning" in skies:
        dome = sky.Dome("morning")
        p = preview_dir / "texgen_mockup_floor.png"
        n = pv.mockup_floor(str(p), textures, dome, SIZE)
        say(f"  {p.name}: {n} bytes")
    if "afternoon2" in skies:
        p = preview_dir / "texgen_mockup_sky.png"
        n = pv.mockup_sky(str(p), "afternoon2", skies["afternoon2"], SIZE)
        say(f"  {p.name}: {n} bytes")


# ── CLI ──────────────────────────────────────────────────────────────────────────────────────
def main(argv=None):
    here = Path(__file__).resolve().parent
    game = here.parent
    ap = argparse.ArgumentParser(description="Frontborne procedural texture pack generator")
    ap.add_argument("--out", default="", help="folder for area_901.sff (default game/maps/out)")
    ap.add_argument("--install", default="", help="data folder to install into (e.g. game/bin/data)")
    ap.add_argument("--preview", default="", help="folder for the contact sheet and mock-up PNGs")
    ap.add_argument("--only", default="", help="build one material only (with --png)")
    ap.add_argument("--png", default="", help="folder for a single texture PNG (with --only)")
    ap.add_argument("--cache", default="", help="folder for raw RGB cache files (development speed-up)")
    args = ap.parse_args(argv)
    if args.only:
        if args.only not in materials.SPECS:
            ap.error(f"unknown texture {args.only}; choose from: {', '.join(materials.SHEET_ORDER)}")
        t = time.time()
        rgb = materials.build(args.only, SIZE)
        print(f"built {args.only} in {time.time() - t:.1f}s")
        if args.png:
            out = Path(args.png)
            out.mkdir(parents=True, exist_ok=True)
            p = out / f"{args.only}.png"
            n = tgpng.write_png(str(p), SIZE, SIZE, rgb)
            print(f"wrote {p} ({n} bytes)")
        return 0
    if args.install:
        data = Path(args.install)
        if not data.is_absolute() and not data.exists():
            # a relative path such as bin\data is relative to the game folder
            cand = game.parent / data
            if cand.exists() or (cand / "area").is_dir():
                data = cand
        install_texture_pack(data, make_preview=args.preview or None)
        return 0
    textures, skies = generate(cache=args.cache or None)
    out = Path(args.out) if args.out else game / "maps" / "out"
    write_pack(out, textures, skies)
    if args.preview:
        write_previews(args.preview, textures, skies)
    return 0


if __name__ == "__main__":
    sys.exit(main())
