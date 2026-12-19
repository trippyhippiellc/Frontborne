#!/usr/bin/env python3
"""Installs the Frontborne M4A1 production asset as a drop-in weapon override.

  py -3 game/tools/m4a1/install_m4a1.py --data C:\\path\\to\\play-soldier-front\\data
  py -3 game/tools/m4a1/install_m4a1.py --data <data> --check
  py -3 game/tools/m4a1/install_m4a1.py --data <data> --uninstall

The prebuilt engine files live in game/assets/m4a1/export/ (built by the Blender pipeline,
m4_build.py -> m4_finish.py):
    sf_a_g_m4a1.lma       gun mesh: root SF_B_root, sockets flame/cartridge, 7 part bones
    sf_a_g_m4a1_hi.png    2048 x 2048 diffuse atlas (baked base colour)

The installer writes ONE new archive, <data>/weapon/weapon_902.sff, holding the same folder
and file names as the shipped gun:

    bhw/sf_a_m4a1/sf_a_g_m4a1.lma          (overrides the shipped gun mesh)
    bhw/sf_a_m4a1/sf_a_g_m4a1_hi.png       (new texture stem, never clashes with shipped art)

Why this works without any engine change: Shared/SF/Data.cpp sorts a pack's .sff archives by
patch number, highest first, and AssetLibrary keeps the first archive that holds a key.
weapon_902.sff is above every shipped weapon archive and above weapon_901.sff (the six gun
remakes in game/tools/gunremake), so its M4A1 gun mesh wins.  Rig, first-person hands, clips,
.sfc view config and .sfm manifest are NOT in the archive: they still load from the shipped
folders, so weapon stats, hit rules, networking and animation clips are unchanged.
Uninstall = delete that one file.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
DEV = GAME / "devconsole"
for _p in (str(DEV),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfregistry as sr  # noqa: E402
from sfregistry import DataIndex, build_archive, read_archive_all, read_model_bytes  # noqa: E402

ASSETS = GAME / "assets" / "m4a1"
EXPORT = ASSETS / "export"
ARCHIVE_NAME = "weapon_902.sff"
ARCHIVE_DIR = "weapon"
GID = "m4a1"
FOLDER = "bhw/sf_a_m4a1"
LAYER = "sf_a_g_m4a1_hi"
LMA_KEY = f"{FOLDER}/sf_a_g_m4a1.lma"
PNG_KEY = f"{FOLDER}/{LAYER}.png"
LMA_FILE = "sf_a_g_m4a1.lma"
PNG_FILE = f"{LAYER}.png"
TEX = 2048
TRI_MIN, TRI_MAX = 15000, 40000
LENGTH_MM = (830.0, 850.0)
COMPONENT_BONES = ("FB_M4_bolt", "FB_M4_charge", "FB_M4_mag", "FB_M4_trigger", "FB_M4_cover", "FB_M4_selector", "FB_M4_stock")
SOCKETS = ("flame", "cartridge")


def archive_path(data_dir) -> Path:
    return DataIndex(data_dir).root / ARCHIVE_DIR / ARCHIVE_NAME


def gun_entries(export_dir=None) -> list[tuple[str, bytes]]:
    src = Path(export_dir) if export_dir else EXPORT
    lma = src / LMA_FILE
    png = src / PNG_FILE
    if not lma.is_file() or not png.is_file():
        raise SystemExit(f"install_m4a1: missing {lma} or {png}; run the Blender pipeline first "
                         f"(game/tools/m4a1/m4_build.py then m4_finish.py)")
    model = read_model_bytes(lma.read_bytes())
    layers = [l for m in model["materials"] for l in m.get("layers", [])]
    if layers != [LAYER]:
        raise SystemExit(f"install_m4a1: material layer {layers}, expected [{LAYER}]")
    return [(LMA_KEY, lma.read_bytes()), (PNG_KEY, png.read_bytes())]


def install(data_dir, export_dir=None) -> dict:
    index = DataIndex(data_dir)
    entries = gun_entries(export_dir)
    blob = build_archive(entries)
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
        raise SystemExit(f"install_m4a1: archive read-back mismatch ({len(back)} != {len(entries)})")
    return {"archive": str(dest), "bytes": len(blob), "files": len(entries), "wrote": wrote,
            "sha256": hashlib.sha256(blob).hexdigest(),
            "entries": {k: len(b) for k, b in entries}}


def uninstall(data_dir) -> dict:
    dest = archive_path(data_dir)
    existed = dest.is_file()
    if existed:
        dest.unlink()
    return {"archive": str(dest), "removed": existed}


def check(data_dir) -> tuple[bool, list[str], dict]:
    index = DataIndex(data_dir)
    dest = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    problems: list[str] = []
    info = {"archive": str(dest), "bytes": 0, "files": 0}
    if not dest.is_file():
        return False, [f"missing archive {dest}"], info
    raw = dest.read_bytes()
    info["bytes"] = len(raw)
    rows = {sr.norm_key(k).lower(): b for k, b in read_archive_all(dest)}
    info["files"] = len(rows)
    lma, png = rows.get(LMA_KEY), rows.get(PNG_KEY)
    if not lma:
        return False, [f"missing {LMA_KEY}"], info
    if len(rows) != 2:
        problems.append(f"archive holds {len(rows)} files, expected only the gun mesh and its atlas: {sorted(rows)}")
    if not png or not png.startswith(b"\x89PNG\r\n\x1a\n") or png[12:16] != b"IHDR":
        problems.append(f"missing or invalid PNG {PNG_KEY}")
    else:
        w, h = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
        if (w, h) != (TEX, TEX):
            problems.append(f"atlas is {w}x{h}, expected {TEX}x{TEX}")
        info["png"] = len(png)
    try:
        m = read_model_bytes(lma)
    except Exception as e:  # noqa: BLE001
        return False, problems + [f"LMA does not parse: {e}"], info
    st = sr.model_stats(m)
    info["tris"] = st["triangles"]
    info["verts"] = st["vertices"]
    info["meshes"] = st["meshes"]
    info["lma"] = len(lma)
    names = [n["name"] for n in m["nodes"]]
    if names[:3] != ["SF_B_root", "flame", "cartridge"]:
        problems.append(f"first nodes are {names[:3]}, expected SF_B_root, flame, cartridge")
    for b in COMPONENT_BONES:
        if b not in names:
            problems.append(f"missing component bone node {b}")
    for n in m["nodes"][1:]:
        if n["parent"] != "SF_B_root":
            problems.append(f"node {n['name']} parent is {n['parent']!r}, expected SF_B_root")
    layers = [l for mat in m["materials"] for l in mat.get("layers", [])]
    if layers != [LAYER]:
        problems.append(f"material layer is {layers}, expected [{LAYER}]")
    if not m["materials"] or m["materials"][0]["name"] != "EMFX Default":
        problems.append(f"material name is {m['materials'][0]['name'] if m['materials'] else None!r}")
    if len(m["materials"]) != 1:
        problems.append(f"{len(m['materials'])} materials, expected 1")
    if not (TRI_MIN <= st["triangles"] <= TRI_MAX):
        problems.append(f"{st['triangles']} triangles outside {TRI_MIN}-{TRI_MAX}")
    if st["skinned"]:
        problems.append("gun mesh must be rigid (no skin), the rig comes from the shipped files")
    if len(m["meshes"]) != len(COMPONENT_BONES) + 1:
        problems.append(f"{len(m['meshes'])} part meshes, expected {len(COMPONENT_BONES) + 1}")
    seen_nodes = {mesh["node"] for mesh in m["meshes"]}
    for mi in range(3, len(names)):
        if mi not in seen_nodes:
            problems.append(f"node {names[mi]} has no part mesh")
    if 0 not in seen_nodes:
        problems.append("node SF_B_root has no part mesh")
    bad_n = bad_uv = 0
    pos = []
    for mesh in m["meshes"]:
        for sm in mesh["submeshes"]:
            for v in sm["vertices"]:
                n = v["normal"]
                if abs(sum(c * c for c in n) - 1.0) > 0.02:
                    bad_n += 1
                if not (-0.001 <= v["uv"][0] <= 1.001 and -0.001 <= v["uv"][1] <= 1.001):
                    bad_uv += 1
                b = pos_bone = None
                if mesh["node"] == 0:
                    pos.append(v["pos"])
                else:
                    nn = m["nodes"][mesh["node"]]
                    pos.append(tuple(v["pos"][i] + nn["pos"][i] for i in range(3)))
    if bad_n:
        problems.append(f"{bad_n} non-unit normals")
    if bad_uv:
        problems.append(f"{bad_uv} UVs outside 0..1")
    lo = [min(p[i] for p in pos) for i in range(3)]
    hi = [max(p[i] for p in pos) for i in range(3)]
    length_mm = (hi[0] - lo[0]) * 2.33
    if not (LENGTH_MM[0] <= length_mm <= LENGTH_MM[1]):
        problems.append(f"length {length_mm:.1f} mm outside {LENGTH_MM}")
    flame = m["nodes"][1]["pos"]
    if abs(flame[0] - hi[0]) > 0.05 or abs(flame[1]) > 0.05 or abs(flame[2]) > 0.05:
        problems.append(f"flame node {flame} is not at the muzzle on the bore axis")
    cart = m["nodes"][2]["pos"]
    if not (lo[0] < cart[0] < hi[0] and lo[1] <= cart[1] <= hi[1] and cart[2] > 0):
        problems.append(f"cartridge node {cart} is not on the right side inside the gun")
    info["length_mm"] = round(length_mm, 1)
    # DataIndex / weapon_sets: the gun mesh must resolve to weapon_902.sff, the rest to shipped
    by_archive = {sr.norm_key(r["key"]).lower(): Path(r["archive"]).name for r in index.entries if r["pack"] == "weapon"}
    sets = {s["id"]: s for s in sr.weapon_sets(index)}
    s = sets.get(GID)
    if s is None:
        problems.append(f"no weapon folder {FOLDER} found by DataIndex/weapon_sets")
    else:
        if sr.norm_key(s["gun"]).lower() != LMA_KEY:
            problems.append(f"DataIndex gun key is {s['gun']}, expected {LMA_KEY}")
        if by_archive.get(LMA_KEY) != ARCHIVE_NAME:
            problems.append(f"gun mesh does not resolve to {ARCHIVE_NAME} (got {by_archive.get(LMA_KEY)})")
        if index.read_key(s["gun"]) != lma:
            problems.append("gun mesh read back differs from the archive entry")
        for what in ("rig", "hands", "config", "manifest"):
            k = s.get(what, "")
            if not k:
                problems.append(f"shipped folder has no {what}")
            elif by_archive.get(sr.norm_key(k).lower()) == ARCHIVE_NAME:
                problems.append(f"{what} must come from the shipped archive, not {ARCHIVE_NAME}")
        if not s.get("clips"):
            problems.append("shipped folder has no clips")
        found = index.resolve_texture(LAYER, s["gun"], "weapon")
        if not found or found[1] != png:
            problems.append(f"atlas does not resolve for layer {LAYER}")
    return not problems, problems, info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install the M4A1 production asset into <data>/weapon/weapon_902.sff")
    ap.add_argument("--data", required=True, help="game data folder (or game/bin, game root or play-soldier-front)")
    ap.add_argument("--check", action="store_true", help="check the installed archive, do not write")
    ap.add_argument("--uninstall", action="store_true", help=f"delete <data>/weapon/{ARCHIVE_NAME}")
    args = ap.parse_args(argv)
    if args.uninstall:
        res = uninstall(args.data)
        print(f"removed {res['archive']}" if res["removed"] else f"nothing to remove ({res['archive']} is not there)")
        return 0
    if args.check:
        ok, problems, info = check(args.data)
        if ok:
            print(f"OK: M4A1 override in {info['archive']} ({info['files']} files, {info['bytes'] / 1048576:.2f} MB)")
            print(f"  {info['tris']} tris, {info['verts']} verts, {info['meshes']} part meshes, "
                  f"length {info['length_mm']} mm, {info['lma'] // 1024} KiB LMA, {info.get('png', 0) // 1024} KiB PNG")
            return 0
        print("install_m4a1 check failed:")
        for p in problems:
            print("  -", p)
        return 1
    res = install(args.data)
    print(f"{'wrote' if res['wrote'] else 'unchanged'} {res['archive']}: {res['files']} files, "
          f"{res['bytes']} bytes ({res['bytes'] / 1048576:.2f} MB)  sha256 {res['sha256'][:16]}")
    for k, n in res["entries"].items():
        print(f"  {k}  {n / 1024:.0f} KiB")
    print("uninstall: delete that one file, or run this script again with --uninstall")
    return 0


if __name__ == "__main__":
    sys.exit(main())
