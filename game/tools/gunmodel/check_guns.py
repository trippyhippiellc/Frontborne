#!/usr/bin/env python3
"""Checks the six Frontborne pack guns as first-class weapons.

  py -3 game/tools/gunmodel/check_guns.py [--tree C:\\path\\to\\prepared\\tree]

What it checks:
  1. builds a synthetic game data folder (devconsole/tests/sample_data.py) with template weapon
     folders (mp5, m870, awp, m249, glock23, aug),
  2. runs install_guns.install twice: both archives must be byte-identical (idempotent),
  3. checks <data>/weapon/weapon_900.sff with install_guns.check: each gun folder has the LMA
     (material layer sf_a_g_<id>), a PNG texture, rig, hands, clips, .sfc and .sfm,
  4. reads the archive through DataIndex/weapon_sets and finds all six weapon folders,
  5. reads patch 2020 (Shared/Game/Rules.cpp): six new rows (ids 82..87, codes A601..A606),
     class and price, and one stat block per model with positive damage, mag, rpm, etc.,
  6. reads game/service/catalog.py: six entries with the same id, code, model, slot, class and
     sp_price, and coin price = sp_price / 100,
  7. with --tree (a prepared source tree after Apply-Fork.py): Sounds.hpp enum, Sounds.cpp kCues
     and MatchAudio.cpp all carry the six shot cues, and the generated manifest has them.

Standard library only. Nothing is written into the repo except missing sample files (generated
by gen_pack.py as before).
"""
from __future__ import annotations

