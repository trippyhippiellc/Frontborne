#!/usr/bin/env python3
"""Previews for the Frontborne soldier sample v3 and its operator looks.

Pure-Python software renderer (../sfrender.py): larger frames, full colour, neutral studio
lighting (camera-relative key light, no colour cast) and a flat mid-grey backdrop, so the
model and its textures can be judged on their own.  Each PNG is written under a byte budget
(full colour first, then palette-quantized) so the committed previews stay small.

    python3 render_previews_v3.py [--look all|standard|recon|heavy|urban] [--size 480x700]
                                  [--supersample 2] [--budget 50000] [--views front,three_quarter]

Outputs: preview/<look>_front.png, preview/<look>_three_quarter.png (committed) and the
standard look also gets a head close-up preview/<look>_head.png.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

from v3_lib import DEV, HERE, core, save_png_budget

if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))
import sfrender as rd  # noqa: E402

import build_v3 as bv  # noqa: E402
import v3_body as body  # noqa: E402

BG = (126, 128, 132)          # mid-grey studio backdrop
AMBIENT, DIFFUSE, RIM = 0.40, 0.62, 0.14

# camera eye / target in model units (+Y up, model faces -Z)
VIEWS = {
    "front": ((-18.0, 190.0, -600.0), (-6.0, 184.0, -20.0), 33.0),
    "three_quarter": ((330.0, 214.0, -520.0), (-6.0, 184.0, -20.0), 33.0),
    "side": ((620.0, 190.0, -10.0), (-6.0, 182.0, -30.0), 33.0),
    "back": ((60.0, 196.0, 600.0), (-6.0, 184.0, -20.0), 33.0),
    "head": ((-42.0, 340.0, -236.0), (-11.0, 327.0, -54.0), 30.0),
}


def _norm(v):
    l = math.sqrt(sum(c * c for c in v)) or 1.0
    return (v[0] / l, v[1] / l, v[2] / l)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def view_light(eye, target, key=(-0.38, 0.72, -0.58)):
    """Put the key light in camera space (upper-left, in front of the model) for any view."""
    fwd = _norm((target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]))
    right = _norm(_cross((0.0, 1.0, 0.0), fwd))
    up = _cross(fwd, right)
    kx, ky, kz = key
    return (right[0] * kx + up[0] * ky + fwd[0] * kz,
            right[1] * kx + up[1] * ky + fwd[1] * kz,
            right[2] * kx + up[2] * ky + fwd[2] * kz)


def render_look(look, out_dir, views, size, supersample, budget, only_missing=False):
    cfg = body.LOOKS[look]
    ldir = bv.look_dir(look)
    model_path = ldir / f"{cfg['model']}.lma"
    if not model_path.is_file():
        raise SystemExit(f"{model_path} missing; run build_v3.py --look {look} first")
    model = core.read_model(model_path)
    tex = rd.TextureSet([ldir, bv.SHARED_DIR])
    item = rd.RenderItem(model, tex)
    W, H = size
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name in views:
        eye, tgt, fov = VIEWS[name]
        dst = out_dir / f"{look}_{name}.png"
        if only_missing and dst.is_file():
            written.append(str(dst))
            continue
        t0 = time.time()
        w, h, rgba, _ = rd.render_scene([item], W, H, eye, tgt, fov, bg_top=BG, bg_bottom=BG,
                                        light=view_light(eye, tgt), ambient=AMBIENT, diffuse=DIFFUSE,
                                        rim=RIM, supersample=supersample)
        nbytes, mode = save_png_budget(dst, w, h, rgba, budget=budget)
        print(f"  {dst.relative_to(HERE)}  {w}x{h}  {nbytes / 1024:.0f} KB ({mode})  {time.time() - t0:.1f} s", flush=True)
        written.append(str(dst))
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--look", default="all")
    ap.add_argument("--size", default="480x700")
    ap.add_argument("--supersample", type=int, default=2)
    ap.add_argument("--budget", type=int, default=50000)
    ap.add_argument("--views", default="")
    ap.add_argument("--only-missing", action="store_true")
    args = ap.parse_args(argv)
    W, H = (int(x) for x in args.size.lower().split("x"))
    looks = list(body.LOOK_ORDER) if args.look == "all" else [args.look]
    out_dir = HERE / "preview"
    for look in looks:
        views = args.views.split(",") if args.views else body_views(look)
        written = render_look(look, out_dir, views, (W, H), args.supersample, args.budget, args.only_missing)
        # keep each look manifest's preview list in step with what exists
        mpath = bv.look_dir(look) / "manifest.json"
        if mpath.is_file():
            import json
            m = json.loads(mpath.read_text(encoding="utf-8"))
            rel = "../../preview/" if look != "standard" else "preview/"
            m["previews"] = [rel + f"{look}_{v}.png" for v in body_views(look)
                             if (out_dir / f"{look}_{v}.png").is_file()]
            mpath.write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
    bv.write_root_manifest()
    return 0


def body_views(look):
    return ["front", "three_quarter", "head"] if look == "standard" else ["front", "three_quarter"]


if __name__ == "__main__":
    sys.exit(main())
