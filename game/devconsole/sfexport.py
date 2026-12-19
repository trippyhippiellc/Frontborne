#!/usr/bin/env python3
"""Frontborne Dev Console asset engine: Soldier Front data <-> editable mesh files.

One codebase for the console (app.py) and the Blender scripts (blender/).

  * .sff / .mrg archives (SFSDK data/sff.hpp, data/mrg.hpp)
  * .lma / .fxa / .fxm models (Shared/SF/Lma.hpp, Lma.cpp) -- read and write
  * OBJ + MTL + PNG export and import, glTF 2.0 (.gltf / .glb) export and import
  * sidecar JSON per exported asset (source, scale, bones, textures)
  * the dev registry (game/bin/dev_registry.json) and the dev data layer
    (game/bin/devdata/<pack>/x001.sff, mounted by the game with --dev)

The engine is split into small modules beside this file and re-exported here:
  sfcore.py     archives, images, LMA/FXA/FXM read/write, stats, OBJ/glTF writers
  sfgeo.py      OBJ/MTL/glTF export and OBJ/glTF import (raw -> LMA)
  sfdata.py     data folder index and texture lookup
  sfregistry.py dev registry, dev data layer, templates, weapon/character/prop import

Python 3.12 standard library only. No internet, no third-party modules.

Command line:
  py -3 sfexport.py info   <file.lma> [more...]
  py -3 sfexport.py obj    <file.lma> <out_dir> [--scale S] [--gltf]
  py -3 sfexport.py batch  <in_dir> <out_dir>
  py -3 sfexport.py browse <data_dir> [--kind K] [--filter TEXT]
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import struct
import sys
import time
import zlib
from pathlib import Path

VERSION = "10.0"

from sfcore import *  # noqa: F401,F403
from sfmodel import *  # noqa: F401,F403
from sfgeo import *  # noqa: F401,F403
from sfdata import *  # noqa: F401,F403
from sfregistry import *  # noqa: F401,F403


def _write_texture(index: DataIndex, tex_key: str, blob: bytes, out_dir: Path, sidecar_tex: list):
    stem = Path(tex_key).name.rsplit(".", 1)[0]
    try:
        mode, data, ext = image_to_png(blob)
    except Exception:
        # Unknown container (e.g. a JPEG variant): keep the bytes under their own extension.
        ext = ext_of(tex_key) or ".bin"
        mode, data = "copy", blob
    out_name = sanitise(stem) + ext
    (out_dir / out_name).write_bytes(data)
    sidecar_tex.append({"name": stem, "file": out_name, "source_key": tex_key, "source_size": len(blob), "decoded": mode == "png" and ext == ".png"})
    return out_name


def export_model_asset(index: DataIndex, key: str, out_dir, scale: float | None = None, gltf: bool = True,
                       textures: bool = True) -> dict:
    """Export one LMA/FXA/FXM file to OBJ+MTL(+PNG/glTF) with a sidecar JSON. Returns the sidecar dict."""
    key = norm_key(key)
    row = index.find(key)
    if not row:
        raise FormatError(f"{key}: no such file in {index.root}")
    blob = index.read_key(key)
    if blob is None:
        raise FormatError(f"{key}: could not read the archive payload")
    model = read_model_bytes(blob)
    stats = model_stats(model)
    pack = row["pack"]
    if scale is None:
        scale = default_export_scale(pack + "/" + key)
    name = sanitise(stem_of(key))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    tex_uris = {}
    tex_side = []
    if textures:
        for mi, mat in enumerate(model["materials"]):
            layer = mat["layers"][0] if mat.get("layers") else ""
            if not layer:
                continue
            found = index.resolve_texture(layer, key, pack)
            if not found:
                continue
            tex_key, tbytes = found
            fname = _write_texture(index, tex_key, tbytes, out, tex_side)
            tex_uris[mi] = fname

    obj_path, mtl_path = export_obj(model, out, name, scale)
    # Point MTL map_Kd at the actual exported texture file name (jpg stays jpg).
    by_stem = {t["name"].lower(): t["file"] for t in tex_side}
    try:
        mtl_text = mtl_path.read_text(encoding="utf-8")
        for mi, mat in enumerate(model["materials"]):
            layer = mat["layers"][0] if mat.get("layers") else ""
            stem = layer.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
            actual = by_stem.get(stem)
            if actual:
                old = f"map_Kd {sanitise(stem)}.png"
                mtl_text = mtl_text.replace(old, f"map_Kd {actual}")
        mtl_path.write_text(mtl_text, encoding="utf-8")
    except OSError:
        pass
    files = [obj_path.name, mtl_path.name] + [t["file"] for t in tex_side]
    gltf_files = []
    if gltf and stats["triangles"] > 0 and stats["vertices"] > 0:
        g1, g2 = export_gltf(model, out, name, scale, {k: v for k, v in tex_uris.items()})
        gltf_files = [g1.name, g2.name]
        files += gltf_files

    sidecar = {
        "format": "frontborne-asset/1", "console": VERSION,
        "name": name, "type": "weapon" if ("/bhw/" in "/" + key or pack == "weapon") else "character",
        "source": {"key": key, "name": row["name"], "pack": pack, "archive": Path(row["archive"]).name,
                   "file": Path(row["archive"]).name + ":" + row["name"], "bytes": len(blob), "magic": model["kind"]},
        "output": {"obj": obj_path.name, "mtl": mtl_path.name, "gltf": gltf_files[0] if gltf_files else None,
                   "glb": gltf_files[1] if len(gltf_files) > 1 else None, "textures": [t["file"] for t in tex_side]},
        "scale": {"export_scale": scale, "native_units": "source file units",
                  "game_cm_per_unit": WEAPON_CM_PER_UNIT if pack == "weapon" else FORCE_CM_PER_UNIT,
                  "obj_units": "metres (native units * export_scale)",
                  "import_note": "divide OBJ coordinates by export_scale to return to native units"},
        "blender": {"preset": "frontborne", "unit_system": "METRIC", "unit_scale": 1.0, "obj_units": "metres",
                    "up_axis": "Y", "forward_axis": "-Z", "triangulate": True,
                    "import_operator": "File > Import > Frontborne Asset (.obj/.gltf/.glb) after running devconsole/blender/fb_import.py",
                    "export_operator": "File > Export > Frontborne Asset (.obj + sidecar) after running devconsole/blender/fb_export.py",
                    "note": "In Blender: Scene Properties > Units > Unit Scale 1.0 (metres), Y up, -Z forward; keep the scale from this sidecar."},
        "stats": stats,
        "bones": model_bones(model),
        # Bind-pose rig for tools that rebuild the skeleton (blender/fb_import.py builds an
        # armature from it): model-space head position of every node, in native file units.
        "rig": {"units": "native file units", "bones": bone_rest(model)},
        "textures": [{"name": t["name"], "file": t["file"], "source_key": t["source_key"], "decoded": t["decoded"]} for t in tex_side],
        "materials": [{"name": mat["name"], "layers": mat.get("layers", [])} for mat in model["materials"]],
        "skin": skin_sidecar(model),
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (out / f"{name}.json").write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
    sidecar["_files"] = files + [f"{name}.json"]
    sidecar["_dir"] = str(out)
    sidecar["_obj"] = str(obj_path)
    return sidecar


def export_texture_asset(index: DataIndex, key: str, out_dir) -> dict:
    key = norm_key(key)
    row = index.find(key)
    if not row:
        raise FormatError(f"{key}: no such file")
    blob = index.read_key(key)
    if blob is None:
        raise FormatError(f"{key}: could not read payload")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = sanitise(stem_of(key))
    side = []
    _write_texture(index, key, blob, out, side)
    info = side[0]
    sidecar = {"format": "frontborne-asset/1", "console": VERSION, "name": name, "type": "texture",
               "source": {"key": key, "name": row["name"], "pack": row["pack"], "archive": Path(row["archive"]).name, "bytes": len(blob)},
               "output": {"file": info["file"]}, "textures": side,
               "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (out / f"{name}.json").write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
    sidecar["_files"] = [info["file"], f"{name}.json"]
    return sidecar


def export_sound_asset(index: DataIndex, key: str, out_dir) -> dict:
    key = norm_key(key)
    row = index.find(key)
    if not row:
        raise FormatError(f"{key}: no such file")
    blob = index.read_key(key)
    if blob is None:
        raise FormatError(f"{key}: could not read payload")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = sanitise(stem_of(key))
    fname = name + (ext_of(key) or ".bin")
    (out / fname).write_bytes(blob)
    sidecar = {"format": "frontborne-asset/1", "console": VERSION, "name": name, "type": "sound",
               "source": {"key": key, "name": row["name"], "pack": row["pack"], "archive": Path(row["archive"]).name, "bytes": len(blob)},
               "output": {"file": fname}, "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (out / f"{name}.json").write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
    sidecar["_files"] = [fname, f"{name}.json"]
    return sidecar


def export_map_asset(index: DataIndex, key: str, out_dir) -> dict:
    key = norm_key(key)
    row = index.find(key)
    if not row:
        raise FormatError(f"{key}: no such file")
    blob = index.read_key(key)
    if blob is None:
        raise FormatError(f"{key}: could not read payload")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = sanitise(stem_of(key))
    fname = name + ".map"
    (out / fname).write_bytes(blob)
    # The map's neighbouring keys (textures, scripts) listed in the sidecar for reference.
    neighbours = [r["key"] for r in index.by_pack.get("area", []) if folder_of(r["key"]) == folder_of(key) and r["key"] != key]
    sidecar = {"format": "frontborne-asset/1", "console": VERSION, "name": name, "type": "map",
               "source": {"key": key, "name": row["name"], "pack": row["pack"], "archive": Path(row["archive"]).name, "bytes": len(blob)},
               "output": {"file": fname}, "neighbour_files": len(neighbours),
               "neighbour_samples": neighbours[:40], "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (out / f"{name}.json").write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
    sidecar["_files"] = [fname, f"{name}.json"]
    return sidecar


def export_asset(index: DataIndex, key: str, out_dir, scale: float | None = None, gltf: bool = True) -> dict:
    key = norm_key(key)
    row = index.find(key)
    if not row:
        raise FormatError(f"{key}: no such file in the data folder")
    kind = index.entry_kind(row["pack"], key)
    if kind in ("weapon_model", "soldier_model", "animation"):
        return export_model_asset(index, key, out_dir, scale=scale, gltf=gltf)
    if kind == "texture":
        return export_texture_asset(index, key, out_dir)
    if kind == "sound":
        return export_sound_asset(index, key, out_dir)
    if kind == "map":
        return export_map_asset(index, key, out_dir)
    raise FormatError(f"{key}: {kind} files cannot be exported as meshes (data/text/texture/sound/map only)")


def _main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "info":
        for p in argv[2:]:
            try:
                m = read_model(p)
                s = model_stats(m)
                mats = ", ".join("%s->%s" % (x["name"], x["layers"][0] if x["layers"] else "-") for x in m["materials"])
                print(f"{p}: {s['kind']} nodes={s['nodes']} meshes={s['meshes']} submeshes={s['submeshes']} "
                      f"verts={s['vertices']} tris={s['triangles']} skinned={s['skinned']} animations={s['animations']}")
                if mats:
                    print(f"   materials: {mats}")
                if m["nodes"]:
                    print("   bones: " + ", ".join(n["name"] for n in m["nodes"][:12]) + (" ..." if len(m["nodes"]) > 12 else ""))
            except Exception as exc:
                print(f"{p}: ERROR {exc}")
        return 0
    if cmd == "obj":
        src, out = argv[2], argv[3]
        scale = 1.0
        if "--scale" in argv:
            scale = float(argv[argv.index("--scale") + 1])
        m = read_model(src)
        p, _mtl = export_obj(m, out, Path(src).stem, scale)
        s = model_stats(m)
        print(f"wrote {p} ({s['vertices']} verts, {s['triangles']} tris, scale {scale:g})")
        if "--gltf" in argv:
            g1, g2 = export_gltf(m, out, Path(src).stem, scale)
            print(f"wrote {g1} and {g2}")
        return 0
    if cmd == "batch":
        src_dir, out_dir = Path(argv[2]), Path(argv[3])
        ok = bad = 0
        for p in sorted(src_dir.rglob("*")):
            if p.suffix.lower() not in MODEL_EXTS or not p.is_file():
                continue
            try:
                m = read_model(p)
                rel = p.relative_to(src_dir).with_suffix("")
                export_obj(m, out_dir / rel.parent, rel.name)
                ok += 1
            except Exception as exc:
                bad += 1
                print(f"skip {p}: {exc}")
        print(f"exported {ok} files, {bad} skipped")
        return 0
    if cmd == "browse":
        index = DataIndex(argv[2])
        kind = argv[argv.index("--kind") + 1] if "--kind" in argv else "all"
        text = argv[argv.index("--filter") + 1] if "--filter" in argv else ""
        for r in index.browse(kind, text):
            print(f"{r['kind']:<13} {r['path']}  ({r['size']} bytes, {r['archive']})")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
