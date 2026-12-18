#!/usr/bin/env python3
"""Frontborne map generator: small readable JSON map sources -> real Soldier Front map files.

Reads a map source in game/maps/<name>.json (areas, ground, roads, hills, buildings, walls,
cover, water, trees/props, loot spots, spawn points) and writes the files the shipped client and
server loaders already understand, packed in one area archive:

  ground/sf_m_<id>/sf_m_<id>.map          level geometry (sectors, 40-byte vertices, per-material groups)
  ground/sf_m_<id>/sf_m_<id>.msf          texture table (texture paths + footstep sound ids)
  ground/sf_m_<id>/sf_m_<id>_c.cft        collision geometry (same space as the .map)
  ground/sf_m_<id>/sf_m_<id>.xml          world script: objective, spawns, bomb sites, labels
  world/sf_m_<id>.wld                     placed props (trees, containers, street lights), sky, sun

No engine rewrite: the files are the shipped LMA-era SF formats (see game/maps/README.md and
Shared/SF/Level.cpp).  Textures are the shipped ones (the .msf names them, nothing is embedded).

The code is in game/tools/mapgen_lib/:
  catalog.py            constants, shipped texture and prop catalogues, shared mesh helpers
  builder_terrain.py    MapBuilder base: terrain height, obstacle tests, box/slab primitives
  builder_structures.py terrain mesh, roads, piers, water, buildings, walls, cover
  builder_objects.py    props, prop scatter, spawn scatter
  formats.py            writers for .map/.msf/.cft/.wld/.xml and the .sff archive
  pipeline.py           build one map, verify against the data pack, self-check the bytes
  cli.py                command line

Usage:
  python mapgen.py --all                  generate every map in game/maps -> game/maps/out
  python mapgen.py --install <data_dir>   also copy area_900.sff into <data_dir>/area/ and the
                                          BR spawn/loot file + maps.json into <data_dir>/frontborne/
  python mapgen.py --verify-data <data>   check every texture and prop name against the data pack
  python mapgen.py --map game/maps/x.json --out DIR

Units: map sources are in metres (x east, z north, y up).  Soldier Front files are in "SF units"
of 0.5 cm, so 1 m = 200 SF units.  Engine space is cm = SF * 0.5.
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from mapgen_lib.cli import main

if __name__ == "__main__":
    sys.exit(main())
