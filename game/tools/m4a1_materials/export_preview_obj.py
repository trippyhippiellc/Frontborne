#!/usr/bin/env python3
"""Export an LMA/OBJ game model to a plain OBJ for texture previews (no model edits)."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
if str(GAME / "devconsole") not in sys.path:
    sys.path.insert(0, str(GAME / "devconsole"))


def lma_to_obj(src: Path, dst: Path, unit_mm: float = 2.33, material_names=None):
    import sfcore as sfc
    m = sfc.read_model(src)
    materials = m.get("materials", [])
    out = ["# Frontborne M4A1 preview mesh (exported for texture preview only)"]
    body = []
    vi = 1
    for mi, mesh in enumerate(m.get("meshes", [])):
        for si, sub in enumerate(mesh.get("submeshes", [])):
            mat = materials[sub.get("material", 0)] if sub.get("material", 0) < len(materials) else {}
            mname = material_names[mi] if material_names and mi < len(material_names) else (mat.get("name") or f"mat{mi}_{si}")
            mname = "".join(ch if ch.isalnum() or ch in "_-." else "_" for ch in str(mname)) or f"mat{mi}_{si}"
            body.append(f"o part{mi}_{si}_{mname}")
            body.append(f"usemtl {mname}")
            verts = sub["vertices"]
            idx = sub["indices"]
            for t in range(0, len(idx) - 2, 3):
                corners = []
                for k in range(3):
                    v = verts[idx[t + k]]
                    p = v["pos"]; n = v["normal"]; u, vv = v.get("uv", (0.0, 0.0))
                    out.append(f"v {p[0] * unit_mm:.4f} {p[1] * unit_mm:.4f} {p[2] * unit_mm:.4f}")
                    out.append(f"vt {u:.6f} {1.0 - vv:.6f}")
                    out.append(f"vn {n[0]:.5f} {n[1]:.5f} {n[2]:.5f}")
                    corners.append(vi)
                    vi += 1
                a, b, c = corners
                body.append(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out + body) + "\n", encoding="utf-8")
    return dst


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--unit-mm", type=float, default=2.33)
    args = ap.parse_args(argv)
    lma_to_obj(Path(args.src), Path(args.dst), args.unit_mm)
    print("wrote", args.dst)


if __name__ == "__main__":
    main()
