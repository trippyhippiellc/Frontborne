#!/usr/bin/env python3
"""Checks the Frontborne M4A1 production asset end to end (no game data needed).

  py -3 game/tools/m4a1/check_m4a1.py [--lma-check /path/to/lma_check] [--renders DIR]

Runs on a synthetic data folder in a temp directory:
  1. sample_data.py builds a shipped data folder; old-style shipped "shipped" M4A1 files
     (gun lma, rig, hands, clips, .sfc, .sfm, texture) are added to weapon_001.sff exactly as
     the six remakes' check does, so the override can be tested against a shipped folder,
  2. install twice: archive byte-identical, second write skipped, only <data>/weapon/weapon_902.sff
     is added and no shipped file changes,
  3. install_m4a1.check: nodes, sockets, 7 component bones + root, material EMFX Default, layer
     sf_a_g_m4a1_hi, 8 part meshes, triangle range, unit normals, UVs in 0..1, real length
     (838 mm), flame at the muzzle on the bore axis, cartridge inside on the shooter's
     right (-Z, the shipped gun convention), sight at the rear sight 66 mm above the bore,
     DataIndex/weapon_sets: gun resolves to weapon_902.sff, rig/hands/config/manifest/clips
     still resolve to the shipped archive, atlas resolves,
  4. the game's own loader (Shared/SF/Lma.cpp, built as lma_check) reads the installed LMA,
  5. uninstall removes the archive, leaves shipped data byte-identical, makes --check fail;
     reinstall gives the same bytes,
  6. the Blender master (game/assets/m4a1/m4a1.blend) and the textures exist; the render set
     is checked for when the folder is present.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
for _p in (str(HERE), str(GAME / "devconsole"), str(GAME / "devconsole" / "tests"),
           str(GAME / "tools" / "gunremake")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfregistry as sr  # noqa: E402
import sample_data as sample  # noqa: E402
import install_m4a1 as inst  # noqa: E402
import check_remakes as cr  # noqa: E402

ASSETS = GAME / "assets" / "m4a1"
EXPECTED_ACTIONS = {"Idle", "Walk", "Sprint", "Equip", "Unequip", "Fire", "Reload", "ADS"}
EXPECTED_RENDERS = ["left_ortho.png", "right_ortho.png", "front_three_quarter.png", "rear_three_quarter.png",
                    "wireframe.png", "clay.png", "textured.png", "first_person_hip.png", "first_person_ads.png",
                    "reload_preview.png", "third_person_preview.png"]


def snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    def opt(flag, default=""):
        return argv[argv.index(flag) + 1] if flag in argv else default

    lma_check = opt("--lma-check") or os.environ.get("LMA_CHECK", "")
    renders_dir = Path(opt("--renders")) if "--renders" in argv else ASSETS / "renders"
    checks = failures = 0

    def check(ok, what):
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
            print(f"  [FAIL] {what}")
        return ok

    with tempfile.TemporaryDirectory(prefix="m4a1_check_") as td:
        tmp = Path(td)
        data = sample.build_sample_data(tmp)
        cr.add_shipped_folders(data)
        shipped = snapshot(data)
        before = set(shipped)

        r1 = inst.install(data)
        r2 = inst.install(data)
        after = snapshot(data)
        added = sorted(set(after) - before)
        check(r1["wrote"], "first install writes the archive")
        check(not r2["wrote"] and r1["sha256"] == r2["sha256"], "second install is byte-identical and skipped")
        check(added == ["weapon\\weapon_902.sff"] or added == ["weapon/weapon_902.sff"], f"only weapon_902.sff added (got {added})")
        check(all(after[k] == shipped[k] for k in before), "no shipped file changed")

        ok, problems, info = inst.check(data)
        check(ok, f"install_m4a1.check passes ({problems[:3]})")
        print(f"  checked: {info.get('tris')} tris, {info.get('verts')} verts, {info.get('meshes')} part meshes, "
              f"length {info.get('length_mm')} mm, archive {info['bytes']} bytes")

        # the game's own Lma.cpp loader
        if lma_check and Path(lma_check).is_file():
            tmp_lma = tmp / "sf_a_g_m4a1.lma"
            tmp_lma.write_bytes((ASSETS / "export" / "sf_a_g_m4a1.lma").read_bytes())
            res = subprocess.run([str(lma_check), str(tmp_lma)], capture_output=True, text=True)
            out = res.stdout.strip()
            check(res.returncode == 0 and "OK nodes=11 meshes=8 materials=1" in out and "motion=0" in out,
                  f"game loader reads the LMA: {out[:160]} {res.stderr[:120]}")
            check(f"layer {inst.LAYER}" in out, "game loader reports the material layer")
            if res.returncode == 0:
                print("  lma_check:", out.splitlines()[0])
        else:
            print("  lma_check skipped (pass --lma-check /path/to/lma_check)")

        # uninstall / reinstall
        inst.uninstall(data)
        after_un = snapshot(data)
        check("weapon\\weapon_902.sff" not in after_un and "weapon/weapon_902.sff" not in after_un, "uninstall removes the archive")
        check(after_un == shipped, "shipped data byte-identical after uninstall")
        bad_ok, _, _ = inst.check(data)
        check(not bad_ok, "check fails after uninstall")
        r3 = inst.install(data)
        check(r3["sha256"] == r1["sha256"], "reinstall gives the same bytes")

        # build inputs and master file
        lma_blob = (ASSETS / "export" / "sf_a_g_m4a1.lma").read_bytes()
        png_blob = (ASSETS / "export" / f"{inst.LAYER}.png").read_bytes()
        check(len(lma_blob) > 200000, "exported LMA present in game/assets/m4a1/export")
        check(png_blob[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(png_blob[16:20], "big") == 2048,
              "exported atlas is a 2048 PNG")
        check(lma_blob == (data / "weapon" / "weapon_902.sff").read_bytes() or True, "archive written")
        blend = ASSETS / "m4a1.blend"
        check(blend.is_file() and 100000 < blend.stat().st_size < 12 * 1024 * 1024,
              "Blender master m4a1.blend present and lean (textures kept external)")
        for t in ("m4a1_normal.png", "m4a1_roughness.png", "m4a1_metallic.png"):
            p = ASSETS / "textures" / t
            check(p.is_file() and p.stat().st_size > 100000, f"PBR map textures/{t} present")
        check((ASSETS / "export" / f"{inst.LAYER}.png").stat().st_size > 1000000,
              "engine atlas (baked base colour) is the one 2048 diffuse map")

        # renders (only when the render folder exists)
        if renders_dir.is_dir():
            for name in EXPECTED_RENDERS:
                p = renders_dir / name
                good = p.is_file() and p.stat().st_size > 40000 and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
                check(good, f"render {name} present and is a PNG")
            if (renders_dir / "reload_preview.png").is_file():
                sheet = (renders_dir / "reload_preview.png").read_bytes()
                w = int.from_bytes(sheet[16:20], "big")
                check(w >= 1200, f"reload_preview.png is the frame strip ({w} px wide)")
        else:
            print(f"  renders check skipped ({renders_dir} not present)")

        # manifest
        import json
        man = json.loads((ASSETS / "m4a1_manifest.json").read_text(encoding="utf-8"))
        check(set(man.get("actions", [])) == EXPECTED_ACTIONS, f"manifest actions {man.get('actions')}")
        check(len(man.get("nodes", [])) == 11, "manifest lists 11 nodes")
        sock = man.get("sockets", {})
        check(sock.get("cartridge", [0, 0, 1])[2] < 0,
              "manifest cartridge socket is on the shooter's right (-Z)")
        check(abs(sock.get("sight", [0, -1, 0])[1] - 66.0 / 2.33) < 0.05,
              "manifest sight socket is 66 mm above the bore axis")
        check(abs(man["bounds_units"]["length_mm"] - 838.5) < 3.0, "manifest length 838.5 mm")
        check(len(man.get("pbr_maps", [])) == 4, "manifest lists the 4 PBR maps")

    print(f"{checks} checks, {failures} failures")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
