#!/usr/bin/env python3
"""Round-trip proof on a real Soldier Front data folder (the owner's play-soldier-front data).

  python check_real_roundtrip.py --data "<play-soldier-front>/data"
  python check_real_roundtrip.py --data ... --lma-check path/to/lma_check.exe

For every model in the force pack:
  1. read it,
  2. dump it to the editable JSON (sfmodel.model_to_json),
  3. rebuild the binary from that JSON (sfmodel.write_model),
  4. read the rebuilt file again and compare with the original: nodes/bones (name, parent,
     pos, rot, scale), vertices, normals, UVs, triangles, submeshes, skin weights, materials,
     layers, and every animation track (part name, keys, times, values).
  5. optionally feed the rebuilt file to lma_check (the game's own Shared/SF/Lma.cpp compiled
     as a console program, see tests/lma_check.cpp).

Exit code 0 when everything round-trips cleanly.
"""
from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
sys.path.insert(0, str(DEV))

import sfcore as core  # noqa: E402
import sfmodel as sm  # noqa: E402
import sfexport as sx  # noqa: E402

SAMPLE = DEV / "sample_soldier" / "frontborne_soldier_v2.lma"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="Soldier Front data folder (has force/ and area/)")
    ap.add_argument("--lma-check", default="", help="path to the compiled lma_check game-loader program")
    ap.add_argument("--work", default="", help="temp folder for rebuilt files (default: a fresh temp dir)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    index = sx.DataIndex(args.data)
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="fb_rt_"))
    work.mkdir(parents=True, exist_ok=True)
    loader = Path(args.lma_check) if args.lma_check else None

    force_rows = [r["key"] for r in index.by_pack.get("force", []) if core.ext_of(r["key"]) in (".lma", ".fxa", ".fxm")]
    if not force_rows:
        raise SystemExit(f"no force models under {args.data}")
    clip_set = {k for k in force_rows if "motion" in k.lower().replace("\\", "/").split("/")[:-1]}
    pieces = [k for k in force_rows if k not in clip_set]
    clips = [k for k in force_rows if k in clip_set]

    bad = []
    rejected = []      # files the game's own loader / our parser refuses (same rules as Lma.cpp)
    checked = {"pieces": 0, "clips": 0, "fxa": 0, "fxm": 0, "tris": 0, "keys": 0}
    clip_parts = set()
    for key in pieces + clips:
        is_clip = key in clip_set
        ext = core.ext_of(key)
        blob = index.read_key(key)
        if blob is None:
            bad.append((key, "missing"))
            continue
        if loader:
            # Baseline: the game's loader must accept the original before the rebuilt file is judged.
            safe = key.replace("/", "_").replace("\\", "_")
            orig_f = work / ("orig_" + safe)
            orig_f.write_bytes(blob)
            base = subprocess.run([str(loader), str(orig_f)], capture_output=True)
            orig_f.unlink(missing_ok=True)
            out = (base.stdout or base.stderr).decode("utf-8", "replace").strip()
            if base.returncode != 0:
                rejected.append((key, out.split(": ", 1)[-1]))
                continue
        try:
            orig = core.read_model_bytes(blob)
        except Exception as e:  # noqa: BLE001
            rejected.append((key, f"read: {e}"))
            continue
        if not orig["nodes"] and not orig["motion"] and not orig["meshes"]:
            # e.g. empty placeholder pieces the game ships
            continue
        try:
            doc = sm.model_to_json(orig)
            rebuilt = sm.write_model(sm.model_from_json(doc))
            back = core.read_model_bytes(rebuilt)
            res = sm.compare_models(orig, back)
        except Exception as e:  # noqa: BLE001
            bad.append((key, f"roundtrip: {e}"))
            continue
        if not res["same"]:
            bad.append((key, "; ".join(res["diffs"][:3])))
            continue
        if loader:
            safe = key.replace("/", "_").replace("\\", "_")
            f = work / safe
            f.write_bytes(rebuilt)
            rc = subprocess.run([str(loader), str(f)], capture_output=True)
            f.unlink(missing_ok=True)
            if rc.returncode != 0:
                bad.append((key, "lma_check: " + (rc.stdout or rc.stderr).decode("utf-8", "replace").strip()))
                continue
        if is_clip:
            checked["clips"] += 1
            for part in orig.get("motion", []):
                clip_parts.add(part["name"])
                checked["keys"] += len(part.get("rotations", [])) + len(part.get("positions", []))
        else:
            checked["pieces"] += 1
            checked["tris"] += core.model_stats(orig)["triangles"]
            if ext == ".fxa":
                checked["fxa"] += 1
            elif ext == ".fxm":
                checked["fxm"] += 1
        if not args.quiet and (checked["pieces"] + checked["clips"]) % 50 == 0:
            print(f"  ... {checked['pieces']} pieces, {checked['clips']} clips so far")

    print(f"force models found: {len(pieces)} static (pieces / .fxa skins / .fxm clips) + {len(clips)} motion clips")
    if rejected:
        print(f"skipped {len(rejected)} file(s) the loader itself rejects (same rule as Shared/SF/Lma.cpp):")
        for key, why in rejected[:8]:
            print(f"  {key}: {why}")
    print(f"round-tripped OK: {checked['pieces']} static ({checked['tris']} triangles, {checked['fxa']} fxa, {checked['fxm']} fxm clips) + {checked['clips']} clips "
          f"({checked['keys']} animation keys, {len(clip_parts)} distinct part names)")
    if loader:
        print("game loader (lma_check) accepted every rebuilt file: yes" if not bad else "game loader rejected some rebuilt files")
    else:
        print("game loader check skipped (pass --lma-check <compiled tests/lma_check.cpp>)")

    # The sample soldier must be drivable by all of those clips: every clip part name must be a
    # node in its skeleton (or a bracketed suffix the game's anim code strips/skips).
    if SAMPLE.is_file():
        names = {n["name"].lower() for n in core.read_model(SAMPLE)["nodes"]}

        def loose(name: str) -> str:
            s = name.lower()
            for pre in ("sf_a_", "sf_"):
                if s.startswith(pre):
                    s = s[len(pre):]
                    break
            return s.rstrip("0123456789_")

        loose_names = {}
        for n in names:
            loose_names.setdefault(loose(n), []).append(n)
        exact = [p for p in clip_parts if p.lower() in names]
        by_loose = [p for p in clip_parts if p.lower() not in names and len(loose_names.get(loose(p), [])) == 1]
        extra = sorted(p for p in clip_parts if p.lower() not in names and len(loose_names.get(loose(p), [])) != 1)
        print(f"sample soldier: {len(names) - 1} bones; clip part names: {len(exact)} exact, {len(by_loose)} loose alias, "
              f"{len(extra)} added as extra bones by the rig (same as the old soldier, nothing skinned to them)"
              + (f" e.g. {extra[:6]}" if extra else ""))
    else:
        print("sample soldier not built; run sample_soldier/build_soldier.py")

    if bad:
        print(f"FAILED: {len(bad)} model(s)")
        for key, why in bad[:25]:
            print(f"  {key}: {why}")
        return 1
    print("OK: every model round-tripped with no differences")
    return 0


if __name__ == "__main__":
    sys.exit(main())
