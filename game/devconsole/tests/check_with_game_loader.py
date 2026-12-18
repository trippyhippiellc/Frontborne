#!/usr/bin/env python3
"""Builds the game's own Lma.cpp loader (Shared/SF/Lma.cpp) into a small checker and runs
Dev Console export -> import round trips through it, with synthetic data in the real formats.

  py -3 devconsole\\tests\\check_with_game_loader.py [path-to-prepared-game-tree]

The tree must be prepared by Get-Source.ps1 (it needs Shared/SF/Lma.cpp and Shared/Engine).
Needs g++ or clang++ on PATH. Without one, prints SKIPPED and exits 0.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import sample_data as sample  # noqa: E402
import sfexport as sx  # noqa: E402

HARNESS = HERE / "lma_check.cpp"


def find_compiler():
    for name in ("g++", "clang++", "c++"):
        if shutil.which(name):
            return name
    return None


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(os.environ.get("FRONTBORNE_SRC", "")).resolve()
    if not (root / "Shared" / "SF" / "Lma.cpp").is_file():
        print("Run Get-Source.ps1 first, then pass the game folder (or set FRONTBORNE_SRC).")
        return 2
    cc = find_compiler()
    if not cc:
        print("SKIPPED: no C++ compiler (g++ / clang++) on PATH.")
        return 0
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exe = tmp / ("lma_check.exe" if os.name == "nt" else "lma_check")
        cmd = [cc, "-std=c++23", f"-I{root / 'Shared'}", f"-I{root / 'Shared' / 'Engine'}", f"-I{root / 'vendor'}",
               str(HARNESS), str(root / "Shared" / "SF" / "Lma.cpp"), str(root / "Shared" / "Engine" / "Core" / "Strings.cpp"),
               "-o", str(exe)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print("Could not build the loader check:\n" + res.stderr[:2000])
            return 1

        data = sample.build_sample_data(tmp)
        idx = sx.DataIndex(data)
        out = tmp / "out"
        sx.export_model_asset(idx, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        sx.export_model_asset(idx, "sf_c_delta/sf_c_delta_body.lma", out)
        reg = sx.new_registry()
        layer = tmp / "bin" / "devdata"
        sx.import_weapon(idx, reg, layer, "myak", "ak74", out / "sf_a_g_ak74.obj", [out / "sf_a_g_ak74.png"],
                         replace_code="A013", stats={"damage": 41}, sounds={"fire": "ak"})
        sx.import_weapon(idx, reg, layer, "notex", "ak74", out / "sf_a_g_ak74.obj")
        sx.import_character(idx, reg, layer, "ghost", "delta", out / "sf_c_delta_body.obj", "body")
        sx.import_prop(idx, reg, layer, "crate", out / "sf_a_g_ak74.obj", [out / "sf_a_g_ak74.png"],
                       {"map": "crossroad"}, label="Crate", behaviour="weapon_spawn")
        files = []
        for pack in ("weapon", "force"):
            for name, blob in sx.layer_read(layer, pack):
                if name.endswith((".lma", ".fxa", ".fxm")):
                    p = tmp / (name.replace("/", "_"))
                    p.write_bytes(blob)
                    files.append(str(p))
        # The exported originals re-encoded by write_lma must also load.
        for pack in ("weapon", "force"):
            for name, blob in sx.read_archive_all(data / pack / f"{pack}_001.sff"):
                if name.lower().endswith((".lma", ".fxa", ".fxm")):
                    p = tmp / ("orig_" + name.replace("\\", "_"))
                    p.write_bytes(blob)
                    files.append(str(p))
        run = subprocess.run([str(exe), *files], capture_output=True, text=True)
        print(run.stdout)
        bad = [ln for ln in run.stdout.splitlines() if "REJECTED" in ln]
        print(f"Game loader accepted {len(files) - len(bad)} of {len(files)} files.")
        return 1 if bad or run.returncode != 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
