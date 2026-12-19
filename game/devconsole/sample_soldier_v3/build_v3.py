#!/usr/bin/env python3
"""Builds the Frontborne soldier sample v3 and its three operator looks (LMA format).

One modern body on the same 51-bone 3ds Max biped skeleton as the shipped Delta soldier, so
every existing clip drives every look by bone name.  The looks swap gear and textures only:

    standard  plate carrier, high-cut helmet with rails, belt holster, long sleeves
    recon     boonie hat, light chest rig, assault pack, long sleeves
    heavy     full helmet with ballistic face shield, bulk plate carrier, pauldrons,
              armoured collar, groin plate, drop-leg thigh rig
    urban     dark navy/black camo, helmet with goggles, SWAT patch, rolled sleeves

Python 3.12 standard library only.  Run from anywhere:

    python3 build_v3.py [--look all|standard|recon|heavy|urban] [--tex-size N]
                        [--no-tex] [--no-export] [--force-tex]

Output folders: standard/ for the base soldier, operators/<look>/ for the three other
looks, shared_tex/ for the textures all looks share (face, skin, pads, boots).
Generated .lma / texture / export files are ignored by git; the scripts recreate them.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from v3_lib import HERE, core, sm, save_png

import v3_body as body
import v3_face_textures as ftx
import v3_gear_textures as gtx
import v3_textures as tx

SKELETON = HERE / "delta_skeleton.json"
V2_SKELETON = HERE.parent / "sample_soldier" / "delta_skeleton.json"
SHARED_DIR = HERE / "shared_tex"


def look_dir(look):
    return (HERE / "standard") if look == "standard" else (HERE / "operators" / look)


def _png_size(path: Path):
    try:
        b = path.read_bytes()[:24]
        if b[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(b[16:20], "big")
    except OSError:
        pass
    return 0


def _meta_path(folder: Path) -> Path:
    return folder / "_tex_meta.json"


def _load_meta(folder: Path) -> dict:
    try:
        return json.loads(_meta_path(folder).read_text(encoding="utf-8"))
    except Exception:
        return {}


def texture_plan(look, tex_size):
    """(folder, stem, painter callable) for every texture the look needs."""
    cfg = body.LOOKS[look]
    pal = tx.PALETTES[look]
    p = cfg["prefix"]
    seed = cfg["seed"]
    size = tex_size
    small = 512 if tex_size >= 1024 else tex_size
    gear = tx.GEAR_PAL
    plan = [
        (SHARED_DIR, "fb_v3_face", size, lambda s: ftx.tex_face(s, pal)),
        (SHARED_DIR, "fb_v3_skin", small, lambda s: ftx.tex_skin(s, pal)),
        (SHARED_DIR, "fb_v3_pads", size, lambda s: gtx.tex_pads(s, gear)),
        (SHARED_DIR, "fb_v3_boots", size, lambda s: gtx.tex_boots(s, gear)),
        (look_dir(look), p + "_camo", size, lambda s: tx.tex_camo(s, pal, seed + 1)),
        (look_dir(look), p + "_camo_dirty", size, lambda s: tx.tex_camo(s, pal, seed + 1, dirty=True)),
        (look_dir(look), p + "_vest", size, lambda s: tx.tex_vest(s, pal, look, seed + 5)),
        (look_dir(look), p + "_helmet", size,
         lambda s: tx.tex_camo(s, pal, seed + 9, scuff=0.0 if cfg["hat"] else 0.35, tint=pal["helm_tint"])),
    ]
    if cfg["face_shield"]:
        plan.append((look_dir(look), p + "_visor", small, lambda s: gtx.tex_visor(s, pal, seed + 3)))
    return plan


def build_textures(look, tex_size, force=False):
    meta_cache = {}
    made = []
    for folder, stem, size, painter in texture_plan(look, tex_size):
        folder.mkdir(parents=True, exist_ok=True)
        meta = meta_cache.setdefault(folder, _load_meta(folder))
        path = folder / f"{stem}.png"
        if not force and path.is_file() and meta.get(stem) == size and _png_size(path) == size:
            continue
        t0 = time.time()
        rgba = painter(size)
        save_png(path, size, size, rgba)
        meta[stem] = size
        _meta_path(folder).write_text(json.dumps(meta, indent=1, sort_keys=True), encoding="utf-8")
        made.append(stem)
        print(f"  texture {stem}.png {size}x{size}  ({time.time() - t0:.1f} s)", flush=True)
    return made


def build_look(look, tex_size=1024, do_tex=True, do_export=True, force_tex=False):
    cfg = body.LOOKS[look]
    skel_path = SKELETON if SKELETON.is_file() else V2_SKELETON
    nodes = json.loads(skel_path.read_text(encoding="utf-8"))["nodes"]
    out = look_dir(look)
    out.mkdir(parents=True, exist_ok=True)
    model_name = cfg["model"]

    t0 = time.time()
    b = body.build(nodes, look)
    mesh_node_name = model_name
    node_index = len(nodes)
    all_nodes = [dict(n) for n in nodes] + [{"name": mesh_node_name, "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)}]
    mesh = b.finish(node_index)
    materials = body.materials_for(look)
    model = {
        "kind": "LMA", "nodes": all_nodes,
        "materials": [{"name": name, "layers": [layer] if layer else []} for name, layer in materials],
        "meshes": [mesh], "motion": [],
    }
    blob = sm.write_model(model)
    (out / f"{model_name}.lma").write_bytes(blob)
    back = core.read_model_bytes(blob)
    stats = core.model_stats(back)

    # skin sanity: 1..4 influences per original vertex, weights sum to 1
    infl = [len(row) for row in mesh["skin"]]
    wsum_bad = sum(1 for row in mesh["skin"] if abs(sum(w for _b, w in row) - 1.0) > 1e-4)
    bone_idx = sorted({bi for row in mesh["skin"] for bi, _w in row})
    skin_check = {"vertices": len(mesh["skin"]), "max_influences": max(infl) if infl else 0,
                  "min_influences": min(infl) if infl else 0, "weight_sum_errors": wsum_bad,
                  "max_bone_index": max(bone_idx) if bone_idx else -1}

    print(f"[{look}] {model_name}.lma: {len(blob)} bytes, {stats['vertices']} vertices, {stats['triangles']} triangles, "
          f"{stats['nodes']} nodes, {stats['materials']} materials, {stats['submeshes']} submeshes "
          f"({time.time() - t0:.1f} s geom)", flush=True)
    for part, tris in sorted(b.part_tris.items(), key=lambda kv: -kv[1]):
        print(f"  {part:<14s} {tris:5d} tris", flush=True)

    if do_tex:
        built = build_textures(look, tex_size, force=force_tex)
        if built:
            print(f"  built {len(built)} textures", flush=True)

    tex_files = [p.stem + ".png" for f, stem, _s, _fn in texture_plan(look, tex_size) for p in [f / f"{stem}.png"]]
    doc = {
        "name": model_name, "look": look, "title": cfg["title"], "format": "LMA",
        "bytes": len(blob), "stats": stats,
        "triangles_by_part": dict(sorted(b.part_tris.items(), key=lambda kv: -kv[1])),
        "materials": [{"index": i, "name": n, "layer": l, "texture": (f"{l}.png" if l else None)} for i, (n, l) in enumerate(materials)],
        "bones": [n["name"] for n in all_nodes],
        "mesh_node": mesh_node_name,
        "original_vertices": mesh["original_vertices"],
        "skin_check": skin_check,
        "textures": tex_files,
        "notes": "Sample only. Same 51-bone skeleton as sf_c_deltaforce_bone.lma; not used in-game by default.",
    }
    (out / f"{model_name}.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")

    if do_export:
        import sfgeo
        exp = out / "export"
        scale = core.FORCE_CM_PER_UNIT / 100.0
        sfgeo.export_obj(back, exp, model_name, scale)
        uris = {i: f"{l}.png" for i, (n, l) in enumerate(materials) if l}
        sfgeo.export_gltf(back, exp, model_name, scale, uris)
        for f, stem, _s, _fn in texture_plan(look, tex_size):
            src = f / f"{stem}.png"
            if src.is_file():
                (exp / f"{stem}.png").write_bytes(src.read_bytes())

    manifest = {
        "name": model_name,
        "look": look,
        "title": cfg["title"],
        "format": "LMA",
        "sample_only": True,
        "not_in_game": True,
        "stats": {
            "triangles": stats["triangles"], "vertices": stats["vertices"], "nodes": stats["nodes"],
            "bones": 51, "materials": stats["materials"], "submeshes": stats["submeshes"], "file_bytes": len(blob),
            "original_vertices": mesh["original_vertices"],
        },
        "skin": skin_check,
        "triangles_by_part": doc["triangles_by_part"],
        "skeleton": {"source": "sf_c_delta/sf_c_deltaforce_bone.lma", "bones": 51,
                   "file": "sample_soldier_v3/delta_skeleton.json", "names_match_delta": True},
        "gear": {k: cfg[k] for k in ("hat", "face_shield", "goggles", "pauldrons", "vest", "sleeves")},
        "materials": doc["materials"],
        "textures": tex_files,
        "previews": [],
        "generated_files": [f"./{model_name}.lma", f"./{model_name}.json", "./_camo*.png", "./export/*"],
        "regenerate": [
            "py -3 game/devconsole/sample_soldier_v3/build_v3.py --look " + ("all" if look == "standard" else look),
            "py -3 game/devconsole/sample_soldier_v3/render_previews_v3.py --look " + look,
        ],
        "not_verified": ["loaded in Frontborne.exe (no Windows/MSVC in the generator workspace)"],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


def write_root_manifest():
    looks = {}
    for look in body.LOOK_ORDER:
        p = look_dir(look) / "manifest.json"
        if p.is_file():
            m = json.loads(p.read_text(encoding="utf-8"))
            want = ("front", "three_quarter", "head") if look == "standard" else ("front", "three_quarter")
            prev = [f"preview/{look}_{v}.png" for v in want if (HERE / "preview" / f"{look}_{v}.png").is_file()]
            looks[look] = {
                "title": m["title"], "model": m["name"], "triangles": m["stats"]["triangles"],
                "vertices": m["stats"]["vertices"], "file_bytes": m["stats"]["file_bytes"],
                "manifest": str(p.relative_to(HERE)).replace("\\", "/"),
                "previews": prev,
            }
    doc = {
        "name": "frontborne_soldier_v3",
        "description": "Modern soldier sample v3 and three operator looks on the same 51-bone Delta biped. Samples only; nothing is wired into the game.",
        "sample_only": True, "not_in_game": True,
        "looks": looks,
        "shared_textures": ["shared_tex/fb_v3_face.png", "shared_tex/fb_v3_skin.png",
                            "shared_tex/fb_v3_pads.png", "shared_tex/fb_v3_boots.png"],
        "regenerate": [
            "py -3 game/devconsole/sample_soldier_v3/build_v3.py",
            "py -3 game/devconsole/sample_soldier_v3/render_previews_v3.py",
        ],
    }
    (HERE / "manifest.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    look = "all"
    if "--look" in argv:
        look = argv[argv.index("--look") + 1]
    tex_size = 1024
    if "--tex-size" in argv:
        tex_size = int(argv[argv.index("--tex-size") + 1])
    do_tex = "--no-tex" not in argv
    do_export = "--no-export" not in argv
    force_tex = "--force-tex" in argv
    looks = list(body.LOOK_ORDER) if look == "all" else [look]
    for lk in looks:
        build_look(lk, tex_size=tex_size, do_tex=do_tex, do_export=do_export, force_tex=force_tex)
    write_root_manifest()
    return 0


if __name__ == "__main__":
    sys.exit(main())
