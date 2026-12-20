#!/usr/bin/env python3
"""Renders studio previews of the six rebuilt Frontborne weapon remakes.

Outputs per gun into game/docs/previews/remakes/ (overridable with --previews):
  <id>_side.png                 clean right-side profile (muzzle right)
  <id>_three_quarter.png        front-right three-quarter
  <id>_rear_three_quarter.png   rear-right three-quarter
  <id>_first_person.png         camera on the iron-sight line behind the gun, crosshair on centre
  <id>_receiver.png             close-up of the receiver / action area
  <id>_compare.png              side-by-side at the same scale: old shipped-style low-poly
                                stand-in on the left, new remake on the right
  all_six_sheet.png             3 x 2 contact sheet of the six side views
  all_six_compare_sheet.png     3 x 2 contact sheet of the six comparison sheets

The renderer is remake_render.py (key + fill + rim lights, per-pixel specular highlights,
smooth normals, 2x supersampling, right-handed camera).  It reads the real generated LMA and
1024 atlas PNG.  There is no shipped game data pack in this workspace; the left side of each
comparison is the low-poly stand-in from the gun_zenith sample (the closest old-model render
in the repo), clearly labelled as a stand-in.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(HERE), str(GAME / "devconsole"), str(GAME / "tools" / "gunmodel")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gunlib as gl  # noqa: E402

import remake_render as rr  # noqa: E402
from remake_guns import GUNS, GUNS_BY_ID  # noqa: E402

OUT = HERE / "out"
PREVIEWS = GAME / "docs" / "previews" / "remakes"
COLORS = 256
VIEW_SIZE = (960, 640)
PAIR_PANEL = (760, 620)
SMALL = (470, 320)


def _save(path, w, h, rgba, colors=COLORS):
    gl.save_png_pal(path, rgba, w, h, colors=colors)
    return path.stat().st_size


def _side_camera(lo, hi, W, H, pad_top=74.0):
    return rr.fit_view(lo, hi, (0.0, 0.0, 1.0), W, H, fov=20.0, pad_top=pad_top, fill=0.92)


def _front_camera(lo, hi, W, H, pad_top=74.0):
    return rr.fit_view(lo, hi, (0.56, 0.28, 0.78), W, H, fov=21.0, pad_top=pad_top, fill=0.88)


def _rear_camera(lo, hi, W, H, pad_top=74.0):
    return rr.fit_view(lo, hi, (-0.56, 0.28, 0.78), W, H, fov=21.0, pad_top=pad_top, fill=0.88)


def _receiver_camera(lo, hi, meta, W, H, pad_top=74.0):
    rc = meta.get("receiver_center", [0.0, 0.0, 0.0])
    span = 150.0 if meta["length_mm"] > 300 else 58.0
    vspan = 82.0 if meta["length_mm"] > 300 else 54.0
    clo = (max(lo[0], rc[0] - span), rc[1] - vspan, rc[2] - 55.0)
    chi = (min(hi[0], rc[0] + span), rc[1] + vspan, rc[2] + 55.0)
    return rr.fit_view(clo, chi, (0.34, 0.24, 0.91), W, H, fov=20.0, pad_top=pad_top, fill=0.92)


def _fp_camera(lo, hi, sight_y, meta):
    y = sight_y
    # realistic eye relief behind the rear sight (or arm's length behind a pistol)
    eye_x = meta.get("fp_eye_x", lo[0] - 32.0)
    eye = (eye_x, y, 0.0)
    target = (hi[0], y, 0.0)
    fov = 52.0 if meta["length_mm"] > 300 else 44.0
    return eye, target, fov


def _render_view(sc, atlas, W, H, cam, title, sub, accent, ss, cross=False, pad_top=74.0):
    eye, target, fov = cam
    w, h, rgba, info = rr.render(sc, atlas, W, H, eye, target, fov=fov, ss=ss, pad_top=pad_top)
    rr.caption(rgba, w, h, title, sub, accent, bar=64)
    if cross:
        rr.crosshair(rgba, w, h, accent)
    return rgba, info


def render_gun(gid, out_dir, previews, size=VIEW_SIZE, ss=rr.SS_DEFAULT):
    meta = GUNS_BY_ID[gid]
    W, H = size
    src = Path(out_dir) / gid
    lma = src / f"sf_a_g_{gid}.lma"
    png = src / f"sf_a_g_{gid}_hi.png"
    scene, model = rr.load_scene(lma)
    atlas = rr.Atlas(png)
    st = {"triangles": sum(len(m["submeshes"][0]["indices"]) // 3 for m in model["meshes"]),
          "vertices": sum(len(m["submeshes"][0]["vertices"]) for m in model["meshes"])}
    lo, hi = scene.lo, scene.hi
    previews = Path(previews)
    previews.mkdir(parents=True, exist_ok=True)
    accent = tuple(meta["accent"])
    base = f"{st['triangles']} TRIS - {st['vertices']} VERTS - {meta['code']} - {meta['length_mm']:.0f} MM"
    sub = base + f" - SIGHT Y {meta['sight_y']:.0f} MM - ATLAS 1024"
    files = []

    jobs = [
        ("side", "RIGHT SIDE PROFILE", _side_camera(lo, hi, W, H), sub, False),
        ("three_quarter", "FRONT-RIGHT THREE-QUARTER", _front_camera(lo, hi, W, H), sub, False),
        ("rear_three_quarter", "REAR-RIGHT THREE-QUARTER", _rear_camera(lo, hi, W, H), sub, False),
        ("first_person", "FIRST-PERSON SIGHT LINE", None, "SIGHT LINE ON SCREEN CENTRE - " + base, True),
        ("receiver", "RECEIVER / ACTION CLOSE-UP", None, base + " - ROUNDED LOFTS AND EXTRUDED PROFILES", False),
    ]
    for key, label, cam, subline, cross in jobs:
        if key == "first_person":
            cam = _fp_camera(lo, hi, meta["sight_y"], meta)
        elif key == "receiver":
            cam = _receiver_camera(lo, hi, meta, W, H)
        rgba, info = _render_view(scene, atlas, W, H, cam, f"{meta['name']} - {label}", subline, accent, ss, cross=cross)
        path = previews / f"{gid}_{key}.png"
        nbytes = _save(path, W, H, rgba)
        files.append(path)
        print(f"  {gid} {key:<20} {W}x{H}  {nbytes / 1024:.0f} KiB  drawn {info['triangles_drawn']}")

    # side-by-side comparison, both panels rendered with the exact same camera and scale
    old = rr.old_proxy(gid)
    union = rr.Scene()
    union.lo = list(lo); union.hi = list(hi)
    union.union(old)
    PW, PH = PAIR_PANEL
    cam = rr.fit_view(union.lo, union.hi, (0.0, 0.0, 1.0), PW, PH, fov=20.0, pad_top=74.0, fill=0.91)
    ow, oh, orgba, _ = rr.render(old, atlas, PW, PH, cam[0], cam[1], fov=cam[2], ss=ss, pad_top=74.0)
    rr.caption(orgba, ow, oh, f"{meta['name']} - OLD LOW-POLY STAND-IN",
               "SHIPPED-STYLE PROXY (NO DATA PACK HERE) - SAME SCALE", (128, 134, 142), bar=64)
    nw, nh, nrgba, _ = rr.render(scene, atlas, PW, PH, cam[0], cam[1], fov=cam[2], ss=ss, pad_top=74.0)
    rr.caption(nrgba, nw, nh, f"{meta['name']} - NEW REMAKE",
               base + " - SAME SCALE AS THE LEFT PANEL", accent, bar=64)
    cw, ch, crgba = rr.hstack([(ow, oh, orgba), (nw, nh, nrgba)], gap=8)
    path = previews / f"{gid}_compare.png"
    nbytes = _save(path, cw, ch, crgba)
    files.append(path)
    print(f"  {gid} {'compare':<20} {cw}x{ch}  {nbytes / 1024:.0f} KiB")

    # small side view for contact sheets
    SW_, SH_ = SMALL
    cam_s = _side_camera(lo, hi, SW_, SH_, pad_top=44.0)
    sw, sh, srgba, _ = rr.render(scene, atlas, SW_, SH_, cam_s[0], cam_s[1], fov=cam_s[2], ss=ss, pad_top=44.0)
    rr.caption(srgba, sw, sh, f"{meta['name']} - {st['triangles']} TRIS",
               f"{meta['code']} - {meta['length_mm']:.0f} MM - {meta['sight_y']:.0f} MM SIGHT", accent,
               bar=44, title_scale=2)
    # small comparison for the compare contact sheet
    PW2, PH2 = SMALL
    cam2 = rr.fit_view(union.lo, union.hi, (0.0, 0.0, 1.0), PW2, PH2, fov=20.0, pad_top=44.0, fill=0.90)
    ow2, oh2, o2, _ = rr.render(old, atlas, PW2, PH2, cam2[0], cam2[1], fov=cam2[2], ss=ss, pad_top=44.0)
    nw2, nh2, n2, _ = rr.render(scene, atlas, PW2, PH2, cam2[0], cam2[1], fov=cam2[2], ss=ss, pad_top=44.0)
    # labels on the small pair
    rr.text(o2, ow2, oh2, 8, oh2 - 15, "OLD STAND-IN", 1, (210, 214, 220))
    rr.text(n2, nw2, nh2, 8, nh2 - 15, "NEW REMAKE", 1, accent)
    cw2, ch2, pair = rr.hstack([(ow2, oh2, o2), (nw2, nh2, n2)], gap=4)
    rr.caption(pair, cw2, ch2, f"{meta['name']} - OLD VS NEW", f"{meta['code']} - SAME SCALE", accent,
               bar=44, title_scale=2)
    return files, (sw, sh, bytes(srgba)), (cw2, ch2, bytes(pair))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT
    previews = Path(argv[argv.index("--previews") + 1]) if "--previews" in argv else PREVIEWS
    size = VIEW_SIZE
    if "--size" in argv:
        w, h = argv[argv.index("--size") + 1].lower().split("x")
        size = (int(w), int(h))
    ss = int(argv[argv.index("--ss") + 1]) if "--ss" in argv else rr.SS_DEFAULT
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""
    ids = [s for s in only.split(",") if s] if only else [g["id"] for g in GUNS]
    side_cells, pair_cells = [], []
    for gid in ids:
        if gid not in GUNS_BY_ID:
            raise SystemExit(f"unknown gun {gid!r}; choose from {', '.join(GUNS_BY_ID)}")
        print(f"{gid}:")
        _, small, pair = render_gun(gid, out, previews, size, ss)
        side_cells.append(small)
        pair_cells.append(pair)
    if "--no-sheet" not in argv and len(ids) == len(GUNS):
        rgba, W, H = rr.grid(side_cells, 3, gap=8)
        path = previews / "all_six_sheet.png"
        n = _save(path, W, H, rgba, colors=192)
        print(f"sheet: {W}x{H} {n / 1024:.0f} KiB -> {path}")
        rgba, W, H = rr.grid(pair_cells, 3, gap=8)
        path = previews / "all_six_compare_sheet.png"
        n = _save(path, W, H, rgba, colors=192)
        print(f"compare sheet: {W}x{H} {n / 1024:.0f} KiB -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
