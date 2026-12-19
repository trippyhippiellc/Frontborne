#!/usr/bin/env python3
"""Installs the four Frontborne soldier look v3 bodies as selectable operator skins.

  py -3 game/tools/soldiermodel/install_soldiers.py --data C:\\path\\to\\play-soldier-front\\data
        [--samples game/devconsole/sample_soldier_v3] [--full-colour] [--check]

What it does (no --dev flag, no C++ edit needed for the models):
  1. runs devconsole/sample_soldier_v3/build_v3.py for any missing v3 look (manifest, .lma or texture),
  2. copies the template force's rig (`delta`'s *_bone file) and its gear accessories (sf_o_*,
     with their _point files and textures) from the shipped force archives, so every worn gear
     item still mounts on the same 51 bone names,
  3. writes ONE new archive, <data>/force/force_900.sff, with one character folder per look:
       sf_c_v3standard/  sf_c_v3standard_bone.lma + sf_c_v3standard_body.lma + look textures
       sf_c_v3recon/     ...
       sf_c_v3heavy/     ...
       sf_c_v3urban/     ...
     and the textures all looks share (fb_v3_face, fb_v3_skin, fb_v3_pads, fb_v3_boots) once
     at the archive root, where sf::Materials finds them by name,
  4. reads the archive back and prints the file count and size.

force_900.sff has a higher number than every shipped force archive, so the game reads it first
(Shared/SF/Data.cpp sorts .sff archives by number, highest first) and finds four new character
folders. No shipped file is changed. Run it again any time: the bytes are deterministic, so a
second run writes the same archive (it skips the write when equal). The 1024 x 1024 textures are
re-saved as 256-colour palette PNGs (the same size, about 4x smaller; cached beside the source
PNG as <stem>.p256.png) so the archive stays under 20 MB; --full-colour keeps the original RGBA
PNGs (about 30 MB). Delete force_900.sff to remove the looks.

The looks are operator looks LOOK07..LOOK10 (Shared/Game/Cosmetics.hpp, game/service/
catalog_cosmetics.py); see game/docs/SOLDIERS.md.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]              # game/
DEV = GAME / "devconsole"
SOLDIER = DEV / "sample_soldier_v3"
for p in (str(HERE), str(DEV)):
    if p not in sys.path:
        sys.path.insert(0, p)

import sfregistry as sr  # noqa: E402
from sfregistry import (DataIndex, MODEL_EXTS, build_archive, ext_of, folder_of, leaf_of, model_textures,  # noqa: E402
                        norm_key, read_archive_all, read_model_bytes, write_lma)

ARCHIVE_DIR = "force"
ARCHIVE_NAME = "force_900.sff"
TEMPLATE_FORCE = "delta"
SHARED_NAMES = ("fb_v3_face.png", "fb_v3_skin.png", "fb_v3_pads.png", "fb_v3_boots.png")
PALETTE_COLOURS = 256

# key: build_v3.py --look value; folder: the character folder in force_900.sff; model: look model id
# in Shared/Game/Cosmetics.hpp (looking up "sf_c_<model>" in the force archive).
LOOKS = [
    {"key": "standard", "model": "v3standard", "sample": "frontborne_soldier_v3", "title": "Standard V3", "look_code": "LOOK07"},
    {"key": "recon", "model": "v3recon", "sample": "frontborne_recon_v3", "title": "Recon V3", "look_code": "LOOK08"},
    {"key": "heavy", "model": "v3heavy", "sample": "frontborne_heavy_v3", "title": "Heavy V3", "look_code": "LOOK09"},
    {"key": "urban", "model": "v3urban", "sample": "frontborne_urban_v3", "title": "Urban V3", "look_code": "LOOK10"},
]


def archive_path(data_dir) -> Path:
    index = DataIndex(data_dir)
    return index.root / ARCHIVE_DIR / ARCHIVE_NAME


def model_file(meta: dict) -> str:
    return f"{meta['sample']}.lma"


def look_dir(meta: dict) -> Path:
    return (SOLDIER / "standard") if meta["key"] == "standard" else (SOLDIER / "operators" / meta["key"])


def skeleton_names() -> list[str]:
    import json
    doc = json.loads((SOLDIER / "delta_skeleton.json").read_text(encoding="utf-8"))
    return [n["name"] for n in doc["nodes"]]


def build_look(meta: dict) -> None:
    """Runs the sample generator for one look (writes its manifest, .lma and textures)."""
    builder = SOLDIER / "build_v3.py"
    if not builder.is_file():
        raise SystemExit(f"install_soldiers: missing {builder} (needed to build the v3 looks)")
    print(f"sample files for {meta['key']} missing, running build_v3.py ...")
    res = subprocess.run([sys.executable, str(builder), "--look", meta["key"], "--no-export"],
                         cwd=str(SOLDIER))
    if res.returncode != 0:
        raise SystemExit(f"install_soldiers: build_v3.py --look {meta['key']} failed")


def ensure_samples(meta: dict) -> None:
    """Builds the look with build_v3.py when its manifest, .lma or a texture is missing."""
    folder = look_dir(meta)
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        # The standard look folder (including its manifest) is generated only; on a clean
        # checkout build_v3.py must run once before the manifest can list its textures.
        build_look(meta)
        if not manifest.is_file():
            raise SystemExit(f"install_soldiers: missing {manifest}")
    import json
    names = json.loads(manifest.read_text(encoding="utf-8")).get("textures", [])
    need = [folder / model_file(meta)] + [SOLDIER / "shared_tex" / n for n in names if n in SHARED_NAMES] + \
           [folder / n for n in names if n not in SHARED_NAMES]
    if all(p.is_file() for p in need):
        return
    build_look(meta)
    missing = [str(p) for p in need if not p.is_file()]
    if missing:
        raise SystemExit("install_soldiers: build_v3.py did not write: " + ", ".join(missing))


def pack_png(src: Path, full_colour: bool) -> bytes:
    """The PNG bytes to store: the original RGBA PNG, or a 256-colour palette PNG (cached)."""
    raw = src.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"install_soldiers: {src} is not a PNG")
    if full_colour:
        return raw
    cache = src.with_name(src.stem + ".p256.png")
    if cache.is_file() and cache.stat().st_mtime_ns >= src.stat().st_mtime_ns:
        return cache.read_bytes()
    if str(SOLDIER) not in sys.path:
        sys.path.insert(0, str(SOLDIER))
    import sfrender
    import v3_lib
    w, h, rgba = sfrender.decode_png(raw)
    idx, pal = v3_lib.quantize_rgba(w, h, rgba, PALETTE_COLOURS)
    blob = v3_lib._encode_palette_png(w, h, idx, pal)
    cache.write_bytes(blob)
    return blob


def template_parts(index: DataIndex, template: str) -> dict:
    """The template force's bone file, accessories (sf_o_*) and their textures, read from data."""
    sets = {s["id"]: s for s in sr.force_sets(index)}
    tmpl = sets.get(template)
    if tmpl is None:
        raise SystemExit(f"install_soldiers: template force {template!r} not found in {index.root}\\force "
                         f"(need the shipped {template} character folder)")
    if not tmpl.get("bone"):
        raise SystemExit(f"install_soldiers: template force {template!r} has no *_bone file in {index.root}\\force")
    bone = index.read_key(tmpl["bone"])
    if bone is None:
        raise SystemExit(f"install_soldiers: template rig {tmpl['bone']} is unreadable")
    folder = tmpl["folder"]
    acc_prefix = f"sf_o_{tmpl['id']}_"
    accessories: list[tuple[str, bytes]] = []
    acc_textures: dict[str, bytes] = {}
    seen_tex: set[str] = set()
    for row in sorted(index.by_pack.get("force", []), key=lambda r: r["key"]):
        key = row["key"]
        leaf = leaf_of(key)
        if folder_of(key) != folder or not leaf.startswith(acc_prefix):
            continue
        if ext_of(key) not in MODEL_EXTS:
            continue   # textures of the accessories are found through their materials' layers
        blob = index.read_key(key)
        if blob is None:
            continue
        accessories.append((leaf, blob))
        if leaf.endswith("_point" + ext_of(key)):
            continue
        try:
            model = read_model_bytes(blob)
        except Exception:  # noqa: BLE001 - an accessory we cannot parse is still copied as is
            continue
        for tex in model_textures(model):
            tl = leaf_of(tex).lower()
            if tl in seen_tex:
                continue
            seen_tex.add(tl)
            found = index.resolve_texture(tex, key, "force")
            if found:
                acc_textures[leaf_of(found[0])] = found[1]
    return {"bone_key": tmpl["bone"], "bone_ext": ext_of(tmpl["bone"]), "bone": bone,
            "accessories": accessories, "textures": acc_textures}


