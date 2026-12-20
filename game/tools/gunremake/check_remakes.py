#!/usr/bin/env python3
"""Checks the six Frontborne weapon remakes end to end.

  py -3 game/tools/gunremake/check_remakes.py [--lma-check /path/to/lma_check] [--out DIR]

What it checks (all on a synthetic data folder built in a temp directory, except the renders
check which reads the committed previews; nothing is written into the repo):
  1. builds a synthetic game data folder (devconsole/tests/sample_data.py) and adds six
     "shipped" weapon folders bhw/sf_a_<id> (gun LMA with the old material layer, rig, hands,
     clips, .sfc, .sfm, texture) for ak74, m4a1, mp5, awp, m870, glock23 into weapon_001.sff,
  2. hashes the whole data folder, installs the remakes twice: the archive is byte-identical
     (idempotent, second write skipped), only <data>/weapon/weapon_901.sff is added and no
     shipped file changes,
  3. install_remakes.check: every gun folder has the replacement LMA + 1024 PNG, valid nodes
     (SF_B_root / flame / cartridge), material "EMFX Default" with layer sf_a_g_<id>_hi, a mesh
     per part on node 0, triangles in 8000-20000, flame at the muzzle, cartridge inside the
     right side,
  4. DataIndex / weapon_sets: all six folders load; the gun mesh key resolves to weapon_901.sff
     while rig, hands, clips, config and manifest still resolve to the shipped weapon_001.sff;
     the atlas resolves in the gun folder; the gun mesh read back equals the archive entry,
  5. model details: per-gun triangle count matches the manifest, unit-length normals, UVs in
     range, the sight-line check (the "sights" part has bore-axis vertices behind and ahead of
     the centre whose height range includes sight_y), total added data under 40 MB,
  6. uninstall: the archive is removed, the shipped files are still unchanged, check fails
     without the archive, and a second install writes the same bytes,
  7. previews: game/docs/previews/remakes/<id>_{side,three_quarter,first_person}.png exist,
     are valid PNGs at least 800x600, and all_six_sheet.png exists,
  8. with --lma-check (the game's own Shared/SF/Lma.cpp built as devconsole/tests/lma_check.cpp)
     every extracted gun LMA is read by the game loader.

The data folder is synthetic: it proves the files, the override order and the checks, not the
contents of the real shipped data pack (not present in this workspace).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
DEV = GAME / "devconsole"
for _p in (str(HERE), str(DEV), str(DEV / "tests"), str(GAME / "tools" / "gunmodel")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sfregistry as sr  # noqa: E402
import sfrender as sfr  # noqa: E402
import sample_data as sample  # noqa: E402
import gen_remakes  # noqa: E402
import install_remakes as inst  # noqa: E402
from remake_guns import GUNS, GUNS_BY_ID, TRI_MAX, TRI_MIN  # noqa: E402
from remake_lib import MM_PER_UNIT, TEX  # noqa: E402

MAX_ADDED_BYTES = 40 * 1024 * 1024
PREVIEWS = GAME / "docs" / "previews" / "remakes"


def add_shipped_folders(data: Path) -> None:
    """Put old-style shipped folders bhw/sf_a_<id> into weapon_001.sff for the six ids."""
    arc = data / "weapon" / "weapon_001.sff"
    base = sr.read_archive_all(arc)
    extra: list[tuple[str, bytes]] = []
    for g in GUNS:
        gid = g["id"]
        old_layer = f"sf_a_g_{gid}"
        for name, blob in base:
            if "sf_a_ak74" not in name.lower():
                continue
            if name.lower().endswith(".lma"):
                m = sr.read_model_bytes(blob)
                if any(tag in name.lower() for tag in ("sf_a_g_", "sf_a_a_", "sf_a_ak74.lma")):
                    for mat in m.get("materials", []):
                        mat["layers"] = [old_layer]
                    blob = sr.write_lma(m)
            if name.lower().endswith(".sfc"):
                blob = blob.replace(b"ak74", gid.encode())
            if name.lower().endswith(".sfm"):
                blob = blob.replace(b"ak74", gid.encode())
            nm = name.replace("sf_a_ak74", f"sf_a_{gid}").replace("sf_a_g_ak74", f"sf_a_g_{gid}")
            nm = nm.replace("sf_a_g_" + gid + ".tga", f"sf_a_g_{gid}.tga")
            extra.append((nm, blob))
    sr.write_archive(arc, base + extra)


def snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def png_size(blob: bytes):
    if not blob.startswith(b"\x89PNG\r\n\x1a\n") or blob[12:16] != b"IHDR":
        return None
    return int.from_bytes(blob[16:20], "big"), int.from_bytes(blob[20:24], "big")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    def opt(flag, default=""):
        return argv[argv.index(flag) + 1] if flag in argv else default

    lma_check = opt("--lma-check") or os.environ.get("LMA_CHECK", "")
    out = Path(opt("--out")) if "--out" in argv else inst.OUT
    checks = failures = 0

    def check(ok, what):
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
            print(f"  [FAIL] {what}")
        return ok

    with tempfile.TemporaryDirectory(prefix="gunremake_check_") as td:
        tmp = Path(td)
        data = sample.build_sample_data(tmp)
        add_shipped_folders(data)
        base_idx = sr.DataIndex(data)
        base_sets = {s["id"]: s for s in sr.weapon_sets(base_idx)}
        check(all(g["id"] in base_sets for g in GUNS), "synthetic shipped folders exist for all six ids")
        before = snapshot(data)
        check(not (data / "weapon" / inst.ARCHIVE_NAME).exists(), "no remake archive before install")

        # 1) install twice
        r1 = inst.install(data, out)
        data1 = snapshot(data)
        r2 = inst.install(data, out)
        data2 = snapshot(data)
        check(r1["files"] == 12, f"archive has 12 files (2 per gun), got {r1['files']}")
        check(r1["sha256"] == r2["sha256"] and not r2["wrote"], "second install is byte-identical (idempotent, write skipped)")
        check(data1 == data2, "data folder unchanged by the second install")
        added = sorted(set(data1) - set(before))
        changed = [k for k in before if data1.get(k) != before[k]]
        check(added == ["weapon/" + inst.ARCHIVE_NAME], f"install adds only weapon/{inst.ARCHIVE_NAME} (added {added})")
        check(not changed, f"no shipped file changed by install ({changed})")
        print(f"archive {r1['archive']}: {r1['files']} files, {r1['bytes']} bytes ({r1['bytes'] / 1048576:.2f} MB), "
              f"sha256 {r1['sha256'][:16]}")

        # 2) installer self-check
        ok, probs, info = inst.check(data, out)
        check(ok, "install_remakes.check: " + "; ".join(probs))
        if ok:
            for gid, g in info["guns"].items():
                print(f"  {gid:<8} {g['tris']:6d} tris  {g['verts']:6d} verts  {g['meshes']:2d} meshes  "
                      f"LMA {g['lma'] // 1024:4d} KiB  PNG {g['png'] // 1024:4d} KiB")

        # 3) archive through DataIndex / weapon_sets
        index = sr.DataIndex(data)
        sets = {s["id"]: s for s in sr.weapon_sets(index)}
        by_archive = {sr.norm_key(r["key"]).lower(): Path(r["archive"]).name for r in index.entries if r["pack"] == "weapon"}
        rows = {sr.norm_key(k).lower(): b for k, b in sr.read_archive_all(data / "weapon" / inst.ARCHIVE_NAME)}
        added_payload = sum(len(b) for b in rows.values())
        for g in GUNS:
            gid = g["id"]
            s = sets.get(gid)
            if not check(s is not None, f"{gid}: folder found by DataIndex/weapon_sets"):
                continue
            folder = f"bhw/sf_a_{gid}"
            gun_key = f"{folder}/sf_a_g_{gid}.lma"
            tex_key = f"{folder}/sf_a_g_{gid}_hi.png"
            check(sr.norm_key(s["gun"]).lower() == gun_key, f"{gid}: gun key is {gun_key}")
            check(by_archive.get(sr.norm_key(s["gun"]).lower()) == inst.ARCHIVE_NAME,
                  f"{gid}: gun mesh resolves to {inst.ARCHIVE_NAME} (override wins)")
            for what in ("rig", "hands", "config", "manifest"):
                k = s.get(what, "")
                check(bool(k) and by_archive.get(sr.norm_key(k).lower()) != inst.ARCHIVE_NAME,
                      f"{gid}: {what} still comes from the shipped archive")
            check(bool(s["clips"]) and all(by_archive.get(sr.norm_key(v).lower()) != inst.ARCHIVE_NAME for v in s["clips"].values()),
                  f"{gid}: {len(s['clips'])} clips still come from the shipped archive")
            blob = index.read_key(s["gun"])
            check(blob == rows.get(gun_key) and blob is not None, f"{gid}: gun mesh read through DataIndex equals the archive entry")
            found = index.resolve_texture(inst.layer_of(gid), s["gun"], "weapon")
            check(bool(found) and found[0] == tex_key and found[1] == rows.get(tex_key),
                  f"{gid}: atlas {tex_key} resolves in the gun folder")
            check(png_size(rows.get(tex_key, b"")) == (TEX, TEX), f"{gid}: atlas PNG is {TEX}x{TEX}")

            # 4) model content
            m = sr.read_model_bytes(blob)
            man_path = out / gid / "manifest.json"
            man = json.loads(man_path.read_text(encoding="utf-8")) if man_path.is_file() else {}
            st = sr.model_stats(m)
            check(names(m) == ["SF_B_root", "flame", "cartridge"], f"{gid}: nodes are SF_B_root, flame, cartridge")
            check(m["nodes"][1]["parent"] == "SF_B_root" and m["nodes"][2]["parent"] == "SF_B_root",
                  f"{gid}: flame and cartridge are children of SF_B_root")
            check([x["name"] for x in m["materials"]] == ["EMFX Default"], f"{gid}: material is EMFX Default")
            check([l for x in m["materials"] for l in x["layers"]] == [inst.layer_of(gid)], f"{gid}: layer is {inst.layer_of(gid)}")
            check(all(mesh["node"] == 0 for mesh in m["meshes"]), f"{gid}: every part mesh is bound to SF_B_root")
            check(TRI_MIN <= st["triangles"] <= TRI_MAX, f"{gid}: {st['triangles']} tris within {TRI_MIN}-{TRI_MAX}")
            check(man.get("triangles") == st["triangles"] and man.get("vertices") == st["vertices"],
                  f"{gid}: LMA triangle/vertex count matches the manifest ({st['triangles']}/{st['vertices']})")
            parts = man.get("parts", {})
            check(len(parts) == st["meshes"] == len(m["meshes"]), f"{gid}: {st['meshes']} part meshes match the manifest")
            check(all(parts.get(p, 0) > 0 for p in GUNS_BY_ID[gid]["parts"]),
                  f"{gid}: manifest has triangles for every expected part {GUNS_BY_ID[gid]['parts']}")
            check("magazine" in parts and "bolt" in parts and "trigger" in parts and "sights" in parts and "rail" in parts
                  and "barrel" in parts and "body" in parts, f"{gid}: body, barrel, trigger, magazine, bolt, sights and rail parts exist")
            check("stock" in parts or gid == "glock23", f"{gid}: stock part exists")
            check("grip" in parts and (gid == "glock23" or "handguard" in parts),
                  f"{gid}: grip and (for long guns) handguard part exist")
            # geometry sanity
            bad_normals = bad_uv = 0
            xs, ys, zs = [], [], []
            for mesh in m["meshes"]:
                for sub in mesh["submeshes"]:
                    for v in sub["vertices"]:
                        ln = sum(c * c for c in v["normal"]) ** 0.5
                        if abs(ln - 1.0) > 0.02:
                            bad_normals += 1
                        if not (-0.001 <= v["uv"][0] <= 1.001 and -0.001 <= v["uv"][1] <= 1.001):
                            bad_uv += 1
                        xs.append(v["pos"][0]); ys.append(v["pos"][1]); zs.append(v["pos"][2])
            check(bad_normals == 0, f"{gid}: all normals are unit length ({bad_normals} bad)")
            check(bad_uv == 0, f"{gid}: all UVs are inside the atlas ({bad_uv} bad)")
            length_cm = (max(xs) - min(xs)) * 0.233
            length_mm = (max(xs) - min(xs)) * MM_PER_UNIT
            check(abs(length_cm - man.get("size_cm_in_game", [0])[0]) < 0.5, f"{gid}: length {length_cm:.1f} cm matches the manifest")
            flame, cart = m["nodes"][1]["pos"], m["nodes"][2]["pos"]
            check(abs(flame[0] - max(xs)) < 0.6 and abs(flame[1]) < 0.05 and abs(flame[2]) < 0.05,
                  f"{gid}: flame node sits at the front of the mesh on the bore axis")
            check(min(xs) < cart[0] < max(xs) and min(ys) <= cart[1] <= max(ys) and cart[2] > 0,
                  f"{gid}: cartridge node is inside the gun on the right side")
            # orientation / facing: X is the long axis, Y is up, +X is forward, +Z is the right side
            sx, sy_dim, sz = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
            check(sx > sy_dim and sx > sz * 1.20,
                  f"{gid}: X (length {sx * MM_PER_UNIT:.0f} mm) is the long axis and Z is the thin side axis")
            check(abs(sy_dim - (max(ys) - min(ys))) < 1e-6 and min(ys) < 0.0 and max(ys) > 0.0,
                  f"{gid}: Y is up with geometry above and below the bore axis")
            check(abs(flame[0] * MM_PER_UNIT - length_mm - min(xs) * MM_PER_UNIT) < 1.0 and flame[0] > 0,
                  f"{gid}: muzzle node is at the +X front end of the mesh (points forward)")
            # part placement: grip below the body, stock behind the body on long guns, ejection on +Z
            order = list(parts.keys()) if parts else []
            part_boxes = {}
            for pi, pname in enumerate(order):
                pv = [v["pos"] for sm in m["meshes"][pi]["submeshes"] for v in sm["vertices"]]
                part_boxes[pname] = ([min(p[i] for p in pv) for i in range(3)], [max(p[i] for p in pv) for i in range(3)])
            if "grip" in part_boxes and "body" in part_boxes:
                check(part_boxes["grip"][0][1] < part_boxes["body"][0][1] - 10.0 / MM_PER_UNIT,
                      f"{gid}: grip hangs below the body (not upside down)")
            if gid != "glock23" and "stock" in part_boxes and "body" in part_boxes:
                stock_cx = (part_boxes["stock"][0][0] + part_boxes["stock"][1][0]) * 0.5
                body_cx = (part_boxes["body"][0][0] + part_boxes["body"][1][0]) * 0.5
                check(stock_cx < body_cx, f"{gid}: stock sits behind the receiver (gun faces +X)")
            # sight line: bore-axis vertices of the sights part behind and ahead of the centre
            sight_i = order.index("sights") if "sights" in order else -1
            if check(sight_i >= 0 and sight_i < len(m["meshes"]), f"{gid}: sights mesh present"):
                verts = [v for sub in m["meshes"][sight_i]["submeshes"] for v in sub["vertices"]]
                axis = [v["pos"] for v in verts if abs(v["pos"][2]) * MM_PER_UNIT <= 3.0 + 1e-6]
                sy = GUNS_BY_ID[gid]["sight_y"]
                check(abs(sy - man.get("sight_y_mm", -999.0)) < 0.05, f"{gid}: registry sight_y equals the manifest ({sy} mm)")
                # group the bore-axis vertices by their x position (12 mm bins); a bin crosses the
                # sight line when its y range includes sight_y
                bins: dict[int, list[float]] = {}
                for p in axis:
                    bins.setdefault(int(p[0] * MM_PER_UNIT // 12.0), []).append(p[1] * MM_PER_UNIT)
                crossing = sorted(b for b, ys in bins.items()
                                  if min(ys) <= sy + 0.3 and max(ys) >= sy - 0.3)
                rear_x = min(crossing) * 12.0 + 6.0 if crossing else 0.0
                front_x = max(crossing) * 12.0 + 6.0 if crossing else 0.0
                check(len(crossing) >= 2 and front_x - rear_x >= 60.0,
                      f"{gid}: front and rear sight both have bore-axis geometry crossing the sight line "
                      f"at y={sy} mm (rear {rear_x:+.0f} mm, front {front_x:+.0f} mm)")
                check(front_x > rear_x and front_x - rear_x >= 0.20 * length_mm,
                      f"{gid}: front sight is ahead of the rear sight by at least 20% of length "
                      f"({front_x - rear_x:.0f} mm)")
            check(man.get("nodes") == ["SF_B_root", "flame", "cartridge"], f"{gid}: manifest nodes")
            check(man.get("facing", "").startswith("+X"), f"{gid}: manifest records the +X facing convention")
            check(man.get("texture", {}).get("atlas_px") == TEX, f"{gid}: manifest atlas size")
            # texture variation: the atlas must carry material detail, not flat fills
            try:
                tw, th, trgba = sfr.decode_png(rows[tex_key])
                vals = []
                colors = set()
                step = 997
                for i in range(0, tw * th, step):
                    o = i * 4
                    r_, g_, b_ = trgba[o], trgba[o + 1], trgba[o + 2]
                    vals.append(0.2126 * r_ + 0.7152 * g_ + 0.0722 * b_)
                    colors.add((r_ >> 3, g_ >> 3, b_ >> 3))
                mean = sum(vals) / max(1, len(vals))
                std = (sum((v - mean) ** 2 for v in vals) / max(1, len(vals))) ** 0.5
                check(std > 8.0 and len(colors) > 55,
                      f"{gid}: atlas has real colour variation (luma std {std:.1f}, {len(colors)} colour bins)")
            except Exception as e:  # noqa: BLE001
                check(False, f"{gid}: atlas decodes for variation check: {e}")

        check(added_payload < MAX_ADDED_BYTES, f"added data {added_payload / 1048576:.2f} MB under 40 MB")

        # 5) uninstall and reinstall
        res = inst.uninstall(data)
        check(res["removed"] and not (data / "weapon" / inst.ARCHIVE_NAME).exists(), "uninstall removes the archive")
        check(snapshot(data) == before, "shipped data is byte-identical to the start after uninstall")
        ok2, probs2, _ = inst.check(data, out)
        check(not ok2, "install_remakes.check fails when the archive is not installed")
        r3 = inst.install(data, out)
        check(r3["sha256"] == r1["sha256"], "reinstall after uninstall writes the same bytes")

        # 6) game loader (optional)
        if lma_check:
            extracted = []
            for gid, k in ((g["id"], f"bhw/sf_a_{g['id']}/sf_a_g_{g['id']}.lma") for g in GUNS):
                p = tmp / f"sf_a_g_{gid}.lma"
                p.write_bytes(rows[sr.norm_key(k).lower()])
                extracted.append(str(p))
            run = subprocess.run([str(Path(lma_check)), *extracted], capture_output=True, text=True)
            print(run.stdout.strip())
            check(run.returncode == 0 and "REJECTED" not in run.stdout and run.stdout.count(": OK ") == len(GUNS),
                  "game Lma.cpp loader accepts every gun LMA (lma_check)")
        else:
            print("lma_check not run (pass --lma-check <binary> or set LMA_CHECK)")

    # 7) previews (written by render_remakes.py; checked when the folder is there)
    if not PREVIEWS.is_dir():
        print(f"previews not present in {PREVIEWS} (run render_remakes.py); preview checks skipped")
    else:
        for sheet_name, min_w in (("all_six_sheet.png", 1200), ("all_six_compare_sheet.png", 1200)):
            sheet = PREVIEWS / sheet_name
            sz = png_size(sheet.read_bytes()) if sheet.is_file() else None
            check(bool(sz) and sz[0] >= min_w and sz[1] >= 600,
                  f"previews/{sheet_name} exists and is at least {min_w}x600 (got {sz})")
        for g in GUNS:
            for view in ("side", "three_quarter", "rear_three_quarter", "first_person", "receiver", "compare"):
                p = PREVIEWS / f"{g['id']}_{view}.png"
                if not check(p.is_file(), f"preview {p.name} exists"):
                    continue
                blob = p.read_bytes()
                sz = png_size(blob)
                min_w = 1200 if view == "compare" else 800
                check(bool(sz) and sz[0] >= min_w and sz[1] >= 600,
                      f"preview {p.name} is a PNG of at least {min_w}x600 (got {sz})")
                try:
                    w, h, _ = sfr.decode_png(blob)
                    check((w, h) == sz, f"preview {p.name} decodes with sfrender.decode_png")
                except Exception as e:  # noqa: BLE001
                    check(False, f"preview {p.name} decodes: {e}")

    print(f"{checks} checks, {failures} failures")
    return 1 if failures else 0


def names(m):
    return [n["name"] for n in m["nodes"]]


if __name__ == "__main__":
    sys.exit(main())
