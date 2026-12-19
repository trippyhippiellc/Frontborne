#!/usr/bin/env python3
"""Installs the six Frontborne pack guns into the real weapon data archive.

  py -3 game/tools/gunmodel/install_guns.py --data C:\\path\\to\\play-soldier-front\\data
        [--samples game/devconsole/samples] [--check]

What it does (no --dev flag, no launcher, no C++ edit needed for the models):
  1. runs gen_pack.py for any missing gun LMA/PNG in the samples folder,
  2. copies each paired template's rig, hands, clips, .sfc, .sfm and referenced textures
     from the existing weapon archives (mp5, m870, awp, m249, glock23, aug) -- the same
     files pack_pack.py borrows for the dev layer,
  3. writes ONE permanent archive, <data>/weapon/weapon_900.sff, with one folder per gun:
       bhw/sf_a_viper/     sf_a_g_viper.lma + sf_a_g_viper.png + template rig/hands/clips/config
       bhw/sf_a_breacher/  ...
       bhw/sf_a_longshot/  ...
       bhw/sf_a_bulwark/   ...
       bhw/sf_a_pocket/    ...
       bhw/sf_a_kestrel/   ...
  4. reads the archive back and prints the file count and size.

weapon_900.sff has a higher number than every shipped weapon archive, so the game loads
it first (Shared/SF/Data.cpp sorts .sff archives by number, highest first) and adds the
six new folders. No shipped file is changed. Run it again any time: the bytes are
deterministic, so a second run writes the same archive (it skips the write when equal).
To remove the guns, delete weapon_900.sff (and the matching service catalog change, if
wanted).

Stats, prices and sounds for the six guns live in the C++ patches 2020-2023 and in
game/service/catalog.py; see game/docs/WEAPONS.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parents[1] / "devconsole"
for p in (str(HERE), str(DEV)):
    if p not in sys.path:
        sys.path.insert(0, p)

import sfregistry as sr  # noqa: E402
from sfregistry import (DataIndex, IMAGE_EXTS, build_archive, leaf_of, model_textures, norm_key,  # noqa: E402
                        read_archive_all, read_model_bytes, write_lma)
import gen_pack  # noqa: E402

ARCHIVE_NAME = "weapon_900.sff"
ARCHIVE_DIR = "weapon"
PACK_FOLDER = "bhw"


def archive_path(data_dir) -> Path:
    index = DataIndex(data_dir)
    return index.root / ARCHIVE_DIR / ARCHIVE_NAME


def ensure_sample(meta: dict, sample_dir: Path) -> None:
    gid = meta["id"]
    if (sample_dir / f"sf_a_g_{gid}.lma").is_file() and (sample_dir / f"sf_a_g_{gid}.png").is_file():
        return
    print(f"sample files for {gid} missing, running gen_pack.py ...")
    gen_pack.write_gun(meta, sample_dir.parent, make_images=False)


def gun_entries(index: DataIndex, tmpl: dict, meta: dict, sample_dir: Path) -> list[tuple[str, bytes]]:
    """One weapon folder's entries, in a fixed order, for bhw/sf_a_<id>/."""
    gid = meta["id"]
    layer = f"sf_a_g_{gid}"
    folder = f"{PACK_FOLDER}/sf_a_{gid}"
    entries: list[tuple[str, bytes]] = []

    gun_model = read_model_bytes((sample_dir / f"sf_a_g_{gid}.lma").read_bytes())
    for m in gun_model["materials"]:
        m["layers"] = [layer] + [x for x in m.get("layers", []) if x != layer][:0]
    entries.append((f"{folder}/{layer}.lma", write_lma(gun_model)))
    entries.append((f"{folder}/{layer}.png", (sample_dir / f"sf_a_g_{gid}.png").read_bytes()))

    for what in ("rig", "hands", "config", "manifest"):
        key = tmpl.get(what, "")
        blob = index.read_key(key) if key else None
        if blob is None:
            continue
        leaf = leaf_of(key)
        if what == "config":
            leaf = f"sf_a_{gid}.sfc"
        elif what == "manifest":
            leaf = f"sf_a_{gid}.sfm"
        entries.append((f"{folder}/{leaf}", blob))
    for action in sorted(tmpl.get("clips", {})):
        key = tmpl["clips"][action]
        blob = index.read_key(key)
        if blob is not None:
            entries.append((f"{folder}/{leaf_of(key)}", blob))

    # Textures for the borrowed rig/hands pieces (resolved in the template folder), plus any
    # other textures our gun material asks for (never our own layer twice).
    seen = {f"{layer}.png".lower()}
    tex_layers: list[str] = []
    for what in ("rig", "hands"):
        key = tmpl.get(what, "")
        blob = index.read_key(key) if key else None
        if blob is None:
            continue
        try:
            tex_layers += model_textures(read_model_bytes(blob))
        except Exception:
            pass
    tex_layers += model_textures(gun_model)
    for tex in tex_layers:
        found = index.resolve_texture(tex, tmpl["gun"], "weapon")
        if not found:
            continue
        leaf = leaf_of(found[0])
        if leaf.lower() in seen:
            continue
        seen.add(leaf.lower())
        entries.append((f"{folder}/{leaf}", found[1]))
    return entries