def look_entries(index: DataIndex, tmpl: dict, meta: dict, full_colour: bool, root_tex: dict) -> list[tuple[str, bytes]]:
    """One look's archive entries, in a fixed order, for <data>/force/force_900.sff."""
    import json
    folder = f"sf_c_{meta['model']}"
    src = look_dir(meta)
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    entries: list[tuple[str, bytes]] = []
    entries.append((f"{folder}/{folder}_bone{tmpl['bone_ext']}", tmpl["bone"]))
    # The single full-body piece: name its mesh node `<folder>_body`, the piece name load_force
    # looks up as the body's outfit (the mesh node is not a bone; geometry and skin are unchanged).
    body = read_model_bytes((src / model_file(meta)).read_bytes())
    for mesh in body.get("meshes", []):
        if 0 <= mesh.get("node", -1) < len(body["nodes"]):
            body["nodes"][mesh["node"]]["name"] = f"{folder}_body"
    entries.append((f"{folder}/{folder}_body.lma", write_lma(body)))
    own_seen = {f"{folder}_bone{tmpl['bone_ext']}".lower(), f"{folder}_body.lma".lower()}
    for name in manifest.get("textures", []):
        if name in SHARED_NAMES:
            if name not in root_tex:
                p = SOLDIER / "shared_tex" / name
                if not p.is_file():
                    raise SystemExit(f"install_soldiers: missing texture {p}")
                root_tex[name] = pack_png(p, full_colour)
            continue
        p = src / name
        if not p.is_file():
            raise SystemExit(f"install_soldiers: missing texture {p}")
        if name.lower() in own_seen:
            continue
        own_seen.add(name.lower())
        entries.append((f"{folder}/{name}", pack_png(p, full_colour)))
    for leaf, blob in tmpl["accessories"]:
        if leaf.lower() in own_seen:
            continue
        own_seen.add(leaf.lower())
        entries.append((f"{folder}/{leaf}", blob))
    for leaf, blob in sorted(tmpl["textures"].items(), key=lambda kv: kv[0].lower()):
        if leaf.lower() in own_seen:
            continue
        own_seen.add(leaf.lower())
        if leaf not in root_tex:
            root_tex[leaf] = blob
    return entries


