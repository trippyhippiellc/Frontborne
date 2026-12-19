#!/usr/bin/env python3
"""Frontborne pure-Python model helper: summarize, edit and rebuild LMA / FXA / FXM files.

Python 3.12 standard library only.  Uses sfcore.py's reader (Shared/SF/Lma.cpp mirror) and
sfmodel.py's writer / comparer.

Command line:
  py -3 lma_tool.py summary    <file.lma|.fxa|.fxm> [...] [--brief] [--json]
  py -3 lma_tool.py export-json <file> <out.json>
  py -3 lma_tool.py rebuild    <in.json> <out.lma|.fxa|.fxm> [--kind LMA|FXA|FXM]
  py -3 lma_tool.py compare    <a.lma> <b.lma> [--tol 1e-5]
  py -3 lma_tool.py roundtrip  <file> [...] [--out DIR]   read -> JSON -> write -> read -> compare
  py -3 lma_tool.py clips      <motion_dir> [--csv out.csv]

Examples:
  py -3 lma_tool.py summary sf_c_delta_body.lma
  py -3 lma_tool.py export-json sf_c_delta_body.lma body.json
  <edit body.json: move a vertex, change a material name, ...>
  py -3 lma_tool.py rebuild body.json body_edited.lma
  py -3 lma_tool.py compare sf_c_delta_body.lma body_edited.lma
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import sfcore as core  # noqa: E402
import sfmodel as sm  # noqa: E402


def load(path) -> dict:
    return core.read_model(path)


def save(model: dict, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(sm.write_model(model))


def cmd_summary(argv) -> int:
    brief = "--brief" in argv
    as_json = "--json" in argv
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        print("usage: lma_tool.py summary <file> [...] [--brief] [--json]")
        return 2
    rc = 0
    for f in files:
        try:
            m = load(f)
            m["_name"] = Path(f).name
            if as_json:
                print(json.dumps({"file": str(f), "stats": core.model_stats(m),
                                  "bones": core.model_bones(m),
                                  "materials": [{"name": x["name"], "layers": x.get("layers", [])} for x in m["materials"]],
                                  "clip": ({"duration": sm.clip_duration(m), "frames": round(sm.clip_duration(m) * 30) + 1} if m.get("motion") else None)}, indent=1))
            else:
                print(sm.summarize_model(m, str(f), verbose=not brief))
                print()
        except Exception as exc:  # keep going over a list of files
            print(f"{f}: ERROR {exc}")
            rc = 1
    return rc


def cmd_export_json(argv) -> int:
    if len(argv) != 2:
        print("usage: lma_tool.py export-json <file> <out.json>")
        return 2
    m = load(argv[0])
    doc = sm.model_to_json(m)
    doc["source"] = str(argv[0])
    Path(argv[1]).write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {argv[1]} ({len(doc.get('nodes', []))} nodes, {len(doc.get('motion', []))} motion parts)")
    return 0


def cmd_rebuild(argv) -> int:
    args = [a for a in argv]
    kind = None
    if "--kind" in args:
        i = args.index("--kind")
        kind = args[i + 1].upper()
        del args[i:i + 2]
    if len(args) != 2:
        print("usage: lma_tool.py rebuild <in.json> <out.lma|.fxa|.fxm> [--kind LMA|FXA|FXM]")
        return 2
    doc = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    if kind:
        doc["kind"] = kind
    elif not doc.get("kind"):
        ext = Path(args[1]).suffix.lower()
        doc["kind"] = {".lma": "LMA", ".fxa": "FXA", ".fxm": "FXM"}.get(ext, "LMA")
    m = sm.model_from_json(doc)
    blob = sm.write_model(m)
    out = Path(args[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    s = core.model_stats(sm.read_model_bytes(blob))
    print(f"wrote {out} ({len(blob)} bytes, {s['kind']}: {s['nodes']} nodes, {s['vertices']} verts, {s['triangles']} tris, "
          f"{s['animations']} motion parts)")
    return 0


def cmd_compare(argv) -> int:
    tol = 1e-5
    if "--tol" in argv:
        i = argv.index("--tol")
        tol = float(argv[i + 1])
        del argv[i:i + 2]
    if len(argv) != 2:
        print("usage: lma_tool.py compare <a> <b> [--tol 1e-5]")
        return 2
    a, b = load(argv[0]), load(argv[1])
    res = sm.compare_models(a, b, tol=tol)
    s = res["summary"]
    print(f"nodes {s['nodes'][0]}/{s['nodes'][1]}  vertices {s['vertices'][0]}/{s['vertices'][1]}  "
          f"triangles {s['triangles'][0]}/{s['triangles'][1]}  materials {s['materials'][0]}/{s['materials'][1]}  "
          f"motion parts {s['motion_parts'][0]}/{s['motion_parts'][1]}  motion keys {s['motion_keys'][0]}/{s['motion_keys'][1]}")
    if res["same"]:
        print("SAME")
        return 0
    print(f"DIFFERENT ({len(res['diffs'])} differences shown, first 40):")
    for d in res["diffs"][:40]:
        print("  " + d)
    return 1


def cmd_roundtrip(argv) -> int:
    out_dir = None
    if "--out" in argv:
        i = argv.index("--out")
        out_dir = Path(argv[i + 1])
        del argv[i:i + 2]
    if not argv:
        print("usage: lma_tool.py roundtrip <file> [...] [--out DIR]")
        return 2
    rc = 0
    for f in argv:
        try:
            original_blob = Path(f).read_bytes()
            m0 = core.read_model_bytes(original_blob)
            # 1. the model data as editable JSON, 2. back to a model dict, 3. to bytes, 4. read again
            doc = sm.model_to_json(m0)
            doc = json.loads(json.dumps(doc))  # a real JSON trip (tuples -> lists)
            m1 = sm.model_from_json(doc)
            rebuilt = sm.write_model(m1)
            m2 = core.read_model_bytes(rebuilt)
            res = sm.compare_models(m0, m2)
            s = res["summary"]
            status = "OK" if res["same"] else "FAIL"
            print(f"{f}: {status}  nodes={s['nodes'][1]} bones  vertices={s['vertices'][1]}  triangles={s['triangles'][1]}  "
                  f"materials={s['materials'][1]}  motion parts={s['motion_parts'][1]}  motion keys={s['motion_keys'][1]}  "
                  f"({len(original_blob)} -> {len(rebuilt)} bytes)")
            if not res["same"]:
                rc = 1
                for d in res["diffs"][:20]:
                    print("   " + d)
            if out_dir is not None:
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / Path(f).name).write_bytes(rebuilt)
        except Exception as exc:
            print(f"{f}: ERROR {exc}")
            rc = 1
    return rc


def cmd_clips(argv) -> int:
    csv = None
    if "--csv" in argv:
        i = argv.index("--csv")
        csv = argv[i + 1]
        del argv[i:i + 2]
    if len(argv) != 1:
        print("usage: lma_tool.py clips <motion_dir> [--csv out.csv]")
        return 2
    root = Path(argv[0])
    files = []
    if root.is_dir() and (root / "Motion").is_dir():
        files = sorted((root / "Motion").glob("*.[Ll][Mm][Aa]"))
    elif root.is_dir() and root.name.lower() == "motion":
        files = sorted(root.glob("*.[Ll][Mm][Aa]"))
    else:
        print("Pass the Motion folder (extracted from force_001.sff, with the .lma clip files inside).")
        return 2
    rows = []
    for f in files:
        m = core.read_model_bytes(f.read_bytes())
        t = sm.clip_times(m)
        dur = t[-1]
        rows.append((f.stem.lower(), dur, round(dur * 30) + 1, len(m["motion"]),
                     sum(1 for p in m["motion"] if p.get("positions")), sum(1 for p in m["motion"] if p.get("rotations"))))
    print(f"{len(rows)} clips, {sum(r[2] for r in rows)} frames in total at 30 fps")
    for name, dur, fr, parts, npos, nrot in rows:
        print(f"  {name:<26s} {dur:7.3f} s  {fr:3d} frames  {parts:2d} parts  {npos:2d} pos  {nrot:2d} rot")
    if csv:
        Path(csv).write_text("clip,duration_s,frames_30fps,parts,pos_tracks,rot_tracks\n"
                             + "\n".join(f"{n},{d:.4f},{fr},{p},{np_},{nr}" for n, d, fr, p, np_, nr in rows) + "\n", encoding="utf-8")
        print(f"wrote {csv}")
    return 0


def main(argv) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, rest = argv[1], argv[2:]
    table = {"summary": cmd_summary, "export-json": cmd_export_json, "rebuild": cmd_rebuild,
             "compare": cmd_compare, "roundtrip": cmd_roundtrip, "clips": cmd_clips}
    if cmd not in table:
        print(__doc__)
        return 2
    return table[cmd](rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
