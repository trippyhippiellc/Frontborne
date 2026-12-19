#!/usr/bin/env python3
"""Install the authored M4A1 animation override as <data>/weapon/weapon_903.sff.

  python3 game/tools/m4a1_anim/install.py --data <data folder>
  python3 game/tools/m4a1_anim/install.py --data <data folder> --check
  python3 game/tools/m4a1_anim/install.py --data <data folder> --uninstall
  python3 game/tools/m4a1_anim/install.py --export-only      # write out/weapon_903.sff

The archive holds only the seven authored clips (bhw/sf_a_m4a1/sf_a_m_m4a1_*.lma) and the
.sfm clip speed manifest.  The gun mesh, texture and .sfc view config stay in the shipped
archive (or in weapon_902.sff, the Blender M4A1 gun override from game/tools/m4a1); the
engine's archive ordering picks weapon_903.sff first for the clip keys and leaves every
other key untouched.  Uninstall = delete that one file.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(GAME / "devconsole"), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import m4lib as ml  # noqa: E402
import sfcore  # noqa: E402
import sfdata  # noqa: E402
import sfregistry  # noqa: E402

OUT = HERE / "out"
CLIPS = OUT / "clips"
ARCHIVE_NAME = "weapon_903.sff"
FOLDER = "bhw/sf_a_m4a1"


def entries():
    rows = []
    for action in ml.ALL_AUTHORED:
        p = CLIPS / f"sf_a_m_m4a1_{action}.LMA"
        if not p.is_file():
            raise SystemExit(f"install: missing {p}; run author.py first")
        blob = p.read_bytes()
        if blob[:7] != b"LMA \x01\x01\x00":
            raise SystemExit(f"install: {p} is not an LMA clip")
        rows.append((f"{FOLDER}/sf_a_m_m4a1_{action}.lma", blob))
    sfm = OUT / "sf_a_m4a1.sfm"
    if not sfm.is_file():
        raise SystemExit(f"install: missing {sfm}; run author.py first")
    rows.append((f"{FOLDER}/sf_a_m4a1.sfm", sfm.read_bytes()))
    return rows


def build():
    return sfcore.build_archive(entries())


def install(data_dir) -> dict:
    root = sfdata.DataIndex(data_dir).root
    dest = root / "weapon" / ARCHIVE_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    blob = build()
    wrote = not (dest.is_file() and dest.read_bytes() == blob)
    if wrote:
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(blob)
        tmp.replace(dest)
    back = sfcore.read_archive_all(dest)
    if len(back) != len(entries()):
        raise SystemExit("install: archive read-back mismatch")
    return {"archive": str(dest), "bytes": len(blob), "files": len(back), "wrote": wrote,
            "sha256": hashlib.sha256(blob).hexdigest()}


def check(data_dir):
    index = sfdata.DataIndex(data_dir)
    dest = index.root / "weapon" / ARCHIVE_NAME
    problems = []
    info = {"archive": str(dest), "bytes": 0, "files": 0}
    if not dest.is_file():
        return False, [f"missing archive {dest}"], info
    raw = dest.read_bytes()
    info["bytes"] = len(raw)
    rows = {ml.norm_key(k): b for k, b in sfcore.read_archive_all(dest)}
    info["files"] = len(rows)
    want = {f"{FOLDER}/sf_a_m_m4a1_{x}.lma" for x in ml.ALL_AUTHORED} | {f"{FOLDER}/sf_a_m4a1.sfm"}
    if set(rows) != want:
        problems.append(f"archive keys differ: {sorted(rows)}")
    for key in sorted(want):
        row = index.find(key)
        if row is None:
            problems.append(f"{key} not indexed")
            continue
        if Path(row["archive"]).name.lower() != ARCHIVE_NAME:
            problems.append(f"{key} resolves to {Path(row['archive']).name}, not {ARCHIVE_NAME}")
        if key.endswith(".lma"):
            try:
                m = sfcore.read_model_bytes(rows[key])
                if len(m.get("motion", [])) != 60:
                    problems.append(f"{key}: {len(m.get('motion', []))} motion parts, expected 60")
            except Exception as e:  # noqa: BLE001
                problems.append(f"{key} does not parse: {e}")
    for what, suffix in (("gun mesh", "sf_a_g_m4a1.lma"), ("rig", "sf_a_b_m4a1.lma"),
                         ("hands", "sf_a_hand_m4a1.lma"), ("view config", "sf_a_m4a1.sfc")):
        row = index.find(f"{FOLDER}/{suffix}")
        if row is None:
            problems.append(f"shipped {what} missing")
        elif Path(row["archive"]).name.lower() == ARCHIVE_NAME:
            problems.append(f"{what} must not come from {ARCHIVE_NAME}")
    info["clips"] = len(ml.ALL_AUTHORED)
    if not problems:
        sets = {s["id"]: s for s in sfregistry.weapon_sets(index)}
        m4 = sets.get("m4a1")
        if not m4:
            problems.append("DataIndex/weapon_sets no longer finds m4a1")
        elif not m4.get("clips"):
            problems.append("weapon_sets reports no clips for m4a1")
        else:
            info["clips_resolved"] = len(m4["clips"])
    return not problems, problems, info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", help="game data folder (or game/bin, game root or play-soldier-front)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--export-only", action="store_true", help="write out/weapon_903.sff, no game data")
    a = ap.parse_args(argv)
    if a.export_only:
        dest = OUT / ARCHIVE_NAME
        dest.write_bytes(build())
        print(f"wrote {dest} ({dest.stat().st_size} bytes, {len(entries())} files)")
        return 0
    if not a.data:
        ap.error("--data is required unless --export-only is used")
    if a.uninstall:
        dest = sfdata.DataIndex(a.data).root / "weapon" / ARCHIVE_NAME
        existed = dest.is_file()
        if existed:
            dest.unlink()
        print(f"removed {dest}" if existed else f"nothing to remove ({dest} not there)")
        return 0
    if a.check:
        ok, problems, info = check(a.data)
        if ok:
            print(f"OK: M4A1 animation override in {info['archive']} ({info['files']} files, {info['bytes']} bytes)")
            print(f"  {info['clips']} clips, {info.get('clips_resolved', 0)} resolved through weapon_sets")
            return 0
        print("install check failed:")
        for p in problems:
            print("  -", p)
        return 1
    res = install(a.data)
    print(f"{'wrote' if res['wrote'] else 'unchanged'} {res['archive']}: {res['files']} files, "
          f"{res['bytes']} bytes  sha256 {res['sha256'][:16]}")
    print("uninstall: delete that one file, or run this script again with --uninstall")
    return 0


if __name__ == "__main__":
    sys.exit(main())
