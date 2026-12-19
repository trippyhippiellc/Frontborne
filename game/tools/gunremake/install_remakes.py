#!/usr/bin/env python3
"""Installs the six high-detail weapon remakes so they override the shipped gun models.

  py -3 game/tools/gunremake/install_remakes.py --data C:\\path\\to\\play-soldier-front\\data
  py -3 game/tools/gunremake/install_remakes.py --data <data> --check
  py -3 game/tools/gunremake/install_remakes.py --data <data> --uninstall

What it does:
  1. builds the six remakes (LMA + 1024 x 1024 PNG atlas) with gen_remakes.py when they are
     missing from the build folder (game/tools/gunremake/out/<id>/, or --out),
  2. writes ONE new archive, <data>/weapon/weapon_901.sff, with six replacement folders that
     have the SAME folder and gun-file names as the shipped guns:

         bhw/sf_a_ak74/sf_a_g_ak74.lma + sf_a_g_ak74_hi.png
         bhw/sf_a_m4a1/sf_a_g_m4a1.lma + sf_a_g_m4a1_hi.png
         bhw/sf_a_mp5/sf_a_g_mp5.lma   + sf_a_g_mp5_hi.png
         bhw/sf_a_awp/sf_a_g_awp.lma   + sf_a_g_awp_hi.png
         bhw/sf_a_m870/sf_a_g_m870.lma + sf_a_g_m870_hi.png
         bhw/sf_a_glock23/sf_a_g_glock23.lma + sf_a_g_glock23_hi.png

How the override works (no loader change, no protocol change):
  Shared/SF/Data.cpp sorts a pack folder's .sff archives by patch number, highest first, and
  AssetLibrary::open() keeps the first archive that holds a key (AssetLibrary::index_all skips
  keys it already has).  weapon_901.sff has a higher number than every shipped weapon archive,
  so its bhw/sf_a_<id>/sf_a_g_<id>.lma wins over the shipped gun mesh.  The material layer is a
  new stem (sf_a_g_<id>_hi), so the new atlas never clashes with the shipped texture; the
  game's Materials::index_for() looks for folder/<layer>.png first and finds it in this folder.
  Everything else the gun needs (rig, hands, clips, .sfc view config, .sfm manifest) is NOT in
  this archive, so it still comes from the shipped folders in the lower archives: same bones,
  same clips, same held position.  No shipped file is edited or deleted.

Idempotent: the generator is deterministic, so a second run produces the same bytes and skips
the write.  Uninstall: delete <data>/weapon/weapon_901.sff (or run with --uninstall).  Both the
shipped models and the pack guns (weapon_900.sff) stay untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE), str(HERE.parents[1] / "devconsole"), str(HERE.parents[1] / "tools" / "gunmodel")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfregistry as sr  # noqa: E402
from sfregistry import DataIndex, build_archive, read_archive_all, read_model_bytes  # noqa: E402
import gen_remakes  # noqa: E402
from remake_guns import GUNS, GUNS_BY_ID, TRI_MAX, TRI_MIN  # noqa: E402
from remake_lib import TEX, MM_PER_UNIT  # noqa: E402

ARCHIVE_NAME = "weapon_901.sff"
ARCHIVE_DIR = "weapon"
PACK_FOLDER = "bhw"
OUT = HERE / "out"


def folder_of(gid: str) -> str:
    return f"{PACK_FOLDER}/sf_a_{gid}"


def layer_of(gid: str) -> str:
    return f"sf_a_g_{gid}_hi"


def archive_path(data_dir) -> Path:
    return DataIndex(data_dir).root / ARCHIVE_DIR / ARCHIVE_NAME


def gun_entries(gid: str, out_dir: Path) -> list[tuple[str, bytes]]:
    """The two entries of one replacement folder, in a fixed order."""
    src = Path(out_dir) / gid
    lma = src / f"sf_a_g_{gid}.lma"
    png = src / f"{layer_of(gid)}.png"
    if not (lma.is_file() and png.is_file()):
        gen_remakes.build_one(gid, out_dir)
    model = read_model_bytes(lma.read_bytes())
    layers = [l for m in model["materials"] for l in m.get("layers", [])]
    if layers != [layer_of(gid)]:
        raise SystemExit(f"install_remakes: {gid}: material layer {layers}, expected [{layer_of(gid)}]")
    return [(f"{folder_of(gid)}/sf_a_g_{gid}.lma", lma.read_bytes()),
            (f"{folder_of(gid)}/{layer_of(gid)}.png", png.read_bytes())]


def build_blob(out_dir: Path, only=None) -> tuple[bytes, dict, list[tuple[str, bytes]]]:
    entries: list[tuple[str, bytes]] = []
    for g in GUNS:
        if only and g["id"] not in only:
            continue
        entries += gun_entries(g["id"], out_dir)
    keys = [k.lower() for k, _ in entries]
    if len(keys) != len(set(keys)):
        raise SystemExit("install_remakes: duplicate archive entry name")
    blob = build_archive(entries)
    per = {}
    for g in GUNS:
        if only and g["id"] not in only:
            continue
        f = folder_of(g["id"])
        mine = [(k, len(b)) for k, b in entries if k.startswith(f + "/")]
        per[g["id"]] = {"folder": f, "files": [k for k, _ in mine], "bytes": sum(n for _, n in mine)}
    return blob, per, entries


def install(data_dir, out_dir=None) -> dict:
    index = DataIndex(data_dir)
    out = Path(out_dir) if out_dir else OUT
    blob, per, entries = build_blob(out)
    dest = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    wrote = True
    if dest.is_file() and dest.read_bytes() == blob:
        wrote = False
    else:
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(blob)
        tmp.replace(dest)
    back = read_archive_all(dest)
    if len(back) != len(entries):
        raise SystemExit(f"install_remakes: archive read-back mismatch ({len(back)} != {len(entries)})")
    return {"archive": str(dest), "bytes": len(blob), "files": len(entries), "wrote": wrote,
            "sha256": hashlib.sha256(blob).hexdigest(), "guns": per}


def uninstall(data_dir) -> dict:
    dest = archive_path(data_dir)
    existed = dest.is_file()
    if existed:
        dest.unlink()
    return {"archive": str(dest), "removed": existed}


def check(data_dir, out_dir=None) -> tuple[bool, list[str], dict]:
    """Checks an installed archive against the data folder without writing anything."""
    index = DataIndex(data_dir)
    out = Path(out_dir) if out_dir else OUT
    dest = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    problems: list[str] = []
    info = {"archive": str(dest), "bytes": 0, "files": 0, "guns": {}}
    if not dest.is_file():
        return False, [f"missing archive {dest}"], info
    info["bytes"] = dest.stat().st_size
    rows = {sr.norm_key(k).lower(): b for k, b in read_archive_all(dest)}
    info["files"] = len(rows)
    by_archive = {sr.norm_key(r["key"]).lower(): Path(r["archive"]).name for r in index.entries if r["pack"] == "weapon"}
    sets = {s["id"]: s for s in sr.weapon_sets(index)}
    for g in GUNS:
        gid = g["id"]
        folder = folder_of(gid).lower()
        lma_key = f"{folder}/sf_a_g_{gid}.lma"
        png_key = f"{folder}/{layer_of(gid)}.png"
        lma, png = rows.get(lma_key), rows.get(png_key)
        if not lma:
            problems.append(f"{gid}: missing {lma_key}")
            continue
        if not png or not png.startswith(b"\x89PNG\r\n\x1a\n") or png[12:16] != b"IHDR":
            problems.append(f"{gid}: missing or invalid PNG {png_key}")
        else:
            w, h = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
            if (w, h) != (TEX, TEX):
                problems.append(f"{gid}: atlas is {w}x{h}, expected {TEX}x{TEX}")
        try:
            m = read_model_bytes(lma)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{gid}: LMA does not parse: {e}")
            continue
        st = sr.model_stats(m)
        names = [n["name"] for n in m["nodes"]]
        layers = [l for mat in m["materials"] for l in mat.get("layers", [])]
        if names != ["SF_B_root", "flame", "cartridge"]:
            problems.append(f"{gid}: nodes are {names}")
        if layers != [layer_of(gid)]:
            problems.append(f"{gid}: material layer is {layers}")
        if m["materials"] and m["materials"][0]["name"] != "EMFX Default":
            problems.append(f"{gid}: material name is {m['materials'][0]['name']!r}")
        if not (TRI_MIN <= st["triangles"] <= TRI_MAX):
            problems.append(f"{gid}: {st['triangles']} tris outside {TRI_MIN}-{TRI_MAX}")
        if any(mesh["node"] != 0 for mesh in m["meshes"]):
            problems.append(f"{gid}: a mesh is not bound to node 0 (SF_B_root)")
        if len(m["meshes"]) < 8:
            problems.append(f"{gid}: only {len(m['meshes'])} part meshes")
        lo = [min(v["pos"][i] for mesh in m["meshes"] for sm in mesh["submeshes"] for v in sm["vertices"]) for i in range(3)]
        hi = [max(v["pos"][i] for mesh in m["meshes"] for sm in mesh["submeshes"] for v in sm["vertices"]) for i in range(3)]
        flame = m["nodes"][1]["pos"]
        if abs(flame[0] - hi[0]) > 0.6 or abs(flame[1]) > 0.05 or abs(flame[2]) > 0.05:
            problems.append(f"{gid}: flame node {flame} is not at the muzzle on the bore axis")
        cart = m["nodes"][2]["pos"]
        if not (lo[0] < cart[0] < hi[0] and lo[1] <= cart[1] <= hi[1] and cart[2] > 0):
            problems.append(f"{gid}: cartridge node {cart} is not on the right side inside the gun")
        s = sets.get(gid)
        if s is None:
            problems.append(f"{gid}: no weapon folder bhw/sf_a_{gid} found by DataIndex/weapon_sets")
            continue
        if sr.norm_key(s["gun"]).lower() != lma_key:
            problems.append(f"{gid}: DataIndex gun key is {s['gun']}, expected {lma_key}")
        if by_archive.get(lma_key) != ARCHIVE_NAME:
            problems.append(f"{gid}: gun mesh does not resolve to {ARCHIVE_NAME} (got {by_archive.get(lma_key)})")
        if index.read_key(s["gun"]) != lma:
            problems.append(f"{gid}: gun mesh read back differs from the archive entry")
        for what in ("rig", "hands", "config", "manifest"):
            k = s.get(what, "")
            if not k:
                problems.append(f"{gid}: shipped folder has no {what}")
            elif by_archive.get(sr.norm_key(k).lower()) == ARCHIVE_NAME:
                problems.append(f"{gid}: {what} must come from the shipped archive, not {ARCHIVE_NAME}")
        if not s.get("clips"):
            problems.append(f"{gid}: shipped folder has no clips")
        found = index.resolve_texture(layer_of(gid), s["gun"], "weapon")
        if not found or found[1] != png:
            problems.append(f"{gid}: atlas does not resolve for layer {layer_of(gid)}")
        parts = None
        man = Path(out) / gid / "manifest.json"
        if man.is_file():
            import json
            try:
                parts = json.loads(man.read_text(encoding="utf-8")).get("parts")
            except ValueError:
                parts = None
        if parts and len(parts) != st["meshes"]:
            problems.append(f"{gid}: manifest lists {len(parts)} parts, LMA has {st['meshes']} meshes")
        info["guns"][gid] = {"tris": st["triangles"], "verts": st["vertices"], "meshes": st["meshes"],
                             "folder": folder, "lma": len(lma), "png": len(png or b"")}
    total = sum(len(b) for b in rows.values())
    info["payload_bytes"] = total
    return not problems, problems, info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install the six weapon remakes into <data>/weapon/weapon_901.sff")
    ap.add_argument("--data", required=True, help="game data folder (or game/bin, game root or play-soldier-front)")
    ap.add_argument("--out", default="", help="build folder for generated models (default: game/tools/gunremake/out)")
    ap.add_argument("--check", action="store_true", help="check the installed archive, do not write")
    ap.add_argument("--uninstall", action="store_true", help=f"delete <data>/weapon/{ARCHIVE_NAME}")
    args = ap.parse_args(argv)
    out = args.out or None
    if args.uninstall:
        res = uninstall(args.data)
        print(f"removed {res['archive']}" if res["removed"] else f"nothing to remove ({res['archive']} is not there)")
        print("shipped weapon archives and weapon_900.sff are untouched")
        return 0
    if args.check:
        ok, problems, info = check(args.data, out)
        if ok:
            print(f"OK: six remakes present in {info['archive']} ({info['files']} files, "
                  f"{info['bytes'] / 1048576:.2f} MB, payload {info.get('payload_bytes', 0) / 1048576:.2f} MB)")
            for gid, g in info["guns"].items():
                print(f"  {gid:<8} {g['tris']:6d} tris  {g['meshes']:2d} meshes  {g['lma'] // 1024:4d} KiB LMA  "
                      f"{g['png'] // 1024:4d} KiB PNG  {g['folder']}")
            return 0
        print("install_remakes check failed:")
        for p in problems:
            print("  -", p)
        return 1
    res = install(args.data, out)
    print(f"{'wrote' if res['wrote'] else 'unchanged'} {res['archive']}: {res['files']} files, "
          f"{res['bytes']} bytes ({res['bytes'] / 1048576:.2f} MB)  sha256 {res['sha256'][:16]}")
    for gid, g in res["guns"].items():
        print(f"  {gid:<8} {g['folder']}/  {len(g['files'])} files  {g['bytes'] / 1024:.0f} KiB")
    print("uninstall: delete that one file, or run this script again with --uninstall")
    return 0


if __name__ == "__main__":
    sys.exit(main())
