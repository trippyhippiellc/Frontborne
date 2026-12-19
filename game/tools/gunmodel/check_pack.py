#!/usr/bin/env python3
"""Checks the starter gun pack against the packing path and (optionally) the game's own loader.

  py -3 game/tools/gunmodel/check_pack.py [--lma-check /path/to/lma_check] [--samples DIR]

What it checks, all in a temporary folder (nothing is written into the repo):
  1. builds the synthetic game data folder from devconsole/tests/sample_data.py and adds
     template weapon folders for the pairings used by the pack (mp5, m870, awp, m249,
     glock23, aug),
  2. runs pack_weapon.pack for every template id to prove the existing packer accepts that
     template (the ZENITH sample is packed on each one),
  3. generates each pack gun's LMA (into --samples or the repo sample folders when missing),
     packs it with pack_pack.py on its paired template, and reads the LMA back out of the
     dev layer archive (nodes, material layer, vertices, triangles),
  4. runs the game's own loader (Shared/SF/Lma.cpp @ 9c3c278 built as devconsole/tests/
     lma_check.cpp) on every gun LMA when --lma-check or $LMA_CHECK points at that binary.

The data folder is synthetic: it proves the files and the code path, not the real game data.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEVCONSOLE = HERE.parents[1] / "devconsole"
for p in (str(HERE), str(DEVCONSOLE), str(DEVCONSOLE / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)

import sfregistry as sr  # noqa: E402
import sample_data as sample  # noqa: E402
import gen_pack  # noqa: E402
import pack_pack  # noqa: E402
import pack_weapon  # noqa: E402

TEMPLATES = ["mp5", "m870", "awp", "m249", "glock23", "aug"]


def add_templates(data: Path) -> None:
    """Copy the synthetic ak74 weapon folder under each template id the pack pairs with."""
    arc = data / "weapon" / "weapon_001.sff"
    base = sr.read_archive_all(arc)
    extra = []
    for t in TEMPLATES:
        for name, blob in base:
            if "sf_a_ak74" in name:
                extra.append((name.replace("sf_a_ak74", f"sf_a_{t}"), blob))
    sr.write_archive(arc, base + extra)


def main(argv):
    def opt(flag, default=""):
        return argv[argv.index(flag) + 1] if flag in argv else default

    lma_check = opt("--lma-check") or os.environ.get("LMA_CHECK", "")
    samples = Path(opt("--samples")) if "--samples" in argv else gen_pack.SAMPLES
    bad = 0
    with tempfile.TemporaryDirectory(prefix="gunpack_check_") as td:
        tmp = Path(td)
        data = sample.build_sample_data(tmp)
        add_templates(data)
        game_root = tmp / "game"
        game_root.mkdir()
        zout = tmp / "zenith_sample"

        # 1) pack_weapon.py accepts each template paired with a pack gun
        for t in TEMPLATES:
            res = pack_weapon.pack(str(data), name="zenith", template=t, out_dir=zout, game_root=game_root)
            ok = res["entry"]["template"] == t and len(res["entries"]) >= 6
            print(f"pack_weapon.py template {t:<8} -> {'OK' if ok else 'FAIL'} ({len(res['entries'])} files, {res['entry']['output']['triangles']} tris)")
            bad += 0 if ok else 1

        # 2) pack every pack gun on its paired template and read the LMA back from the dev layer
        layer_dir = sr.default_layer_dir(game_root)
        reg_path = sr.default_registry_path(game_root)
        lmas = []
        for meta in gen_pack.PACK:
            sdir = samples / meta["folder"]
            if not (sdir / f"sf_a_g_{meta['id']}.lma").is_file() or not (sdir / f"sf_a_g_{meta['id']}.png").is_file():
                gen_pack.write_gun(meta, samples, make_images=False)
            res = pack_pack.pack(str(data), gun=meta["id"], game_root=game_root, out_dir=sdir,
                                 replace=meta["replace"])
            layer = sr.layer_read(layer_dir, "weapon")
            by_key = dict(layer)
            prefix = f"x/dev/bhw/sf_a_{meta['id']}/"
            mine = [(k, b) for k, b in layer if k.startswith(prefix)]
            gun_key = f"{prefix}sf_a_g_{meta['id']}.lma"
            tex_key = f"{prefix}sf_a_g_{meta['id']}.png"
            blob = by_key.get(gun_key, b"")
            model = sr.read_model_bytes(blob) if blob else None
            stats = sr.model_stats(model) if model else {}
            layers = [l for m in (model or {}).get("materials", []) for l in m.get("layers", [])]
            manifest = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
            ok = (model is not None and gun_key in by_key and tex_key in by_key
                  and any(k.endswith(".sfc") for k, _ in mine)
                  and any("/sf_a_b_" in k for k, _ in mine)
                  and any("/sf_a_m_" in k for k, _ in mine)
                  and stats.get("nodes") == 3 and stats.get("materials") == 1
                  and stats.get("triangles") == manifest["triangles"]
                  and layers == [f"sf_a_g_{meta['id']}"])
            print(f"pack_pack.py {meta['id']:<9} template {meta['template']:<8} -> {'OK' if ok else 'FAIL'} "
                  f"({len(mine)} files, tris {stats.get('triangles')}, verts {stats.get('vertices')}, nodes {stats.get('nodes')}, "
                  f"layer {layers}, replace {meta['replace']})")
            bad += 0 if ok else 1
            if blob:
                p = tmp / f"sf_a_g_{meta['id']}.lma"
                p.write_bytes(blob)
                lmas.append(p)

        reg = sr.load_registry(reg_path)
        names = sorted(w["name"] for w in reg["weapons"])
        print(f"registry weapons: {names}")
        if not all(m["id"] in names for m in gen_pack.PACK) or "zenith" not in names:
            print("registry is missing a weapon")
            bad += 1

        # 3) the game's own LMA loader
        if lma_check:
            exe = str(Path(lma_check))
            run = subprocess.run([exe, *[str(p) for p in lmas]], capture_output=True, text=True)
            print(run.stdout.strip())
            if run.returncode != 0 or "REJECTED" in run.stdout:
                print("lma_check failed")
                bad += 1
        else:
            print("lma_check not run (pass --lma-check <binary> or set LMA_CHECK)")
    print("RESULT:", "OK" if bad == 0 else f"{bad} check(s) FAILED")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