def install(data_dir, samples_dir=None, full_colour: bool = False) -> dict:
    global SOLDIER
    if samples_dir:
        SOLDIER = Path(samples_dir)
    index = DataIndex(data_dir)
    if not (SOLDIER / "delta_skeleton.json").is_file():
        raise SystemExit(f"install_soldiers: missing sample folder {SOLDIER} (expected delta_skeleton.json)")
    tmpl = template_parts(index, TEMPLATE_FORCE)
    root_tex: dict[str, bytes] = {}
    all_entries: list[tuple[str, bytes]] = []
    per_look: dict[str, dict] = {}
    for meta in LOOKS:
        ensure_samples(meta)
        entries = look_entries(index, tmpl, meta, full_colour, root_tex)
        all_entries += entries
        per_look[meta["look_code"]] = {"folder": f"sf_c_{meta['model']}", "title": meta["title"],
                                       "files": [k for k, _ in entries], "bytes": sum(len(b) for _, b in entries)}
    for name in sorted(root_tex):
        all_entries.append((name, root_tex[name]))

    keys = [k.lower() for k, _ in all_entries]
    if len(keys) != len(set(keys)):
        raise SystemExit("install_soldiers: duplicate archive entry name")
    blob = build_archive(all_entries)
    out = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    wrote = True
    if out.is_file() and out.read_bytes() == blob:
        wrote = False
    else:
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_bytes(blob)
        tmp.replace(out)
    back = read_archive_all(out)
    if len(back) != len(all_entries):
        raise SystemExit(f"install_soldiers: archive read-back mismatch ({len(back)} != {len(all_entries)})")
    for code, info in per_look.items():
        info["textures"] = len(root_tex)
    return {"archive": str(out), "bytes": len(blob), "files": len(all_entries), "wrote": wrote,
            "looks": per_look, "root_textures": sorted(root_tex)}


