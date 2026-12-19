#!/usr/bin/env python3
"""End-to-end check of the Blender pipeline on the PIPELINE TEST asset.

Plain Python 3 driver; it starts Blender headless for each step:
  make test asset -> validate scene -> export LMA -> validate LMA -> optional game loader
  -> render 7 views + sheet -> re-import -> re-export -> compare round trip
  -> export a clip from an action -> pack a weapon archive on a synthetic data folder.

Run from the repo root:
  python3 game/tools/blender_pipeline/check_pipeline.py --blender /path/to/blender --lma-check /path/to/lma_check

  --blender   Blender 4.x executable (default: "blender" on PATH).
  --lma-check optional binary built from Shared/SF/Lma.cpp (game/devconsole/tests/lma_check.cpp);
              when given, every .lma written here is read by the game's own loader.
  --out       build folder (default: game/tools/blender_pipeline/build, not committed).
  --keep      keep the build folder (it is kept anyway; use --out to choose another place).
  --quick     skip the renders (faster, geometry/format checks only).

The build folder is a build artifact: do not commit it.  The small sample LMA and sheet
under game/tools/blender_pipeline/test_asset/ are the committed copy of this run's output.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DEV = REPO / "game" / "devconsole"
for _p in (str(HERE), str(DEV)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fb_common as fc  # noqa: E402
import fb_lma as fl  # noqa: E402
import sfcore as sfc  # noqa: E402


def run(cmd, title, cwd=None, expect=0):
    print(f"\n>>> {title}\n    " + " ".join(str(c) for c in cmd))
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd or REPO), capture_output=True, text=True)
    tail = (p.stdout + p.stderr).strip().splitlines()
    for line in tail[-14:]:
        print("    " + line)
    if p.returncode != expect:
        print(f"FAILED: {title} (exit {p.returncode})")
        raise SystemExit(1)
    return p


def blender_cmd(blender, script, args, blend=None, factory=False):
    cmd = [blender, "-b", "--python-exit-code", "1"]
    if factory:
        cmd.append("--factory-startup")
    if blend:
        cmd.append(str(blend))
    cmd += ["--python", str(script), "--"] + [str(a) for a in args]
    return cmd


def compare_models(a, b, tol=1e-3):
    """Round-trip comparison of two LMA model dicts (positions, normals, UVs, topology, nodes)."""
    problems = []
    for key in ("nodes", "materials", "meshes"):
        if len(a.get(key, [])) != len(b.get(key, [])):
            problems.append(f"{key}: {len(a.get(key, []))} != {len(b.get(key, []))}")
    if fl.triangle_count(a) != fl.triangle_count(b):
        problems.append(f"triangles: {fl.triangle_count(a)} != {fl.triangle_count(b)}")
    if fl.vertex_count(a) != fl.vertex_count(b):
        problems.append(f"vertices: {fl.vertex_count(a)} != {fl.vertex_count(b)}")
    wa, _ = fl.node_world(a)
    wb, _ = fl.node_world(b)
    if len(a.get("nodes", [])) == len(b.get("nodes", [])):
        for i, (na, nb) in enumerate(zip(a["nodes"], b["nodes"])):
            if na["name"] != nb["name"]:
                problems.append(f"node {i}: name {na['name']!r} != {nb['name']!r}")
            pa = wa[i][3]
            pb = wb[i][3]
            if any(abs(pa[c] - pb[c]) > tol for c in range(3)):
                problems.append(f"node {na['name']}: position {tuple(round(x, 4) for x in pa[:3])} != "
                                f"{tuple(round(x, 4) for x in pb[:3])}")

    def vertices_of(m):
        out = []
        for mesh in m.get("meshes", []):
            for sub in mesh.get("submeshes", []):
                for v in sub.get("vertices", []):
                    out.append((tuple(float(c) for c in v["pos"]), tuple(float(c) for c in v["normal"]),
                                tuple(float(c) for c in v["uv"])))
        return out

    va, vb = vertices_of(a), vertices_of(b)
    if len(va) != len(vb):
        problems.append(f"vertex tables differ in size: {len(va)} != {len(vb)}")
    else:
        from collections import defaultdict
        cell = 1.0
        grid = defaultdict(list)
        for j, (p, _n, _uv) in enumerate(vb):
            grid[(math.floor(p[0] / cell), math.floor(p[1] / cell), math.floor(p[2] / cell))].append(j)
        used = [False] * len(vb)
        unmatched_a = 0
        for p, n, uv in va:
            k = (math.floor(p[0] / cell), math.floor(p[1] / cell), math.floor(p[2] / cell))
            hit = False
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for j in grid.get((k[0] + dx, k[1] + dy, k[2] + dz), ()):
                            if used[j]:
                                continue
                            p2, n2, uv2 = vb[j]
                            if (abs(p[0] - p2[0]) <= 0.05 and abs(p[1] - p2[1]) <= 0.05 and abs(p[2] - p2[2]) <= 0.05
                                    and (n[0] * n2[0] + n[1] * n2[1] + n[2] * n2[2]) >= 0.999
                                    and abs(uv[0] - uv2[0]) <= 3e-3 and abs(uv[1] - uv2[1]) <= 3e-3):
                                used[j] = True
                                hit = True
                                break
                        if hit:
                            break
                    if hit:
                        break
                if hit:
                    break
            if not hit:
                unmatched_a += 1
        if unmatched_a or not all(used):
            problems.append(f"vertex match: {unmatched_a} of {len(va)} vertices of A have no match in B; "
                            f"{used.count(False)} vertices of B left over (tolerances: pos 0.05 unit, normal dot 0.999, uv 0.003)")
    for tag, m in (("A", a), ("B", b)):
        if sum(1 for x in (a if tag == "A" else b).get("meshes", []) for s in x.get("submeshes", [])
               for v in s.get("vertices", []) if v.get("normal", (0, 0, 0)) != (0, 0, 0)) == 0:
            problems.append(f"{tag}: no vertices with normals")
    layers_a = [m.get("layers", [])[0] if m.get("layers") else "" for m in a.get("materials", [])]
    layers_b = [m.get("layers", [])[0] if m.get("layers") else "" for m in b.get("materials", [])]
    if layers_a != layers_b:
        problems.append(f"material layers {layers_a} != {layers_b}")
    parts_a = [mesh.get("node") for mesh in a.get("meshes", [])]
    parts_b = [mesh.get("node") for mesh in b.get("meshes", [])]
    if len(parts_a) != len(parts_b):
        problems.append(f"parts: {len(parts_a)} != {len(parts_b)}")
    if [len(m.get("submeshes", [])) for m in a.get("meshes", [])] != [len(m.get("submeshes", [])) for m in b.get("meshes", [])]:
        problems.append("submesh counts differ")
    return problems


def main():
    ap = argparse.ArgumentParser(description="End-to-end check of game/tools/blender_pipeline")
    ap.add_argument("--blender", default="blender", help="Blender 4.x executable")
    ap.add_argument("--lma-check", default="", help="optional game loader binary (lma_check)")
    ap.add_argument("--out", default=str(HERE / "build"), help="build folder")
    ap.add_argument("--quick", action="store_true", help="skip the render step")
    ap.add_argument("--res", nargs=2, type=int, default=[640, 360])
    ap.add_argument("--samples", type=int, default=16)
    args = ap.parse_args()
    out = Path(args.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    blender = args.blender
    lma_check = str(Path(args.lma_check).resolve()) if args.lma_check else ""
    script = lambda n: HERE / n
    test_dir = out / "test_asset"
    exp = out / "export"
    steps = []

    def ok(name, detail=""):
        steps.append({"step": name, "ok": True, "detail": detail})

    # 1. make the test asset
    blend = test_dir / "pipeline_test.blend"
    run(blender_cmd(blender, script("fb_make_test_asset.py"), ["--out", blend], factory=True), "1 make test asset")
    ok("make test asset", str(blend))

    # 2. validate the .blend scene
    rep_scene = test_dir / "scene_report.json"
    run(blender_cmd(blender, script("fb_validate.py"),
                    ["--profile", "weapon", "--max-tris", "5000", "--json", rep_scene], blend=blend),
        "2 validate scene")
    ok("validate scene")

    # 3. export the LMA
    run(blender_cmd(blender, script("fb_export.py"),
                    ["--out", exp, "--id", "pipeline_test", "--name", "pipeline_test",
                     "--texture-stem", "pipeline_test_tex", "--material-name", "EMFX Default",
                     "--profile", "weapon", "--max-tris", "5000"], blend=blend),
        "3 export LMA")
    lma = exp / "pipeline_test.lma"
    manifest = json.loads((exp / "manifest.json").read_text(encoding="utf-8"))
    model = fl.read_lma_file(lma)
    ok("export LMA", f"{lma.name}: {fl.triangle_count(model)} tris, {len(model['nodes'])} nodes, "
                     f"{len(model['meshes'])} parts, layer {model['materials'][0]['layers'][0]}")

    # 4. validate the LMA with the plain-Python validator
    rep_lma = exp / "validate_lma.json"
    run([sys.executable, script("fb_validate.py"), "--lma", lma, "--texture-dir", exp,
         "--profile", "weapon", "--max-tris", "5000", "--json", rep_lma], "4 validate LMA")
    rep = json.loads(rep_lma.read_text(encoding="utf-8"))["lma"]
    ok("validate LMA", f"ok={rep['ok']} stats={json.dumps(rep['stats'])}")

    # 5. the game's own loader
    if lma_check:
        p = run([lma_check, lma], "5 game loader (Lma.cpp) on gun LMA")
        if "OK" not in p.stdout:
            raise SystemExit("FAILED: game loader did not accept the gun LMA")
        ok("game loader gun LMA", p.stdout.strip().splitlines()[0])
    else:
        print("\n>>> 5 game loader check skipped (no --lma-check)")

    # 6. render inspection views
    if not args.quick:
        renders = test_dir / "renders"
        run(blender_cmd(blender, script("fb_render.py"),
                        ["--out", renders, "--res", args.res[0], args.res[1], "--samples", args.samples],
                        blend=blend), "6 render views")
        expected = ["left_ortho.png", "right_ortho.png", "three_quarter_front.png", "three_quarter_rear.png",
                    "wireframe.png", "clay.png", "textured.png", "sheet.png"]
        missing = [n for n in expected if not (renders / n).is_file()]
        if missing:
            raise SystemExit(f"FAILED: renders missing: {missing}")
        ok("render views", f"{len(expected)} PNGs in {renders}")

    # 7. round trip: LMA -> .blend -> LMA
    rt_blend = test_dir / "roundtrip.blend"
    run(blender_cmd(blender, script("fb_import.py"), ["--lma", lma, "--out", rt_blend], factory=True),
        "7a re-import LMA")
    rt_exp = out / "roundtrip_export"
    run(blender_cmd(blender, script("fb_export.py"),
                    ["--out", rt_exp, "--id", "pipeline_test_rt", "--name", "pipeline_test_rt",
                     "--texture-stem", "pipeline_test_tex", "--material-name", "EMFX Default",
                     "--profile", "weapon", "--max-tris", "5000"], blend=rt_blend), "7b re-export LMA")
    back = fl.read_lma_file(rt_exp / "pipeline_test_rt.lma")
    problems = compare_models(model, back)
    if problems:
        for p in problems:
            print("    DIFF:", p)
        raise SystemExit("FAILED: round trip differs")
    ok("round trip", "positions, normals, UVs, nodes, materials identical after rounding")

    # 8. clip export from an action on the re-imported rig
    rig_blend = test_dir / "rig_anim.blend"
    anim_script = test_dir / "make_action.py"
    anim_script.write_text(
        "import bpy, math\n"
        "arm = next(o for o in bpy.context.scene.objects if o.type == 'ARMATURE')\n"
        "pb = arm.pose.bones['test_collar']\n"
        "pb.rotation_mode = 'QUATERNION'\n"
        "for f, ang, dx in ((1, 0.0, 0.0), (7, math.radians(20), 0.012), (13, 0.0, 0.0)):\n"
        "    pb.rotation_quaternion = (math.cos(ang / 2), 0.0, math.sin(ang / 2), 0.0)\n"
        "    pb.location = (0.0, dx, 0.0)\n"
        "    pb.keyframe_insert('rotation_quaternion', frame=f)\n"
        "    pb.keyframe_insert('location', frame=f)\n"
        "if arm.animation_data and arm.animation_data.action:\n"
        "    arm.animation_data.action.name = 'test_cycle'\n"
        "bpy.ops.wm.save_as_mainfile(filepath=r'%s')\n" % str(rig_blend),
        encoding="utf-8")
    run([blender, "-b", "--python-exit-code", "1", str(rt_blend), "--python", str(anim_script)], "8a keyframe an action")
    clip = out / "clips" / "sf_a_m_test_cycle.lma"
    run(blender_cmd(blender, script("fb_export_clip.py"), ["--out", clip, "--action", "test_cycle"], blend=rig_blend),
        "8b export clip")
    clip_model = fl.read_lma_file(clip)
    clip_rep = fl.validate_model(clip_model, profile="clip")
    if not clip_rep["ok"]:
        raise SystemExit("FAILED: clip validation: " + "; ".join(clip_rep["errors"]))
    moved = [p for p in clip_model["motion"] if p.get("rotations") or p.get("positions")]
    if not moved:
        raise SystemExit("FAILED: clip has no moving parts")
    if lma_check:
        run([lma_check, clip], "8c game loader on clip")
    ok("clip export", f"{len(clip_model['motion'])} parts, {len(moved)} moving, "
                      f"duration {clip_rep['info']['duration_s']} s ({clip_rep['info']['frames_at_30fps']} frames)")

    # 9. pack a weapon archive on synthetic data
    run([sys.executable, DEV / "tests" / "sample_data.py", out], "9a synthetic data folder")
    data_dir = out / "data"
    arc = data_dir / "weapon" / "weapon_910.sff"
    run([sys.executable, script("fb_pack.py"), "--build", exp, "--id", "pipeline_test",
         "--template", "ak74", "--data", data_dir, "--out", arc, "--json", out / "pack_report.json"],
        "9b pack weapon archive")
    entries = {k.lower().replace("\\", "/"): v for k, v in sfc.read_archive_all(arc)}
    keys = sorted(entries)
    folder = "bhw/sf_a_pipeline_test/"
    need = [folder + "sf_a_g_pipeline_test.lma", folder + "pipeline_test_tex.png",
            folder + "sf_a_b_ak74.lma", folder + "sf_a_hand_ak74.lma", folder + "sf_a_m_idle.lma",
            folder + "sf_a_ak74.sfc", folder + "sf_a_ak74.sfm"]
    missing = [k for k in need if k not in keys]
    if missing:
        raise SystemExit(f"FAILED: packed archive missing: {missing}")
    packed_gun_bytes = entries[folder + "sf_a_g_pipeline_test.lma"]
    packed_gun = fl.read_lma(packed_gun_bytes)
    if fl.triangle_count(packed_gun) != fl.triangle_count(model):
        raise SystemExit("FAILED: packed gun LMA triangle count differs")
    if lma_check:
        unpacked = out / "packed_gun_check.lma"
        unpacked.write_bytes(packed_gun_bytes)
        run([lma_check, unpacked], "9c game loader on packed gun LMA")
    ok("pack archive", f"{arc.name}: {len(entries)} entries, folder {folder}")

    # Summary
    print("\n================ PIPELINE CHECK SUMMARY ================")
    for s in steps:
        print(f"  OK   {s['step']}" + (f"  ({s['detail']})" if s["detail"] else ""))
    print(f"build folder: {out}")
    summary = {"ok": True, "steps": steps, "build": str(out)}
    fc.write_json(out / "check_summary.json", summary)
    print("PIPELINE CHECK PASSED")


if __name__ == "__main__":
    main()