def install(data_dir, samples_dir=None) -> dict:
    index = DataIndex(data_dir)
    samples = Path(samples_dir) if samples_dir else gen_pack.SAMPLES
    sets = sr.weapon_sets(index)
    by_id = {s["id"]: s for s in sets}
    all_entries: list[tuple[str, bytes]] = []
    missing: list[str] = []
    per_gun: dict[str, dict] = {}
    for meta in gen_pack.PACK:
        gid = meta["id"]
        tmpl = by_id.get(meta["template"])
        if tmpl is None or not tmpl.get("gun"):
            missing.append(f"{gid} needs template {meta['template']!r}")
            continue
        sample_dir = samples / meta["folder"]
        ensure_sample(meta, sample_dir)
        entries = gun_entries(index, tmpl, meta, sample_dir)
        all_entries += entries
        per_gun[gid] = {"folder": f"{PACK_FOLDER}/sf_a_{gid}", "template": meta["template"],
                        "files": [k for k, _ in entries], "bytes": sum(len(b) for _, b in entries)}
    if missing:
        raise SystemExit("install_guns: missing weapon templates in data folder:\n  " + "\n  ".join(missing))

    keys = [k.lower() for k, _ in all_entries]
    if len(keys) != len(set(keys)):
        raise SystemExit("install_guns: duplicate archive entry name")
    blob = build_archive(all_entries)
    out = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    wrote = True
    if out.is_file() and out.read_bytes() == blob:
        wrote = False
    else:
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_bytes(blob)
        tmp.replace(out)
    # Read back with the same reader the Dev Console uses.
    back = read_archive_all(out)
    if len(back) != len(all_entries):
        raise SystemExit(f"install_guns: archive read-back mismatch ({len(back)} != {len(all_entries)})")
    return {"archive": str(out), "bytes": len(blob), "files": len(all_entries), "wrote": wrote,
            "guns": per_gun}


def check(data_dir) -> tuple[bool, list[str]]:
    """Checks an installed archive without rewriting it."""
    index = DataIndex(data_dir)
    out = index.root / ARCHIVE_DIR / ARCHIVE_NAME
    problems: list[str] = []
    if not out.is_file():
        return False, [f"missing archive {out}"]
    rows = dict((norm_key(k).lower(), b) for k, b in read_archive_all(out))
    for meta in gen_pack.PACK:
        gid = meta["id"]
        folder = f"{PACK_FOLDER}/sf_a_{gid}".lower()
        layer = f"sf_a_g_{gid}"
        lma = rows.get(f"{folder}/{layer}.lma")
        if not lma:
            problems.append(f"{gid}: missing {layer}.lma")
            continue
        try:
            m = read_model_bytes(lma)
            layers = [x for mat in m["materials"] for x in mat.get("layers", [])]
            if layer not in layers:
                problems.append(f"{gid}: material layer is not {layer}")
            if not m["meshes"]:
                problems.append(f"{gid}: model has no mesh")
        except Exception as e:  # noqa: BLE001
            problems.append(f"{gid}: LMA does not parse: {e}")
        png = rows.get(f"{folder}/{layer}.png")
        if not png or not png.startswith(b"\x89PNG\r\n\x1a\n"):
            problems.append(f"{gid}: missing or invalid {layer}.png")
        for needed in (f"sf_a_{gid}.sfc", f"sf_a_{gid}.sfm"):
            if f"{folder}/{needed}" not in rows:
                problems.append(f"{gid}: missing {needed}")
        if not any(k.startswith(f"{folder}/sf_a_b_") for k in rows):
            problems.append(f"{gid}: missing rig")
        if not any(k.startswith(f"{folder}/sf_a_hand") for k in rows):
            problems.append(f"{gid}: missing hands")
        if not any(k.startswith(f"{folder}/sf_a_m_") for k in rows):
            problems.append(f"{gid}: missing clips")
    return not problems, problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install the six Frontborne pack guns into <data>/weapon/weapon_900.sff")
    ap.add_argument("--data", required=True, help="game data folder (or game/bin, game root or play-soldier-front)")
    ap.add_argument("--samples", default="", help="samples folder holding guns_<id> (default: game/devconsole/samples)")
    ap.add_argument("--check", action="store_true", help="check the installed archive, do not write")
    args = ap.parse_args(argv)
    if args.check:
        ok, problems = check(args.data)
        if ok:
            print(f"OK: all six guns present in {archive_path(args.data)}")
            return 0
        print("install_guns check failed:")
        for p in problems:
            print("  -", p)
        return 1
    res = install(args.data, args.samples or None)
    print(f"{'wrote' if res['wrote'] else 'unchanged'} {res['archive']}: {res['files']} files, {res['bytes']} bytes ({res['bytes'] / 1048576:.2f} MB)")
    for gid, info in res["guns"].items():
        print(f"  {gid:9s} {info['folder']}/  {len(info['files'])} files  {info['bytes'] / 1024:.0f} KiB  (template {info['template']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
