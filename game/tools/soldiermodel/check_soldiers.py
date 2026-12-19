#!/usr/bin/env python3
"""Checks the four Frontborne soldier look v3 operator skins (patches 2180-2219).

  py -3 game/tools/soldiermodel/check_soldiers.py [--tree C:\\path\\to\\prepared\\tree]

What it checks:
  1. builds a synthetic game data folder (devconsole/tests/sample_data.py) with the shipped
     template force (delta),
  2. runs install_soldiers.install twice: both archives must be byte-identical (idempotent),
  3. checks <data>/force/force_900.sff with install_soldiers.check: four character folders,
     bone rig, body LMA on the 51-bone Delta rig (every name in delta_skeleton.json), a texture
     for every material layer, shared textures at the archive root, archive under 20 MB,
  4. reads the archive through DataIndex/force_sets and finds the four folders,
  5. reads Shared/Game/Cosmetics.hpp (fork/devcontent/Cosmetics.hpp): LOOK07..LOOK10 rows with
     ids 7..10, names, prices, model ids and descriptions; no id or code collisions; the old
     LOOK01..LOOK06 rows and kDefaultLook unchanged,
  6. reads game/service/catalog.py (which re-exports catalog_cosmetics.LOOKS): four entries with
     the same ids (8107..8110), codes, names, prices and colours as Cosmetics.hpp, buy-only,
  7. with --tree (a prepared source tree after Apply-Fork.py): the installed Shared/Game/
     Cosmetics.hpp matches the fork copy, the protocol still carries `look` in MatchPlayer and
     Spawn, and the client draws the look's model (GameWorld look_of/load_force_model, ModelStage
     live, WorldRenderer's model-look guard, Home's customize preview).

Standard library only. Sample files in devconsole/sample_soldier_v3 are generated when missing.
"""
from __future__ import annotations

import hashlib
import json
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
import install_soldiers  # noqa: E402

# code, cpp id, catalog id, name, price, model, desc start, colours (helmet, jacket, vest, trousers, gloves, accent)
V3 = [
    ("LOOK07", 7, 8107, "Standard V3", 900, "v3standard", "Plate carrier", (0x7A8260, 0xBCAA82, 0x5E6648, 0x6A7648, 0x463E32, 0x9E9A78)),
    ("LOOK08", 8, 8108, "Recon V3", 1000, "v3recon", "Boonie hat", (0xBEAE86, 0x828656, 0x9A8862, 0x726A4A, 0x68583E, 0xCEBC94)),
    ("LOOK09", 9, 8109, "Heavy V3", 1500, "v3heavy", "Face shield", (0x5E6650, 0x444C38, 0x363A30, 0x626A52, 0x2E2E2C, 0x4A585E)),
    ("LOOK10", 10, 8110, "Urban V3", 1200, "v3urban", "Dark navy SWAT", (0x485060, 0x28303E, 0x242832, 0x1E2028, 0x22242A, 0x8294AC)),
]
OLD_LOOKS = ["LOOK01", "LOOK02", "LOOK03", "LOOK04", "LOOK05", "LOOK06"]
MAX_BYTES = 20 * 1024 * 1024


def cpp_look_rows(text: str) -> dict[str, str]:
    """code -> the row text between braces in kLookTable."""
    rows = {}
    for m in re.finditer(r'\{(\d+),\s*"(LOOK\d+)",\s*"([^"]*)",(.*?)\},', text, re.S):
        rows[m.group(2)] = m.group(0)
    return rows


