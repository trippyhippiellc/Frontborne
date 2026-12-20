#!/usr/bin/env python3
"""Generates the six Frontborne weapon remakes: LMA model + 1024 x 1024 PNG atlas each.

  py -3 game/tools/gunremake/gen_remakes.py                 # all six into game/tools/gunremake/out/
  py -3 game/tools/gunremake/gen_remakes.py --only ak74     # one gun (comma separated ok)
  py -3 game/tools/gunremake/gen_remakes.py --out DIR
  py -3 game/tools/gunremake/gen_remakes.py --no-images     # (accepted, images are a separate script)

Outputs, per gun, in <out>/<id>/:
  sf_a_g_<id>.lma      game model: nodes SF_B_root / flame / cartridge, one mesh per part,
                       material "EMFX Default" with layer sf_a_g_<id>_hi
  sf_a_g_<id>_hi.png   1024 x 1024 opaque texture atlas (polymer, steel wear, wood, accent, decals)
  manifest.json        tri/vertex counts, per-part triangle counts, bounds, nodes, sockets, sizes

Standard library only; the LMA and PNG bytes are written through game/devconsole/sfcore.py, the
same code the Dev Console uses.  The generator writes nothing outside <out>.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE), str(HERE.parents[1] / "devconsole"), str(HERE.parents[1] / "tools" / "gunmodel")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfcore as sfc  # noqa: E402
from remake_lib import (BANDS, GUN_CM_PER_UNIT, MM_PER_UNIT, TEX, make_atlas, save_texture_png, to_lma,  # noqa: E402
                        write_lma_file)
from remake_guns import GUNS, GUNS_BY_ID, TRI_MAX, TRI_MIN, build_gun  # noqa: E402

OUT = HERE / "out"


def layer_of(meta):
    return f"sf_a_g_{meta['id']}_hi"


def build_one(gid, out_dir, write=True):
    """Build one gun, validate counts, write LMA + PNG + manifest; returns the manifest."""
    meta, mb, muzzle, eject, sight_y = build_gun(gid)
    lo, hi = mb.bounds()
    tris, verts = mb.tri_count(), sum(len(p["verts"]) for p in mb.parts.values())
    assert TRI_MIN <= tris <= TRI_MAX, f"{gid}: {tris} tris outside {TRI_MIN}-{TRI_MAX}"
    assert abs(muzzle[0] - hi[0]) < 1.0, f"{gid}: muzzle {muzzle[0]} is not the front of the mesh ({hi[0]})"
    assert abs(muzzle[1]) < 0.01 and abs(muzzle[2]) < 0.01, f"{gid}: muzzle is off the bore axis"
    assert abs((hi[0] - lo[0]) - meta["length_mm"]) < 6.0, \
        f"{gid}: {hi[0] - lo[0]:.1f} mm long, expected {meta['length_mm']}"
    assert abs(sight_y - meta["sight_y"]) < 0.05, f"{gid}: sight_y {sight_y} != {meta['sight_y']}"
    assert (hi[0] - lo[0]) > (hi[1] - lo[1]) and (hi[0] - lo[0]) > (hi[2] - lo[2]), \
        f"{gid}: length is not the largest dimension (orientation check)"
    assert muzzle[0] > 0.0 and eject[2] > 0.0, f"{gid}: muzzle must be +X and ejection port on +Z"
    part_tris = mb.part_tris()
    assert all(part_tris.get(p, 0) > 0 for p in meta["parts"]), f"{gid}: a listed part has no triangles"

    model = to_lma(mb, gid, muzzle, eject, layer=layer_of(meta))
    out = Path(out_dir) / gid
    out.mkdir(parents=True, exist_ok=True)
    lma_path = out / f"sf_a_g_{gid}.lma"
    blob = write_lma_file(model, lma_path)
    back = sfc.read_model_bytes(blob)
    stats = sfc.model_stats(back)
    assert stats["triangles"] == tris, f"{gid}: written LMA changed the triangle count"
    assert stats["nodes"] == 3 and stats["materials"] == 1, f"{gid}: unexpected node/material count"
    assert [n["name"] for n in back["nodes"]] == ["SF_B_root", "flame", "cartridge"]
    layers = [l for m in back["materials"] for l in m.get("layers", [])]
    assert layers == [layer_of(meta)], f"{gid}: material layer {layers}"
    assert stats["meshes"] == len([p for p in mb.order if mb.parts[p]["tris"]])

    atlas = make_atlas(meta["atlas"])
    png_path = out / f"{layer_of(meta)}.png"
    save_texture_png(png_path, atlas)

    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "gun": meta["name"], "id": gid, "code": meta["code"], "original_model_folder": f"bhw/sf_a_{meta['id']}",
        "format": "LMA (Shared/SF/Lma.cpp), gun mesh only, six parts as separate meshes on SF_B_root",
        "generator": "game/tools/gunremake/gen_remakes.py",
        "nodes": [n["name"] for n in back["nodes"]],
        "muzzle_node_mm": [round(c, 2) for c in muzzle], "eject_node_mm": [round(c, 2) for c in eject],
        "sight_y_mm": round(sight_y, 2),
        "facing": "+X (muzzle forward), +Y up, +Z right of shooter",
        "material_layer": layer_of(meta),
        "triangles": tris, "vertices": verts, "lma": stats,
        "parts": part_tris,
        "size_mm": [round(hi[i] - lo[i], 1) for i in range(3)],
        "size_cm_in_game": [round((hi[i] - lo[i]) * GUN_CM_PER_UNIT / MM_PER_UNIT, 1) for i in range(3)],
        "bounds_mm": {"min": [round(x, 1) for x in lo], "max": [round(x, 1) for x in hi]},
        "texture": {"atlas_px": TEX, "file": png_path.name, "format": "PNG opaque RGB",
                    "bands": {k: list(v[:4]) for k, v in BANDS.items()}},
        "files": {p.name: p.stat().st_size for p in (lma_path, png_path)},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"{meta['name']:<16} {tris:6d} tris  {verts:6d} verts  {manifest['size_mm'][0]:6.1f} x "
          f"{manifest['size_mm'][1]:5.1f} x {manifest['size_mm'][2]:4.1f} mm ({manifest['size_cm_in_game'][0]} cm "
          f"in game)  LMA {len(blob) / 1024:.0f} KiB  PNG {png_path.stat().st_size / 1024:.0f} KiB  meshes {stats['meshes']}")
    return manifest


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    only = ""
    if "--only" in argv:
        only = argv[argv.index("--only") + 1]
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT
    ids = [s for s in only.split(",") if s] if only else [g["id"] for g in GUNS]
    for gid in ids:
        if gid not in GUNS_BY_ID:
            raise SystemExit(f"unknown gun {gid!r}; choose from {', '.join(GUNS_BY_ID)}")
        build_one(gid, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
