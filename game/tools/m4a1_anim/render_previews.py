#!/usr/bin/env python3
"""Render software preview sheets of the authored M4A1 clips.

  python3 game/tools/m4a1_anim/render_previews.py --sff <data>/weapon/weapon_001.sff
  python3 game/tools/m4a1_anim/render_previews.py --data <data folder> [--out DIR]

Uses the game/devconsole software rasteriser (sfrender) with m4lib's exact port of the first-
person presentation in GameWorld.cpp (view eye from .sfc, 56 deg view-model lens blending to
the world lens on ADS, flame-socket ADS shift, WeaponMotion) and flat palette colours.
Outputs PNGs into out/previews: hip idle, reload/draw/move/shoot frame strips, and ADS with
the engine's flame-socket shift next to the proposed sight-line shift.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(HERE), str(GAME / "devconsole")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import m4lib as ml  # noqa: E402
import sfrender as sr  # noqa: E402

OUT_CLIPS = HERE / "out" / "clips"
OUT_PREVIEWS = HERE / "out" / "previews"


def find_sff(data_dir: str | None, sff: str | None) -> Path:
    if sff:
        return Path(sff)
    if data_dir:
        base = Path(data_dir)
        for cand in (base / "weapon" / "weapon_001.sff", base / "data" / "weapon" / "weapon_001.sff",
                     base / "bin" / "weapon" / "weapon_001.sff"):
            if cand.is_file():
                return cand
        hits = sorted(base.glob("**/weapon_001.sff"))
        if hits:
            return hits[0]
    raise SystemExit("render_previews: pass --sff or --data (weapon_001.sff not found)")


def settle_wmot(steps: int, inp: dict | None = None) -> ml.WeaponMotion:
    wm = ml.WeaponMotion()
    for _ in range(steps):
        wm.update(inp or {}, 1.0 / 120.0)
    return wm


def snapshot_after(total: float, key: str, times: list[float]) -> list[dict]:
    """WeaponMotion snapshots at the requested times for a one-shot timer (reload / draw)."""
    wm = ml.WeaponMotion()
    step = 1.0 / 120.0
    tc = 0.0
    targets = sorted(times)
    si = 0
    out = []
    while si < len(targets):
        if tc >= targets[si] - 1e-9:
            out.append(wm.pose())
            si += 1
            continue
        wm.update({key + "_left": max(0.0, total - tc), key + "_total": total}, step)
        tc += step
    return out


def snapshots_shoot(times: list[float]) -> list[dict]:
    wm = ml.WeaponMotion()
    wm.kick(0.38, 0.0, 1, 0.0, False)
    step = 1.0 / 240.0
    tc = 0.0
    targets = sorted(times)
    si = 0
    out = []
    while si < len(targets):
        if tc >= targets[si] - 1e-9:
            out.append(wm.pose())
            si += 1
            continue
        wm.update({}, step)
        tc += step
    return out


def render(assets, model, clip, t, pose, width, height, ads=0.0, sight=ml.SOCKET_FLAME):
    wm = ml.WeaponMotion()
    wm.last = pose
    res, _info = ml.render_fp_frame(assets, model, clip, t, wm, ads=ads, width=width, height=height,
                                    sight_name=sight)
    return res[0], res[1], res[2]


def save_sheet(path: Path, imgs, cols: int, gap: int = 4):
    if not imgs:
        return
    w, h = imgs[0][0], imgs[0][1]
    rows = (len(imgs) + cols - 1) // cols
    W = cols * w + (cols - 1) * gap
    H = rows * h + (rows - 1) * gap
    canvas = bytearray(bytes((15, 17, 20, 255)) * (W * H))
    for i, (iw, ih, px) in enumerate(imgs):
        x0 = (i % cols) * (w + gap)
        y0 = (i // cols) * (h + gap)
        for y in range(ih):
            dst = ((y0 + y) * W + x0) * 4
            canvas[dst:dst + iw * 4] = px[y * iw * 4:(y + 1) * iw * 4]
    sr.save_png(str(path), W, H, bytes(canvas))
    print(f"wrote {path.name} ({W}x{H}, {len(imgs)} frames)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sff", default="")
    ap.add_argument("--data", default="")
    ap.add_argument("--clips", default=str(OUT_CLIPS))
    ap.add_argument("--out", default=str(OUT_PREVIEWS))
    a = ap.parse_args(argv)
    sff = find_sff(a.data or None, a.sff or None)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    clips_dir = Path(a.clips)
    assets = ml.WeaponAssets([sff])
    model = assets.load_merged()
    clips = {act: ml.read_clip_bytes((clips_dir / f"sf_a_m_m4a1_{act}.LMA").read_bytes())
             for act in ml.ALL_AUTHORED}

    idle_pose = settle_wmot(120).pose()
    run_pose = settle_wmot(120, {"speed": 385.0, "forward_speed": 385.0, "on_ground": True}).pose()
    ads_pose = settle_wmot(150, {"ads": 1.0}).pose()

    # 01 hip idle
    img = render(assets, model, clips["idle"], 0.0, idle_pose, 640, 360)
    sr.save_png(str(out / "01_hip_idle.png"), img[0], img[1], img[2])
    print("wrote 01_hip_idle.png")

    # 02 reload strip
    times = [0.30, 0.55, 0.75, 1.00, 1.35, 1.50, 1.65, 1.75, 1.85, 2.00, 2.15, 2.35]
    poses = snapshot_after(ml.M4A1_RELOAD_TIME, "reload", times)
    save_sheet(out / "02_reload_strip.png",
               [render(assets, model, clips["reload"], t, p, 400, 225) for t, p in zip(times, poses)], 4)

    # 03 draw strip
    times = [0.00, 0.12, 0.24, 0.36, 0.48, 0.55]
    poses = snapshot_after(ml.M4A1_DRAW_TIME, "draw", times)
    save_sheet(out / "03_draw_strip.png",
               [render(assets, model, clips["draw"], t, p, 400, 225) for t, p in zip(times, poses)], 3)

    # 04 move strip
    times = [0.00, 0.15, 0.30, 0.45]
    save_sheet(out / "04_move_strip.png",
               [render(assets, model, clips["move"], t, run_pose, 400, 225) for t in times], 4)

    # 05 shoot strip
    times = [0.00, 0.033, 0.067, 0.10, 0.14, 0.20]
    poses = snapshots_shoot(times)
    save_sheet(out / "05_shoot_strip.png",
               [render(assets, model, clips["shoot"], t, p, 400, 225) for t, p in zip(times, poses)], 3)

    # 06 engine ADS (flame socket) vs 07 proposed sight-line ADS
    img = render(assets, model, clips["idle"], 0.0, ads_pose, 640, 360, ads=1.0, sight=ml.SOCKET_FLAME)
    sr.save_png(str(out / "06_ads_engine_flame.png"), img[0], img[1], img[2])
    print("wrote 06_ads_engine_flame.png")
    img = render(assets, model, clips["idle"], 0.0, ads_pose, 640, 360, ads=1.0, sight=ml.SOCKET_DOT)
    sr.save_png(str(out / "07_ads_proposed_sightline.png"), img[0], img[1], img[2])
    print("wrote 07_ads_proposed_sightline.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