def add_template_accessory(data) -> None:
    """Adds one worn gear accessory (sf_o_delta_helmet, mounted on Bip01 Spine2) to the synthetic
    template force, so the installer's gear-copy path is exercised."""
    arch = Path(data) / "force" / "force_001.sff"
    entries = [(k, b) for k, b in sr.read_archive_all(arch)]
    pos = [(-10, 150, -10), (10, 150, -10), (10, 170, -10), (-10, 170, -10)]
    sub = {"material": 0, "vertices": [
        {"original": i, "pos": p, "normal": (0, 0, -1), "uv": [(0, 0), (1, 0), (1, 1), (0, 1)][i]} for i, p in enumerate(pos)],
        "indices": [0, 1, 2, 0, 2, 3]}
    acc = sr.new_model()
    acc["nodes"] = [{"name": "sf_o_delta_helmet", "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)}]
    acc["materials"] = [{"name": "EMFX Default", "layers": ["sf_o_delta_texture"]}]
    acc["meshes"] = [{"node": 0, "original_vertices": 4, "submeshes": [sub], "skin": []}]
    # The point skeleton names the mount bone; it carries the bone node itself, as the shipped
    # _point files do (the loader measures the accessory's centre against that bone).
    point = sr.new_model()
    point["nodes"] = [
        {"name": "root", "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "Bip01 Spine2", "parent": "root", "pos": (0, 60, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
        {"name": "sf_o_delta_helmet_point", "parent": "Bip01 Spine2", "pos": (0, 70, 0),
         "rot": (0, 0, 0, 1), "scale": (1, 1, 1)},
    ]
    entries += [("sf_c_delta\\sf_o_delta_helmet.lma", sr.write_lma(acc)),
                ("sf_c_delta\\sf_o_delta_helmet_point.lma", sr.write_lma(point)),
                ("sf_c_delta\\sf_o_delta_texture.tga", sample.make_tga())]
    sr.write_archive(arch, entries)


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
    with tempfile.TemporaryDirectory(prefix="soldierpack_install_") as td:
        data = sample.build_sample_data(Path(td))
        add_template_accessory(data)
        r1 = install_soldiers.install(data)
        h1 = hashlib.sha256(Path(r1["archive"]).read_bytes()).hexdigest()
        r2 = install_soldiers.install(data)
        h2 = hashlib.sha256(Path(r2["archive"]).read_bytes()).hexdigest()
        print(f"archive {r1['archive']}: {r1['files']} files, {r1['bytes']} bytes ({r1['bytes'] / 1048576:.2f} MB)")
        check(r1["files"] == r2["files"] and r1["bytes"] == r2["bytes"], "second install has the same file count and size")
        check(h1 == h2 and not r2["wrote"], "second install is byte-identical (idempotent, write skipped)")
        check(r1["bytes"] < MAX_BYTES, f"archive is under 20 MB ({r1['bytes'] / 1048576:.2f} MB)")
        ok, probs = install_soldiers.check(data)
        check(ok, "install_soldiers.check: " + "; ".join(probs))
        # A missing template force must fail with a clear message.
        with tempfile.TemporaryDirectory(prefix="soldierpack_bad_") as td2:
            empty = Path(td2) / "data"
            for d in ("area", "lobby", "force", "weapon"):
                (empty / d).mkdir(parents=True)
            (empty / "force" / "force_001.sff").write_bytes(sr.build_archive([("other\\x.txt", b"x")]))
            try:
                install_soldiers.install(empty)
                check(False, "install without the delta template force fails")
            except SystemExit as e:
                check("template force" in str(e) and "delta" in str(e), "missing template gives a clear message")

        index = sr.DataIndex(data)
        sets = {s["id"]: s for s in sr.force_sets(index)}
        bones = install_soldiers.skeleton_names()
        check(len(bones) == 51, "delta_skeleton.json has 51 bones")
        for code, _cid, _cat, _name, _price, model, _desc, _cols in V3:
            s = sets.get(model)
            check(s is not None, f"{model}: character folder sf_c_{model} found by DataIndex/force_sets")
            if not s:
                continue
            check(bool(s.get("bone")), f"{model}: bone rig in folder")
            body = next((p for p in s["pieces"] if p["name"] == "body"), None)
            check(body is not None, f"{model}: body piece in folder")
            if body:
                blob = index.read_key(body["key"])
                m = sr.read_model_bytes(blob) if blob else None
                check(bool(m and m["meshes"]), f"{model}: body LMA parses from archive")
                if m:
                    nodes = {n["name"] for n in m["nodes"]}
                    check(all(b in nodes for b in bones), f"{model}: all 51 Delta bone names present")
                    check(len(m["nodes"]) == 52, f"{model}: 52 nodes (51 bones + mesh node)")
                    layers = [x for mat in m["materials"] for x in mat.get("layers", []) if x]
                    check(len(layers) >= 4, f"{model}: has material layers")
                    for layer in layers:
                        found = index.resolve_texture(layer, body["key"], "force")
                        check(bool(found and found[1].startswith(b"\x89PNG")), f"{model}: texture for layer {layer}")
            check(any(k.startswith(f"sf_c_{model}/") for k in index._map), f"{model}: folder indexed in force pack")
            check(index.read_key(f"sf_c_{model}/fb_v3_face.png") is None, f"{model}: shared textures are not duplicated")
        for name in install_soldiers.SHARED_NAMES:
            blob = index.read_key(name)
            check(bool(blob and blob.startswith(b"\x89PNG")), f"shared texture {name} at archive root")
        # Worn gear from the template force (sf_o_delta_helmet + point + texture) is copied into
        # every look folder, so equipped accessories still mount on the same bone names.
        for model in ("v3standard", "v3recon", "v3heavy", "v3urban"):
            folder = f"sf_c_{model}"
            check(index.read_key(f"{folder}/sf_o_delta_helmet.lma") is not None, f"{model}: gear accessory copied")
            check(index.read_key(f"{folder}/sf_o_delta_helmet_point.lma") is not None, f"{model}: gear mount point copied")
        check(index.read_key("sf_o_delta_texture.tga") is not None, "gear accessory texture at archive root")

    # 5: Cosmetics.hpp table
    cos = (GAME / "fork/devcontent/Cosmetics.hpp").read_text(encoding="utf-8")
    rows = cpp_look_rows(cos)
    check(len(rows) == 10, f"kLookTable has 10 looks (found {len(rows)})")
    for code in OLD_LOOKS:
        check(code in rows, f"old look {code} still in table")
    for code, cid, _cat, name, price, model, desc, cols in V3:
        row = rows.get(code)
        check(row is not None, f"Cosmetics.hpp has {code}")
        if row:
            check(f"{{{cid}, \"{code}\", \"{name}\"," in row.replace("  ", " "), f"{code}: id {cid} and name {name}")
            hexes = "0x{:06X}".format
            col_tokens = ", ".join(hexes(c) for c in cols)
            check(col_tokens in row, f"{code}: swatch colours {col_tokens}")
            check(f", {price}, \"BUY IN SHOP\", false, \"{model}\", \"{desc}" in row, f"{code}: price {price}, model {model}, desc")
    check("inline constexpr u8 kDefaultLook = 1;" in cos, "default look is still LOOK01")
    check("inline const char* look_model(u8 id)" in cos, "look_model(id) helper present")
    ids = [m.group(1) for m in re.finditer(r'\{(\d+),\s*"LOOK\d+"', cos)]
    codes = list(rows.keys())
    check(len(ids) == len(set(ids)) and len(codes) == len(set(codes)), "look ids and codes do not collide")
    check("const char* model = nullptr;" in cos, "LookDef carries the model reference")

    # 6: service catalog
    sys.path.insert(0, str(GAME / "service"))
    import catalog  # noqa: E402
    import catalog_cosmetics  # noqa: E402
    by_code = {l["code"]: l for l in catalog.LOOKS}
    check(catalog.LOOKS is catalog_cosmetics.LOOKS, "catalog.py re-exports the cosmetics looks")
    all_ids = [l["id"] for l in catalog.LOOKS] + [c["id"] for c in catalog.CAMOS]
    check(len(all_ids) == len(set(all_ids)), "catalog cosmetic ids are unique")
    for code, _cid, cat_id, name, price, _model, _desc, cols in V3:
        c = by_code.get(code)
        check(c is not None, f"catalog has {code}")
        if c:
            check((c["id"], c["name"], c["price"]) == (cat_id, name, price), f"catalog {code}: id {cat_id}, name {name}, price {price}")
            check(c["unlock"]["metric"] == "" and c["unlock"]["target"] == 0, f"catalog {code}: no play unlock (bought with coins)")
            check(bool(c["unlock"]["text"]), f"catalog {code}: unlock text present")
            check(not c.get("starter"), f"catalog {code}: not a starter")
            want = "#%06X" % cols[0]
            check(c["colors"]["helmet"] == want, f"catalog {code}: helmet colour matches C++ ({want})")
            for key, val in zip(("helmet", "jacket", "vest", "trousers", "gloves", "accent"), cols):
                check(c["colors"][key] == "#%06X" % val, f"catalog {code}: {key} colour")
    starter = [l["code"] for l in catalog.LOOKS if l.get("starter")]
    check(starter == ["LOOK01"], "starter look is still LOOK01 only")
    # unlock_met: play never grants the V3 looks; the starter look is free.
    import catalog_cosmetics as cc  # noqa: E402
    maxed = {"xp": 999999, "stats": {"kills": 99999, "wins": 99999, "headshots": 99999}}
    for code in ("LOOK07", "LOOK08", "LOOK09", "LOOK10"):
        check(not cc.unlock_met(maxed, by_code[code]), f"service: {code} is not granted by play")
    check(cc.unlock_met({}, by_code["LOOK01"]), "service: LOOK01 starter is always owned")

    # 7: prepared tree wiring
    if tree:
        inst = (tree / "Shared/Game/Cosmetics.hpp").read_text(encoding="utf-8")
        check(inst == cos, "prepared tree Shared/Game/Cosmetics.hpp matches fork/devcontent/Cosmetics.hpp")
        proto = (tree / "Shared/Game/Protocol.hpp").read_text(encoding="utf-8")
        check(proto.count("u8 look = 0;") >= 2 and proto.count(", s.u8(look)") >= 2 or proto.count(", s.u8(look);") >= 1,
              "protocol carries the look id in MatchPlayer and Spawn")
        gw_h = (tree / "Client/Source/Game/World/GameWorld.hpp").read_text(encoding="utf-8")
        gw = (tree / "Client/Source/Game/World/GameWorld.cpp").read_text(encoding="utf-8")
        check("look_of(u8 force, const std::vector<u16>& parts, u8 look = 0)" in gw_h, "GameWorld::look_of takes the look id")
        check("load_force_model(u8 force, const std::vector<u16>& parts, u8 look = 0)" in gw_h, "GameWorld::load_force_model takes the look id")
        check("const std::string want = look_model(look) ? std::string(look_model(look)) : std::string(def->model);" in gw,
              "GameWorld picks the look's own model folder")
        check("look_of(mp.force, mp.parts, mp.look)" in gw and gw.count("look_of(p.force, p.parts, p.op_look)") >= 2,
              "GameWorld passes the look id in load and spawn")
        check(gw.count("look_of(") >= 5, "GameWorld passes the look at every look_of call")
        obj = (tree / "Client/Source/Game/World/Objectives.cpp").read_text(encoding="utf-8")
        check("look_of(p.force, p.parts, p.op_look)" in obj, "Objectives passes p.op_look to look_of")
        ms_h = (tree / "Client/Source/Game/Render/ModelStage.hpp").read_text(encoding="utf-8")
        ms = (tree / "Client/Source/Game/Render/ModelStage.cpp").read_text(encoding="utf-8")
        check("std::span<const u16> parts = {}, u8 look = 0" in ms_h, "ModelStage live/loading take a look id")
        check("look_model(look.look)" in ms, "ModelStage loads the look's own model folder")
        wr = (tree / "Client/Source/Game/Render/WorldRenderer.cpp").read_text(encoding="utf-8")
        check("if (look && look->model) look = nullptr;" in wr, "WorldRenderer does not recolour a model look")
        ui = (tree / "Shared/Game/UiLayout.hpp").read_text(encoding="utf-8")
        check("Rect tab[3], done, look[10]," in ui, "UiLayout Customize has ten look cards")
        home = (tree / "Client/Source/Game/Screens/Home.cpp").read_text(encoding="utf-8")
        check("if (li >= 10) break;" in home, "Home customize lists all ten looks")
        check("app.stage().live(f, 22.0f * std::sin(float(app.now()) * 0.6f), parts, look_id)" in home,
              "Home preview asks ModelStage for the chosen look's model")
        rules = (tree / "Shared/Game/Rules.hpp").read_text(encoding="utf-8")
        check("inline constexpr u32 kProtocolVersion = " in rules, "kProtocolVersion is defined once in Rules.hpp")

    print(f"{checks} checks, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