import hashlib
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]          # game/
DEV = GAME / "devconsole"
for p in (str(HERE), str(DEV), str(DEV / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)

import sfregistry as sr  # noqa: E402
import sample_data as sample  # noqa: E402
import check_pack  # noqa: E402
import install_guns  # noqa: E402

GUNS = [
    # id, code, model, name, klass, slot, sp_price, price, cue
    (82, "A601", "viper", "VIPER V9", "Smg", "Primary", 120000, 1200, "shot_viper"),
    (83, "A602", "breacher", "BREACHER 12", "Shotgun", "Secondary", 180000, 1800, "shot_breacher"),
    (84, "A603", "longshot", "LONGSHOT X7", "Sniper", "Primary", 320000, 3200, "shot_longshot"),
    (85, "A604", "bulwark", "BULWARK MG", "MachineGun", "Primary", 300000, 3000, "shot_bulwark"),
    (86, "A605", "pocket", "POCKET-9", "Pistol", "Secondary", 80000, 800, "shot_pocket"),
    (87, "A606", "kestrel", "KESTREL BP-5", "Rifle", "Primary", 220000, 2200, "shot_kestrel"),
]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    tree = Path(argv[argv.index("--tree") + 1]) if "--tree" in argv else None
    checks = failures = 0

    def check(ok, what):
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
            print(f"  [FAIL] {what}")

    # 1-4: installer on synthetic data
    with tempfile.TemporaryDirectory(prefix="gunpack_install_") as td:
        data = sample.build_sample_data(Path(td))
        check_pack.add_templates(data)
        r1 = install_guns.install(data)
        h1 = hashlib.sha256(Path(r1["archive"]).read_bytes()).hexdigest()
        r2 = install_guns.install(data)
        h2 = hashlib.sha256(Path(r2["archive"]).read_bytes()).hexdigest()
        print(f"archive {r1['archive']}: {r1['files']} files, {r1['bytes']} bytes ({r1['bytes'] / 1048576:.2f} MB)")
        check(r1["files"] == r2["files"] and r1["bytes"] == r2["bytes"], "second install has the same file count and size")
        check(h1 == h2 and not r2["wrote"], "second install is byte-identical (idempotent, write skipped)")
        ok, probs = install_guns.check(data)
        check(ok, "install_guns.check: " + "; ".join(probs))
        index = sr.DataIndex(data)
        sets = {s["id"]: s for s in sr.weapon_sets(index)}
        for gid, code, model, name, klass, slot, sp, price, cue in GUNS:
            s = sets.get(model)
            check(s is not None and s["gun"].lower().endswith(f"sf_a_g_{model}.lma"), f"{model}: weapon folder found by DataIndex/weapon_sets")
            if s:
                blob = index.read_key(s["gun"])
                m = sr.read_model_bytes(blob) if blob else None
                check(bool(m and m["meshes"]), f"{model}: gun LMA parses from archive")
                check(bool(s.get("rig")) and bool(s.get("hands")) and bool(s.get("config")) and bool(s.get("manifest")) and bool(s.get("clips")),
                      f"{model}: rig, hands, config, manifest and clips in folder")
                png = index.read_key(f"bhw/sf_a_{model}/sf_a_g_{model}.png")
                check(bool(png and png.startswith(b"\x89PNG")), f"{model}: atlas PNG in folder")
                check(any(k.startswith(f"bhw/sf_a_{model}/") for k in index._map), f"{model}: folder indexed in weapon pack")

    # 5: Rules.cpp patch: rows and stat blocks
    patch = (GAME / "fork/patches/2020-Shared_Game_Rules.cpp.patch").read_text()
    added = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+") and not line.startswith("+++"))
    for gid, code, model, name, klass, slot, sp, price, cue in GUNS:
        row = f'{{{gid}, "{code}", "{model}", "{name}", WeaponClass::{klass}, {sp}, false, nullptr}},'
        check(row in added, f"Rules.cpp row {gid} {code} {model} {name} {klass} price {sp}")
        m = re.search(rf'if \(m == "{model}"\) \{{(.*?)\n            \}}', added, re.S)
        check(m is not None, f"Rules.cpp stat block for {model}")
        if m:
            block = m.group(1)
            for token, what in (("w.damage =", "damage"), ("w.rpm =", "rpm"), ("w.magazine =", "magazine"),
                                ("w.reserve =", "reserve"), ("w.reload_time =", "reload time"), ("w.draw_time =", "draw time"),
                                ("w.range =", "range"), ("w.falloff_start =", "falloff start"), ("w.falloff_min =", "falloff min"),
                                ("w.spread_stand =", "spread stand"), ("w.spread_per_shot =", "spread per shot"),
                                ("w.spread_max =", "spread max"), ("w.recoil_up =", "recoil up"),
                                ("w.recoil_side =", "recoil side"), ("w.move_speed =", "move speed"), ("w.ads_speed =", "ads speed")):
                check(token in block, f"{model}: {what} set")
            nums = [float(x) for x in re.findall(r'=\s*([0-9]+(?:\.[0-9]+)?)f?', block)]
            check(all(n > 0 for n in nums), f"{model}: every stat is positive")
            if model == "longshot":
                check("w.scoped = true" in block and "w.zoom = " in block and "w.bolt_time = " in block, "longshot: scope and bolt time")
            if model == "breacher":
                check("w.pellets = 8" in block, "breacher: 8 pellets")

    # 6: service catalog
    sys.path.insert(0, str(GAME / "service"))
    import catalog  # noqa: E402
    by_code = {w["code"]: w for w in catalog.WEAPONS}
    check(len(catalog.WEAPONS) == len({w["id"] for w in catalog.WEAPONS}), "catalog ids are unique")
    for gid, code, model, name, klass, slot, sp, price, cue in GUNS:
        c = by_code.get(code)
        check(c is not None, f"catalog has {code}")
        if c:
            check((c["id"], c["model"], c["name"], c["klass"], c["slot"], c["sp_price"], c["price"]) ==
                  (gid, model, name, klass, slot.lower(), sp, price),
                  f"catalog {code}: id/model/name/class/slot/sp_price/price")
            check(c["price"] == c["sp_price"] // 100, f"catalog {code}: coin price = SP / 100")
    for code in catalog.STARTER_CODES:
        check(code in by_code, f"starter kit code {code} still in catalog")

    # 7: audio and prepared tree
    manifest = (GAME / "audio/manifest.json").read_text()
    for gid, code, model, name, klass, slot, sp, price, cue in GUNS:
        check(f'"{cue}"' in manifest, f"manifest has cue {cue}")
    if tree:
        hpp = (tree / "Client/Source/Game/Audio/Sounds.hpp").read_text()
        cpp = (tree / "Client/Source/Game/Audio/Sounds.cpp").read_text()
        ma = (tree / "Client/Source/Game/World/MatchAudio.cpp").read_text()
        cues = [g[8] for g in GUNS]
        enum_names = {"shot_viper": "ShotViper", "shot_breacher": "ShotBreacher", "shot_longshot": "ShotLongshot",
                      "shot_bulwark": "ShotBulwark", "shot_pocket": "ShotPocket", "shot_kestrel": "ShotKestrel"}
        for cue in cues:
            en = enum_names[cue]
            check(f"{en}," in hpp, f"Sounds.hpp enum has {en}")
            check(f'{{"{cue}", "{cue}.wav", eng::audio::Bus::Sfx,' in cpp, f"Sounds.cpp kCues row {cue}")
            check(f"Sounds::Cue::{en}" in ma, f"MatchAudio.cpp plays {en}")
        check("static_assert(std::size(kCues) == size_t(Sounds::Cue::Count));" in cpp, "kCues and Cue::Count match at compile time")

    print(f"{checks} checks, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