def check(data_dir) -> tuple[bool, list[str]]:
    """Checks an installed archive without rewriting it."""
    index = DataIndex(data_dir)
    out = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    problems: list[str] = []
    if not out.is_file():
        return False, [f"missing archive {out}"]
    rows = dict((norm_key(k).lower(), b) for k, b in read_archive_all(out))
    sets = {s["id"]: s for s in sr.force_sets(index)}
    bone_names = skeleton_names()
    for meta in LOOKS:
        model = meta["model"]
        folder = f"sf_c_{model}".lower()
        s = sets.get(model)
        if s is None:
            problems.append(f"{model}: character folder {folder} not found by DataIndex/force_sets")
            continue
        if not s.get("bone"):
            problems.append(f"{model}: missing {folder}_bone rig file")
        body = next((p for p in s["pieces"] if p["name"] == "body"), None)
        if body is None:
            problems.append(f"{model}: missing {folder}_body.lma")
            continue
        blob = rows.get(body["key"].lower())
        try:
            m = read_model_bytes(blob)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{model}: body LMA does not parse: {e}")
            continue
        # The 51-bone Delta rig: every bone name the shipped delta skeleton has must be a node.
        nodes = [n["name"] for n in m.get("nodes", [])]
        missing_bones = [b for b in bone_names if b not in nodes]
        if missing_bones:
            problems.append(f"{model}: body LMA lacks rig bones: {', '.join(missing_bones[:5])}")
        if not m.get("meshes"):
            problems.append(f"{model}: body LMA has no mesh")
        layers = [x for mat in m.get("materials", []) for x in mat.get("layers", []) if x]
        for layer in layers:
            found = index.resolve_texture(layer, body["key"], "force")
            if not found:
                problems.append(f"{model}: material layer {layer!r} has no texture in the force pack")
            elif not found[1].startswith(b"\x89PNG\r\n\x1a\n"):
                problems.append(f"{model}: texture {found[0]} is not a PNG")
    for name in SHARED_NAMES:
        blob = index.read_key(name)
        if not blob or not blob.startswith(b"\x89PNG\r\n\x1a\n"):
            problems.append(f"missing shared texture {name} in the force pack")
    return not problems, problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install the four soldier look v3 bodies into <data>/force/force_900.sff")
    ap.add_argument("--data", required=True, help="game data folder (or game/bin, game root or play-soldier-front)")
    ap.add_argument("--samples", default="", help="sample_soldier_v3 folder (default: game/devconsole/sample_soldier_v3)")
    ap.add_argument("--full-colour", action="store_true", help="keep the RGBA PNGs (~30 MB) instead of 256-colour palette PNGs (~12 MB)")
    ap.add_argument("--check", action="store_true", help="check the installed archive, do not write")
    args = ap.parse_args(argv)
    if args.check:
        ok, problems = check(args.data)
        if ok:
            print(f"OK: all four soldier v3 looks present in {archive_path(args.data)}")
            return 0
        print("install_soldiers check failed:")
        for p in problems:
            print("  -", p)
        return 1
    res = install(args.data, args.samples or None, args.full_colour)
    print(f"{'wrote' if res['wrote'] else 'unchanged'} {res['archive']}: {res['files']} files, "
          f"{res['bytes']} bytes ({res['bytes'] / 1048576:.2f} MB)")
    for code, info in res["looks"].items():
        print(f"  {code} {info['title']:12s} {info['folder']}/  {len(info['files'])} files  {info['bytes'] / 1024:.0f} KiB")
    print(f"  shared textures at archive root: {', '.join(res['root_textures'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
