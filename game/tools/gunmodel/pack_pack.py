#!/usr/bin/env python3
"""Puts a gun from the Frontborne starter pack (gen_pack.py) into the game's dev layer as a
full weapon folder, the same way pack_weapon.py does for the ZENITH sample.

  py -3 game/tools/gunmodel/pack_pack.py --data C:\\path\\to\\play-soldier-front\\data --gun viper
        [--template mp5] [--replace A004] [--name viper] [--game-root <game folder>]

  --gun       viper, breacher, longshot, bulwark, pocket or kestrel
  --template  game weapon folder that lends its rig, hands, clips, .sfc and .sfm (default: the
              class pairing in gen_pack.py: mp5, m870, awp, m249, glock23, aug)
  --replace   optional weapon code whose model slot is taken over (for example A004).  Without
              --replace the gun becomes a new slot x:dev:<name> that borrows the template's
              handling.  No default weapon is replaced unless you pass this.
  --name      dev weapon name (default: the gun id)

What it does (no C++ change needed; the game already reads these folders in --dev mode):
  1. runs gen_pack.py for this gun if its LMA/PNG are missing,
  2. copies the template's rig (sf_a_b_*), hands (sf_a_hand_*), clips (sf_a_m_*), .sfc and .sfm
     from the data folder, like the Dev Console's "Import weapon" does,
  3. writes bin/devdata/weapon/x001.sff with x/dev/bhw/sf_a_<name>/ = our gun LMA + our texture
     + the template's rig/hands/clips/config,
  4. adds the weapon to bin/dev_registry.json.

Then start the game with:  bin\\Frontborne.exe --dev
Samples only: nothing loads without --dev.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE),):
    if p not in sys.path:
        sys.path.insert(0, p)

import sfregistry as sr  # noqa: E402
from sfregistry import (DataIndex, norm_key, read_model_bytes, write_lma, leaf_of,  # noqa: E402
                       model_textures, model_stats, layer_replace_folder)
import gen_pack  # noqa: E402


def ensure_sample(meta: dict, out_dir: Path) -> None:
    gid = meta["id"]
    if (out_dir / f"sf_a_g_{gid}.lma").is_file() and (out_dir / f"sf_a_g_{gid}.png").is_file():
        return
    print(f"sample files for {gid} missing, running gen_pack.py ...")
    gen_pack.write_gun(meta, out_dir.parent, make_images=False)


def pack(data_dir, gun, template="", replace="", name="", game_root=None, out_dir=None) -> dict:
    if gun not in gen_pack.PACK_BY_ID:
        raise SystemExit(f"unknown gun {gun!r}; choose from {', '.join(gen_pack.PACK_BY_ID)}")
    meta = gen_pack.PACK_BY_ID[gun]
    template = template or meta["template"]
    name = (name or gun).lower()
    game_root = Path(game_root) if game_root else gen_pack.HERE.parents[1]
    out_dir = Path(out_dir) if out_dir else gen_pack.SAMPLES / meta["folder"]
    ensure_sample(meta, out_dir)

    index = DataIndex(data_dir)
    sets = sr.weapon_sets(index)
    tmpl = next((s for s in sets if s["id"] == template), None)
    if tmpl is None:
        have = ", ".join(s["id"] for s in sets[:16])
        raise SystemExit(f"template weapon {template!r} is not in {index.root} (found: {have} ...)")
    if not tmpl["gun"]:
        raise SystemExit(f"template {template}: the folder has no gun .lma")

    src_lma = (out_dir / f"sf_a_g_{meta['id']}.lma").read_bytes()
    src_png = (out_dir / f"sf_a_g_{meta['id']}.png").read_bytes()
    gun_model = read_model_bytes(src_lma)
    layer = f"sf_a_g_{name}"
    for m in gun_model["materials"]:
        m["layers"] = [layer] + [x for x in m.get("layers", []) if x != layer][:0]
    gun_blob = write_lma(gun_model)

    folder = f"x/dev/bhw/sf_a_{name}"
    entries: list[tuple[str, bytes]] = [(f"{folder}/sf_a_g_{name}.lma", gun_blob)]
    entries.append((f"{folder}/{layer}.png", src_png))
    for what in ("rig", "hands", "config", "manifest"):
        key = tmpl.get(what, "")
        blob = index.read_key(key) if key else None
        if blob is None:
            continue
        leaf = leaf_of(key)
        if what == "config":
            leaf = f"sf_a_{name}.sfc"
        elif what == "manifest":
            leaf = f"sf_a_{name}.sfm"
        entries.append((f"{folder}/{leaf}", blob))
    for action, key in tmpl.get("clips", {}).items():
        blob = index.read_key(key)
        if blob is not None:
            entries.append((f"{folder}/{leaf_of(key)}", blob))
    for tex in model_textures(read_model_bytes(src_lma)):
        found = index.resolve_texture(tex, tmpl["gun"], "weapon")
        if found and found[0].rsplit("/", 1)[-1].lower() != f"{layer}.png":
            entries.append((f"{folder}/{leaf_of(found[0])}", found[1]))

    layer_dir = sr.default_layer_dir(game_root)
    layer_replace_folder(layer_dir, "weapon", folder, entries)

    reg_path = sr.default_registry_path(game_root)
    reg = sr.load_registry(reg_path)
    stats = model_stats(gun_model)
    entry = {
        "name": name, "display": meta["name"], "code": f"x:dev:{name}", "template": template,
        "replace": replace or "", "model": folder, "slot": meta["slot"], "klass": meta["klass_key"],
        "stats": {}, "sounds": {},
        "source": {"mesh": str(out_dir / f"sf_a_g_{meta['id']}.lma"), "textures": [str(out_dir / f"sf_a_g_{meta['id']}.png")],
                   "template": template, "generator": "game/tools/gunmodel/gen_pack.py", "gun": meta["id"]},
        "output": {"lma": f"{folder}/sf_a_g_{name}.lma", "vertices": stats["vertices"], "triangles": stats["triangles"]},
        "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    sr.upsert_registry_list(reg, "weapons", entry, "name")
    sr.upsert_registry_list(reg, "assets", {
        "name": name, "type": "weapon", "slot": {"weapon": name, "replaces": replace or None, "template": template},
        "stats": {}, "sounds": {}, "source": entry["source"], "imported_at": entry["imported_at"],
    }, "name")
    sr.save_registry(reg_path, reg)
    return {"folder": folder, "entries": [norm_key(n) for n, _ in entries], "registry": str(reg_path),
            "layer": str(sr.layer_archive_path(layer_dir, "weapon")), "entry": entry}


def main(argv):
    def opt(flag, default=""):
        return argv[argv.index(flag) + 1] if flag in argv else default

    data = opt("--data")
    gun = opt("--gun")
    if not data or not gun:
        print(__doc__)
        return 2
    res = pack(data, gun=gun, template=opt("--template", ""), replace=opt("--replace", ""),
               name=opt("--name", ""), game_root=opt("--game-root", "") or None,
               out_dir=opt("--sample-out", "") or None)
    print(f"weapon folder {res['folder']}: {len(res['entries'])} files in {res['layer']}")
    for k in res["entries"]:
        print("  ", k)
    print(f"registry: {res['registry']}  (code {res['entry']['code']}, replace {res['entry']['replace'] or '-'})")
    print(f"tris {res['entry']['output']['triangles']}, verts {res['entry']['output']['vertices']}")
    print("Start the game with --dev, then pick the weapon in a match or the Loadout screen.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
