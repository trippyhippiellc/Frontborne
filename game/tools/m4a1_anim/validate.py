#!/usr/bin/env python3
"""Validate the authored M4A1 clips, new-model compatibility and override archive.

  python3 game/tools/m4a1_anim/validate.py
  python3 game/tools/m4a1_anim/validate.py --sff <data>/weapon/weapon_001.sff
  python3 game/tools/m4a1_anim/validate.py --archive game/tools/m4a1_anim/out/weapon_903.sff

No game data is required for the clip and manifest checks.  With --sff (the shipped
weapon_001.sff or any archive holding bhw/sf_a_m4a1/*) it also checks first-person
presentation: reload readability under the engine's WeaponMotion reload hold, the ADS
flame-socket shift, and the sight-line offset.  Exit code is nonzero on any failure.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(HERE), str(GAME / "devconsole")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import author as au  # noqa: E402
import m4lib as ml  # noqa: E402
import sfcore  # noqa: E402

DEFAULT_CLIPS = HERE / "out" / "clips"
DEFAULT_MANIFEST = GAME / "assets" / "m4a1" / "m4a1_manifest.json"
NEW_PARTS = [au.NEW_GUN_ROOT] + list(au.NEW_GUN_BIND)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clips", default=str(DEFAULT_CLIPS))
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--sff", default="", help="shipped weapon archive for presentation metrics")
    ap.add_argument("--archive", default="", help="weapon_903.sff to verify")
    ap.add_argument("--lma-check", default="", help="optional upstream lma_check binary")
    ap.add_argument("--json", action="store_true", help="also print a JSON report")
    a = ap.parse_args(argv)
    clips_dir = Path(a.clips)
    checks = failures = 0
    report: dict = {"clips": {}, "metrics": {}}

    def check(ok, what, detail=""):
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
            print(f"  [FAIL] {what}" + (f" ({detail})" if detail else ""))
        else:
            print(f"  [ok]   {what}" + (f" ({detail})" if detail else ""))
        return ok

    # 1. Format, part coverage, durations, loop closure.
    parsed = {}
    base_names = set(au.BASE)
    for action in ml.ALL_AUTHORED:
        path = clips_dir / f"sf_a_m_m4a1_{action}.LMA"
        if not check(path.is_file(), f"{action}: clip file exists"):
            continue
        blob = path.read_bytes()
        check(blob[:7] == b"LMA \x01\x01\x00", f"{action}: LMA header")
        try:
            clip = sfcore.read_model_bytes(blob)
        except Exception as e:  # noqa: BLE001
            check(False, f"{action}: parses with the project LMA reader", str(e))
            continue
        parsed[action] = clip
        names = {p["name"] for p in clip.get("motion", [])}
        dur = ml.clip_duration(clip)
        check(abs(dur - ml.CLIP_DURATIONS[action]) < 0.035, f"{action}: duration {dur:.3f}s",
              f"expected {ml.CLIP_DURATIONS[action]:.2f}s")
        missing = sorted(base_names - names)
        check(not missing, f"{action}: all {len(base_names)} shipped rig parts present",
              f"missing {missing[:4]}" if missing else "")
        miss_new = [n for n in NEW_PARTS if n not in names]
        check(not miss_new, f"{action}: new-model nodes present ({len(NEW_PARTS)})",
              f"missing {miss_new}" if miss_new else "")
        if action in ml.LOOPING:
            p0, p1 = ml.sample_local(clip, 0.0), ml.sample_local(clip, dur)
            dpos = max(max(abs(p1[n][0][k] - p0[n][0][k]) for k in range(3)) for n in p0)
            drot = max(1.0 - abs(sum(p1[n][1][k] * p0[n][1][k] for k in range(4))) for n in p0)
            check(dpos < 1e-3 and drot < 1e-5, f"{action}: loop closes",
                  f"dpos={dpos:.2g} raw, drot={drot:.2g}")
        report["clips"][action] = {"duration": round(dur, 3), "parts": len(names),
                                   "tracked": sum(1 for p in clip["motion"] if p["positions"] or p["rotations"])}

    # 2. Reload part travel and hand attachment (in gun-body space, raw units).
    if "reload" in parsed:
        rel = parsed["reload"]

        def P_at(t):
            return {n: {"pos": list(v[0]), "rot": list(v[1])} for n, v in ml.sample_local(rel, t).items()}

        p0 = P_at(0.0)
        mag0 = p0[ml.MAGAZINE]["pos"]
        ch0 = p0[ml.CHARGING_HANDLE]["pos"]
        p_drop = P_at(1.0)
        p_seat = P_at(0.55)
        p_charge = P_at(1.86)
        mag_drop = mag0[1] - p_drop[ml.MAGAZINE]["pos"][1]
        charge_pull = ch0[0] - p_charge[ml.CHARGING_HANDLE]["pos"][0]
        check(mag_drop > 100.0, "reload: magazine drops clear (>100 raw = 23 cm)", f"{mag_drop:.1f} raw")
        check(charge_pull > 28.0, "reload: charging handle pulls back (>28 raw = 6.5 cm)", f"{charge_pull:.1f} raw")
        palm = au.chain_point(p_seat, au.PALM_CHAIN)
        mag_pos = p_seat[ml.MAGAZINE]["pos"]
        dist = math.dist(palm, mag_pos)
        check(dist < 45.0, "reload: support hand rides the magazine at t=0.55", f"palm-mag {dist:.1f} raw")
        hp0 = P_at(0.0)
        hp1 = P_at(2.4)
        check(max(abs(hp1[ml.RIGHT_ROOT]["pos"][k] - hp0[ml.RIGHT_ROOT]["pos"][k]) for k in range(3)) < 1e-4,
              "reload: root compensation returns to identity at 2.4 s")
        worst = 0.0
        for t in (0.2, 0.55, 0.9, 1.3, 1.75, 2.1):
            off, pitch, yaw, roll = au.reload_wmot_parts(t)
            Lw = ml.wmot_matrix({"offset": list(off), "pitch": pitch, "yaw": yaw, "roll": roll})
            toff, tp, ty, tr = au.reload_target_parts(t)
            Lt = ml.wmot_matrix({"offset": list(toff), "pitch": tp, "yaw": ty, "roll": tr})
            C = ml.sm.m_mul(Lt, ml.sm.m_inverse_rigid(Lw))
            pos, rot = ml.camera_matrix_to_root_pose(C)
            got_pos, got_rot = au.reload_root_compensation(t)
            worst = max(worst, max(abs(pos[k] - got_pos[k]) for k in range(3)),
                        max(abs(rot[k] - got_rot[k]) for k in range(4)))
        check(worst < 1e-5, "reload: root compensation matches the designed hold", f"max {worst:.2g}")

    # 3. New production model compatibility (manifest on main and clip tracks).
    manifest_path = Path(a.manifest)
    if manifest_path.is_file():
        man = json.loads(manifest_path.read_text(encoding="utf-8"))
        comp = man.get("component_bones", {})
        bad = []
        for name, bind in au.NEW_GUN_BIND.items():
            got = comp.get(name)
            if got is None or max(abs(float(got[k]) - bind[k]) for k in range(3)) > 0.02:
                bad.append(f"{name}: clip {bind} vs manifest {got}")
        check(not bad, "new model: component bone bind positions match m4a1_manifest.json",
              "; ".join(bad[:3]))
        nodes = man.get("nodes", [])
        check(nodes[:3] == ["SF_B_root", "flame", "cartridge"],
              "new model: manifest nodes are SF_B_root/flame/cartridge")
        if "idle" in parsed:
            P0 = {n: {"pos": list(v[0]), "rot": list(v[1])}
                  for n, v in ml.sample_local(parsed["idle"], 0.0).items()}
            W = au._world_chain(P0, au.RIGHT_CHAIN)
            want = ml.sm.m_point(W, au.NEW_GUN_ALIGN)
            got = P0[au.NEW_GUN_ROOT]["pos"]
            d = max(abs(got[k] - want[k]) for k in range(3))
            check(d < 0.02, "new model: clip SF_B_root rides the shipped gun body at idle",
                  f"delta {d:.3f} raw; root {[round(x, 1) for x in got]}")
            W3 = ((W[0][0], W[0][1], W[0][2]), (W[1][0], W[1][1], W[1][2]), (W[2][0], W[2][1], W[2][2]))
            q = ml.quat_from_mat(W3)
            dq = 1.0 - abs(sum(q[k] * P0[au.NEW_GUN_ROOT]["rot"][k] for k in range(4)))
            check(dq < 1e-4, "new model: clip SF_B_root rotation matches the shipped gun body",
                  f"dq {dq:.2g}")
        if "reload" in parsed:
            Pr = {n: {"pos": list(v[0]), "rot": list(v[1])}
                  for n, v in ml.sample_local(parsed["reload"], 1.0).items()}
            dy = au.NEW_GUN_BIND["FB_M4_mag"][1] - Pr["FB_M4_mag"]["pos"][1]
            check(dy > 100.0, "new model: FB_M4_mag drops with the magazine", f"{dy:.1f} raw")
            Pc = {n: {"pos": list(v[0]), "rot": list(v[1])}
                  for n, v in ml.sample_local(parsed["reload"], 1.86).items()}
            dx = au.NEW_GUN_BIND["FB_M4_charge"][0] - Pc["FB_M4_charge"]["pos"][0]
            check(dx > 20.0, "new model: FB_M4_charge pulls back with the charging handle", f"{dx:.1f} raw")
        if "shoot" in parsed:
            Ps = {n: {"pos": list(v[0]), "rot": list(v[1])}
                  for n, v in ml.sample_local(parsed["shoot"], 0.034).items()}
            bdx = au.NEW_GUN_BIND["FB_M4_bolt"][0] - Ps["FB_M4_bolt"]["pos"][0]
            q0 = ml.sample_local(parsed["shoot"], 0.0)["FB_M4_trigger"][1]
            q1 = Ps["FB_M4_trigger"]["rot"]
            check(bdx > 6.0 and 1.0 - abs(sum(q0[k] * q1[k] for k in range(4))) > 1e-4,
                  "new model: bolt cycles and trigger pulls on fire", f"bolt {bdx:.1f} raw")
    else:
        print(f"  [skip] new model manifest not found: {manifest_path}")

    # 4. Presentation metrics on the shipped model (optional, needs weapon archive).
    metrics = {}
    if a.sff:
        try:
            A = ml.WeaponAssets([a.sff])
            model = A.load_merged()
        except Exception as e:  # noqa: BLE001
            check(False, "shipped data: M4A1 pieces load from archive", str(e))
            model = None
        if model is not None:
            eye = ml.EYE_RAW_DEFAULT
            m = ml.measured_metrics(model, ml.read_clip_bytes(A.find_clip("idle")), 0.0)
            fl = m["engine_cm"][ml.SOCKET_FLAME]
            dot = m["engine_cm"].get(ml.SOCKET_DOT)
            shift = (-fl[0], -fl[1], 8.0)
            if dot:
                dot_after = [dot[k] + shift[k] for k in range(3)]
                metrics["ads_flame_centered_dot_offset_cm"] = [round(x, 2) for x in dot_after]
                metrics["ads_sight_above_bore_cm"] = round(dot[1] - fl[1], 2)
                check(abs(dot_after[0]) < 0.5 and abs(dot_after[1] - (dot[1] - fl[1])) < 1e-6,
                      "ADS: engine flame-socket shift centres the bore, not the sight line",
                      f"rear-sight socket lands {dot_after[1]:+.2f} cm above centre, {dot_after[0]:+.2f} cm across")
                check(abs(dot[1] - fl[1]) > 2.0,
                      "ADS: sight line sits above bore (engine C++ fix needed; see README)",
                      f"{dot[1] - fl[1]:+.2f} cm")
            if "reload" in parsed:
                rel = parsed["reload"]
                idx = {n["name"]: i for i, n in enumerate(model["nodes"])}
                for t in (0.55, 1.86):
                    W = ml.sm.sample_pose(model["nodes"], rel, t)
                    off, pitch, yaw, roll = au.reload_wmot_parts(t)
                    Lw = ml.wmot_matrix({"offset": list(off), "pitch": pitch, "yaw": yaw, "roll": roll})

                    def final_cam(name):
                        p = ml.sm.m_point(W[idx[name]], (0, 0, 0))
                        return ml.sm.m_point(Lw, ml.raw_to_cam(p, eye))

                    mag = final_cam(ml.MAGAZINE)
                    palm = final_cam("SF_B_hand_left_16")
                    charge = final_cam(ml.CHARGING_HANDLE)
                    hfov = math.radians(80.0)  # hip fov_x
                    check(mag[2] > 15.0 and abs(mag[0]) < mag[2] * math.tan(hfov / 2) and abs(mag[1]) < mag[2] * 0.65,
                          f"reload t={t}: magazine inside the hip-fire frame",
                          f"cam cm {[round(x, 1) for x in mag]}")
                    if t < 1.0:
                        check(abs(palm[0]) < palm[2] * math.tan(hfov / 2) and abs(palm[1]) < palm[2] * 0.65,
                              "reload t=0.55: support hand inside the frame",
                              f"cam cm {[round(x, 1) for x in palm]}")
                    else:
                        check(abs(charge[0]) < charge[2] * math.tan(hfov / 2) and abs(charge[1]) < charge[2] * 0.65,
                              "reload t=1.86: charging handle inside the frame",
                              f"cam cm {[round(x, 1) for x in charge]}")
                    metrics[f"reload_t{t}"] = {"mag_cm": [round(x, 2) for x in mag],
                                               "palm_cm": [round(x, 2) for x in palm],
                                               "charge_cm": [round(x, 2) for x in charge]}
        report["metrics"] = metrics

    # 5. Override archive (if built).
    arch_path = Path(a.archive) if a.archive else None
    if arch_path:
        if check(arch_path.is_file(), "archive exists"):
            rows = {ml.norm_key(k): b for k, b in sfcore.read_archive_all(arch_path)}
            expected = {f"bhw/sf_a_m4a1/sf_a_m_m4a1_{x}.lma".lower() for x in ml.ALL_AUTHORED}
            expected.add("bhw/sf_a_m4a1/sf_a_m4a1.sfm")
            check(set(rows) == expected, "archive holds exactly the 7 clips + .sfm", f"{len(rows)} entries")
            same = all(rows.get(f"bhw/sf_a_m4a1/sf_a_m_m4a1_{x}.lma".lower()) ==
                       (clips_dir / f"sf_a_m_m4a1_{x}.LMA").read_bytes()
                       for x in ml.ALL_AUTHORED if x in parsed)
            check(same, "archive clip bytes equal out/clips")
            sfm = rows.get("bhw/sf_a_m4a1/sf_a_m4a1.sfm")
            ok_sfm = bool(sfm) and sfm[:4] == len(ml.ALL_AUTHORED).to_bytes(4, "little")
            check(ok_sfm, "archive .sfm lists the authored clips")
            check(not any(".sfc" in k or "sf_a_g_m4a1" in k for k in rows),
                  "archive leaves gun mesh, texture and .sfc to the shipped/weapon_902.sff archives")

    # 6. Optional upstream loader check.
    if a.lma_check and Path(a.lma_check).is_file():
        pats = [str(clips_dir / f"sf_a_m_m4a1_{x}.LMA") for x in ml.ALL_AUTHORED
                if (clips_dir / f"sf_a_m_m4a1_{x}.LMA").is_file()]
        res = subprocess.run([a.lma_check] + pats, capture_output=True, text=True)
        out = res.stdout
        ok = res.returncode == 0 and out.count("OK") == len(pats) and "motion=60" in out
        check(ok, "upstream Shared/SF/Lma.cpp loader reads all clips (motion=60)", f"return {res.returncode}")

    print(f"{checks} checks, {failures} failures")
    if a.json:
        report["checks"] = checks
        report["failures"] = failures
        print(json.dumps(report, indent=1))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
