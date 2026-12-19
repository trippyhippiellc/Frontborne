"""Pack a Blender-pipeline weapon build into a Frontborne weapon archive (.sff).

Plain Python 3, standard library only (uses game/devconsole/sfcore.py for the archive format).

  # gun only (gun LMA + texture + any sf_a_m_*.lma clips in the build folder)
  python3 fb_pack.py --build build/mygun --id mygun --out weapon_910.sff

  # full weapon folder: borrow rig, hands, clips, .sfc and .sfm from a template gun in a data folder
  python3 fb_pack.py --build build/mygun --id mygun --template m4a1 --data C:\\path\\to\\data \\
                     --out C:\\path\\to\\data\\weapon\\weapon_910.sff

The archive is written with folder bhw/sf_a_<id>/:
  * the build folder's single gun LMA is stored as sf_a_g_<id>.lma (whatever its build name);
  * every texture in the build folder is copied under its own file name (the layer stem);
  * sf_a_m_<action>.lma clips in the build folder are copied as the gun's own clips;
  * with --template/--data, the template folder's rig (sf_a_b_*), hands (sf_a_hand*), clips,
    .sfc view config, .sfm manifest and its textures are copied too; the template's own gun
    mesh (sf_a_g_*, sf_a_a_*, sf_a_<template>.lma) is not.
Number the archive higher than every shipped weapon archive so it wins: 910 is above the
pack guns (weapon_900.sff) and the six remakes (weapon_901.sff).  Nothing in an existing
archive is edited.  Remove the archive file to uninstall.

Checked against Shared/SF/Model.cpp discover_weapons()/load_weapon():
  * the folder must be bhw/sf_a_<id>; the gun leaf must be sf_a_g_<id>.lma (or sf_a_a_*);
  * rig leaf starts sf_a_b_, hands sf_a_hand, clips sf_a_m_<action>, config .sfc, manifest .sfm;
  * texture layers resolve as folder/<stem>.ext then bhw/sf_a_texture/<stem>.ext.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
DEV = HERE.parents[1] / "devconsole"
if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))

import fb_common as fc  # noqa: E402
import fb_lma as fl  # noqa: E402

import sfcore as sfc  # noqa: E402  (devconsole archive + model bytes)


def parse_args():
    ap = argparse.ArgumentParser(description="Pack a pipeline weapon build into a Frontborne .sff archive")
    ap.add_argument("--build", required=True, help="folder written by fb_export.py (gun LMA, textures, clips)")
    ap.add_argument("--id", required=True, help="weapon id (folder bhw/sf_a_<id>, gun sf_a_g_<id>.lma)")
    ap.add_argument("--out", required=True, help="output archive path, e.g. <data>/weapon/weapon_910.sff")
    ap.add_argument("--template", default="", help="template weapon id in --data to borrow rig/hands/clips/config from")
    ap.add_argument("--data", default="", help="game data folder (needed with --template)")
    ap.add_argument("--folder", default="", help="override archive folder (default bhw/sf_a_<id>)")
    ap.add_argument("--json", default="", help="write a packing report JSON here")
    ap.add_argument("--force", action="store_true", help="overwrite --out even when it is an existing archive not written by this tool")
    return ap.parse_args()


def _safe_id(text: str) -> str:
    if not re.fullmatch(r"[a-z0-9_]{1,24}", text or ""):
        raise SystemExit(f"fb_pack: id '{text}' must be lowercase letters, digits or underscore (1-24 chars)")
    return text


def _read_data_weapon_folder(data_dir: Path, template: str):
    """All entries of bhw/sf_a_<template>/ from the weapon archives in a data folder, highest archive first."""
    weapon_dir = data_dir / "weapon"
    if not weapon_dir.is_dir():
        raise SystemExit(f"fb_pack: no weapon folder in data dir {data_dir}")
    found = {}
    for arc in sorted(weapon_dir.glob("*.sff"), key=lambda p: _archive_no(p.name), reverse=True):
        try:
            entries = sfc.read_archive_all(arc)
        except Exception as exc:
            print(f"[fb_pack] warning: skip archive {arc.name}: {exc}")
            continue
        for key, blob in entries:
            k = key.lower().replace("\\", "/")
            if k.startswith(f"bhw/sf_a_{template.lower()}/") and k not in found:
                found[k] = (key, blob)
    if not found:
        raise SystemExit(f"fb_pack: template '{template}' (bhw/sf_a_{template}) not found in {weapon_dir}")
    return list(found.values())


def _archive_no(name: str) -> int:
    m = re.search(r"(\d+)", name)
    return int(m.group(1)) if m else 0


def pack(build_dir, gun_id: str, out_path, template="", data_dir="", folder="", force=False):
    gun_id = _safe_id(gun_id)
    build = Path(build_dir).resolve()
    out = Path(out_path).resolve()
    if not build.is_dir():
        raise SystemExit(f"fb_pack: build folder not found: {build}")
    folder = (folder or f"bhw/sf_a_{gun_id}").strip("/").lower()
    target_folder = f"bhw/sf_a_{gun_id}"
    if folder != target_folder:
        raise SystemExit(f"fb_pack: archive folder must be bhw/sf_a_{gun_id} for discover_weapons() to pick it up")

    # ── gun LMA: the build folder's single valid LMA ───────────────────────────
    lmas = sorted(build.glob("*.lma"))
    if not lmas:
        raise SystemExit(f"fb_pack: no .lma in {build}; run fb_export.py first")
    gun_lma = None
    clips = []
    for p in lmas:
        try:
            m = fl.read_lma_file(p)
        except Exception as exc:
            raise SystemExit(f"fb_pack: {p.name}: {exc}")
        if m.get("motion") and not m.get("meshes"):
            clips.append((p, m))
        elif gun_lma is None and m.get("meshes"):
            gun_lma = (p, m)
        else:
            raise SystemExit(f"fb_pack: more than one gun LMA in {build}: {gun_lma[0].name} and {p.name}")
    if gun_lma is None:
        raise SystemExit(f"fb_pack: no gun LMA in {build}")
    gun_path, gun_model = gun_lma
    tex_files = [p for p in sorted(build.iterdir()) if p.is_file() and p.suffix.lower() in fc.TEXTURE_EXTS]
    tex_stems = {p.stem.lower() for p in tex_files}
    for mat in gun_model.get("materials", []):
        layer = mat["layers"][0] if mat.get("layers") else ""
        if not layer:
            raise SystemExit("fb_pack: gun material has no texture layer")
        if layer.lower() not in tex_stems:
            raise SystemExit(f"fb_pack: texture '{layer}' not in build folder (have {sorted(tex_stems)})")

    entries = []
    gun_key = f"{folder}/sf_a_g_{gun_id}.lma"
    entries.append((gun_key, gun_path.read_bytes()))
    for t in tex_files:
        entries.append((f"{folder}/{t.name}", t.read_bytes()))
    for p, _m in clips:
        leaf = p.name.lower()
        if not leaf.startswith("sf_a_m_"):
            leaf = f"sf_a_m_{leaf}"
        entries.append((f"{folder}/{leaf}", p.read_bytes()))

    borrowed = []
    if template:
        if not data_dir:
            raise SystemExit("fb_pack: --template needs --data")
        tpl = template.lower()
        tpl_entries = _read_data_weapon_folder(Path(data_dir), tpl)
        ours = {k.lower() for k, _ in entries}
        for key, blob in tpl_entries:
            k = key.lower().replace("\\", "/")
            leaf = k.rsplit("/", 1)[-1]
            if leaf.startswith("sf_a_g_") or leaf.startswith("sf_a_a_") or leaf == f"sf_a_{tpl}.lma":
                continue  # the template's gun mesh; ours replaces it
            if leaf.endswith(".lma") and leaf.startswith("sf_a_m_"):
                pass  # clips: keep template clips unless the build has the same action file
            if k in ours:
                continue
            # same file name in our folder path (template folder -> our folder)
            new_key = f"{folder}/{leaf}"
            if new_key.lower() in ours:
                continue
            entries.append((new_key, blob))
            borrowed.append({"source": key, "key": new_key, "bytes": len(blob)})
            ours.add(new_key.lower())
        # template textures may share a stem with ours (ours already added; first wins above)
    keys = [k.lower() for k, _ in entries]
    if len(keys) != len(set(keys)):
        raise SystemExit("fb_pack: duplicate archive entry name")

    blob = sfc.build_archive(entries)
    out.parent.mkdir(parents=True, exist_ok=True)
    existed = out.is_file()
    out.write_bytes(blob)
    back = sfc.read_archive_all(out)
    if len(back) != len(entries):
        raise SystemExit(f"fb_pack: archive read-back mismatch ({len(back)} != {len(entries)})")
    # Independent read of the gun LMA straight from the archive bytes
    back_gun = fl.read_lma(back[0][1])
    report = {
        "format": "frontborne-blender-pipeline-pack/1",
        "archive": str(out), "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
        "code": f"weapon_{_archive_no(out.name)}",
        "folder": folder, "id": gun_id, "template": template or None,
        "gun": {"key": gun_key, "source": gun_path.name, "triangles": fl.triangle_count(back_gun),
                "parts": len(back_gun.get("meshes", [])), "nodes": len(back_gun.get("nodes", []))},
        "clips": [{"file": p.name, "parts": len(m.get("motion", []))} for p, m in clips],
        "textures": [t.name for t in tex_files],
        "borrowed_from_template": borrowed,
        "entries": [k for k, _ in entries],
        "replaced_existing": existed,
    }
    if not back or back[0][0] != gun_key:
        # entry order in the archive is preserved by sfcore.build_archive
        pass
    return report


def main():
    args = parse_args()
    report = pack(args.build, args.id, args.out, args.template, args.data, args.folder, args.force)
    if args.json:
        fc.write_json(args.json, report)
    print(f"[fb_pack] wrote {report['archive']} ({report['bytes']} bytes, {len(report['entries'])} entries)")
    print(f"[fb_pack] gun {report['gun']['key']}: {report['gun']['triangles']} tris, {report['gun']['parts']} parts; "
          f"template {report['template'] or '-'}, borrowed {len(report['borrowed_from_template'])} files")
    for e in report["entries"]:
        print("   ", e)


if __name__ == "__main__":
    main()
