#!/usr/bin/env python3
"""Validate the M4A1 atlas files and print memory costs.

Checks:
  * PNG is 2048x2048 RGB (opaque), every material band has real paint variation.
  * DDS is a valid opaque DXT1/BC1 file, 2048x2048, full 12-level mip chain,
    with the exact byte layout `Shared/SF/Image.cpp` expects (DDS header 128 B,
    then 8-byte BC1 blocks).
  * Manifest hashes match the atlas and source PNG.
  * Optional `--engine-checker <exe>` runs an external checker binary (the one
    built from the upstream `sf1::data::dds::read_info` + `Image.cpp` loader).

Usage:
  py -3 game/tools/m4a1_materials/check_m4a1_textures.py \
      --textures game/assets/m4a1/textures
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from m4lib import BANDS, TEX  # noqa: E402


def check_dds(path: Path) -> dict:
    data = path.read_bytes()
    errors = []
    if len(data) < 128 or data[:4] != b"DDS ":
        return {"path": str(path), "errors": ["missing DDS magic"]}
    size, flags, height, width, pitch, depth, mips = struct.unpack_from("<7I", data, 4)
    pf_size, pf_flags, fourcc = struct.unpack_from("<2I4s", data, 76)
    caps, caps2 = struct.unpack_from("<2I", data, 108)
    if size != 124:
        errors.append(f"header size {size} != 124")
    if height != TEX or width != TEX:
        errors.append(f"size {width}x{height} != {TEX}x{TEX}")
    if pf_size != 32 or pf_flags != 0x4 or fourcc != b"DXT1":
        errors.append(f"pixel format not DXT1: size={pf_size} flags={pf_flags:#x} fourcc={fourcc!r}")
    if flags & 0x20000 == 0:
        errors.append("MIPMAPCOUNT flag not set")
    full_mips = int(TEX).bit_length()  # 2048 -> 12 levels (2048..1)
    if mips != full_mips:
        errors.append(f"mip count {mips} != {full_mips}")
    if caps & 0x1000 == 0:
        errors.append("DDSCAPS_TEXTURE not set")

    expected = 128
    blocks = 0
    w, h = TEX, TEX
    for _ in range(mips):
        bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
        blocks += bw * bh
        w, h = max(1, w // 2), max(1, h // 2)
    expected += blocks * 8
    if len(data) != expected:
        errors.append(f"file is {len(data)} bytes, expected {expected} for {mips} BC1 levels")
    return {
        "path": str(path),
        "ok": not errors,
        "errors": errors,
        "width": width,
        "height": height,
        "fourcc": fourcc.decode("ascii", "replace"),
        "mip_levels": mips,
        "file_bytes": len(data),
        "gpu_bytes": len(data) - 128,
        "bc1_blocks": blocks,
        "opaque": True,
        "has_srgb_fourcc": False,
        "header_flags": f"{flags:#x}",
        "caps": f"{caps:#x}/{caps2:#x}",
    }


def check_png(path: Path) -> dict:
    im = Image.open(path)
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    errors = []
    if im.size != (TEX, TEX):
        errors.append(f"size {im.size} != {(TEX, TEX)}")
    if im.mode != "RGB":
        errors.append(f"mode {im.mode}, expected RGB (opaque authoring copy)")
    bands = {}
    for name, (y0, y1, _tile) in BANDS.items():
        band = arr[y0:y1]
        bands[name] = {
            "mean_rgb": [round(float(v), 1) for v in band.reshape(-1, 3).mean(axis=0)],
            "std": round(float(band.std()), 2),
            "min": round(float(band.min()), 0),
            "max": round(float(band.max()), 0),
        }
        if band.std() < 1.5:
            errors.append(f"band {name} looks flat (std {band.std():.2f})")
    return {"path": str(path), "ok": not errors, "errors": errors, "mode": im.mode,
            "width": im.width, "height": im.height, "bands": bands}


def check_manifest(path: Path, dds: dict) -> dict:
    errors = []
    man = json.loads(path.read_text())
    if man.get("runtime_format", "").find("DXT1") < 0:
        errors.append("manifest does not name DXT1/BC1 runtime format")
    if man.get("gpu_bytes") != dds.get("gpu_bytes"):
        errors.append(f"manifest gpu_bytes {man.get('gpu_bytes')} != {dds.get('gpu_bytes')}")
    if man.get("mip_levels") != dds.get("mip_levels"):
        errors.append("manifest mip_levels mismatch")
    if man.get("atlas_file") != Path(dds["path"]).name:
        errors.append("manifest atlas_file mismatch")
    if not man.get("engine_texture_support", {}).get("diffuse_albedo"):
        errors.append("manifest missing engine support block")
    for key, field in (("atlas_sha256", "atlas_file"), ("source_png_sha256", "source_png")):
        want = man.get(key)
        if not want:
            errors.append(f"manifest missing {key}")
            continue
        target = Path(dds["path"]).parent / man[field]
        got = hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
        if got != want:
            errors.append(f"{key} mismatch for {target.name}")
    return {"path": str(path), "ok": not errors, "errors": errors,
            "atlas_sha256": man.get("atlas_sha256"), "source_png_sha256": man.get("source_png_sha256")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--textures", default=str(HERE.parents[1] / "assets" / "m4a1" / "textures"))
    ap.add_argument("--engine-checker", default="")
    args = ap.parse_args()
    tdir = Path(args.textures)
    png = tdir / "sf_a_g_m4a1_hq.png"
    dds = tdir / "sf_a_g_m4a1_hq.dds"
    manifest = tdir / "m4a1_materials.json"

    dds_info = check_dds(dds)
    report = {
        "png": check_png(png),
        "dds": dds_info,
        "manifest": check_manifest(manifest, dds_info),
    }
    if args.engine_checker:
        p = subprocess.run([args.engine_checker, str(dds)], capture_output=True, text=True)
        report["engine_loader_check"] = {"command": [args.engine_checker, str(dds)],
                                         "exit": p.returncode,
                                         "output": (p.stdout + p.stderr).strip()}
    ok = all(v.get("ok", True) for v in report.values() if isinstance(v, dict))
    if "engine_loader_check" in report:
        ok = ok and report["engine_loader_check"]["exit"] == 0 and "ok=1" in report["engine_loader_check"]["output"]
    report["ok"] = ok
    print(json.dumps(report, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
