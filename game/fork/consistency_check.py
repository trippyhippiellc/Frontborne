#!/usr/bin/env python3
"""Cross-round consistency check for the Frontborne fork.

Run from game/ on a prepared tree (after Get-Source.ps1 / Apply-Fork.py):

    py -3 fork/consistency_check.py

It reads the fork layer, the docs and the prepared C++ tree and checks the things that
collide when separate rounds land on the same files: the protocol number, the devcontent
copy list, patch numbers, sound cues vs manifests vs WAVs, the weapon table vs the shop
catalog, the keybind docs, the HUD throwable-row constants, the throwable server guards
and the BotNav fixed-array bounds. No third-party modules.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

G = Path(__file__).resolve().parent.parent
checks = 0
failures = 0


def check(ok: bool, what: str) -> None:
    global checks, failures
    checks += 1
    if not ok:
        failures += 1
        print(f"  [FAIL] {what}")


def read(rel: str) -> str:
    p = G / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def snake(name: str) -> str:
    s = re.sub(r"(?<!^)(?=[A-Z])", "_", name)
    s = re.sub(r"([A-Za-z])(\d)", r"\1_\2", s)
    return s.lower()


def main() -> int:
    # ── 1. Protocol number: one value in the code and the current-facing docs ──────
    rules_hpp = read("Shared/Game/Rules.hpp")
    m = re.search(r"kProtocolVersion\s*=\s*(\d+)", rules_hpp)
    protocol = int(m.group(1)) if m else -1
    check(protocol > 0, "Rules.hpp defines kProtocolVersion")
    readme = read("README.md")
    m = re.search(r"Frontborne's protocol version is (\d+)", readme)
    check(m is not None and int(m.group(1)) == protocol, "README top protocol number matches Rules.hpp")
    throw_doc = read("docs/THROWABLES.md")
    m = re.search(r"kProtocolVersion`?\s+is\s+\*\*(\d+)\*\*", throw_doc)
    check(m is not None and int(m.group(1)) == protocol, "docs/THROWABLES.md protocol number matches Rules.hpp")
    for rel in ("README.md", "docs/BOTS.md", "docs/MOVEMENT.md", "docs/HUD.md", "docs/MINIMAP.md",
                "docs/KEYBINDS.md", "docs/WEAPONS.md", "docs/PERF.md", "docs/COMBAT.md",
                "docs/FEEDBACK.md", "docs/TRANSITIONS.md", "docs/CONTROLLER.md", "fork/FRAG.md",
                "docs/SOLDIERS.md", "docs/FREE_FOR_ALL.md", "docs/GUNSMITH.md"):
        text = read(rel)
        for hit in re.finditer(r"kProtocolVersion\s*=\s*(\d+)", text):
            check(int(hit.group(1)) == protocol, f"{rel}: kProtocolVersion = {hit.group(1)} matches the code")
        for hit in re.finditer(r"protocol\s+\*\*(\d+)\*\*\s+still handshakes", text):
            check(int(hit.group(1)) == protocol, f"{rel}: protocol test number matches the code")
        for hit in re.finditer(r"\(protocol\s+(\d+),", text):
            check(int(hit.group(1)) == protocol, f"{rel}: protocol reference matches the code")
    # No client/server file hard-codes a protocol number instead of using the constant.
    hard = []
    for rel in list((G / "Client/Source/Game").rglob("*")) + list((G / "Server/Source").rglob("*")):
        if rel.suffix not in (".cpp", ".hpp"):
            continue
        for line in rel.read_text(encoding="utf-8", errors="ignore").splitlines():
            if re.search(r"\b(?:version|protocol)\s*=\s*(?:2[5-9]|3[0-9]|4[0-9])\b", line) and "kProtocolVersion" not in line:
                # Options fields such as binds_version = 2 are not protocol numbers; only flag
                # obvious wire version assignments.
                if re.search(r"(?i)protocol", line) or re.search(r"\bgame_version\s*=", line):
                    hard.append(f"{rel.relative_to(G)}: {line.strip()}")
    check(not hard, "no client/server code hard-codes the protocol number")

    # ── 2. Every fork/devcontent file is copied by Get-Source.ps1 ─────────────────
    get_source = read("Get-Source.ps1")
    dev_dir = G / "fork" / "devcontent"
    dev_files = sorted(p.name for p in dev_dir.iterdir() if p.is_file()) if dev_dir.is_dir() else []
    m = re.search(r"foreach\s*\(\$f in @\((.*?)\)\)", get_source, re.S)
    copied = re.findall(r"'([A-Za-z0-9_]+\.(?:hpp|cpp))'", m.group(1)) if m else []
    check(set(dev_files) == set(copied), "Get-Source.ps1 copies every fork/devcontent file (and no missing file)")
    for name in dev_files:
        check((G / "Shared" / "Game" / name).is_file(), f"prepared tree has Shared/Game/{name}")
    check(get_source.find("'BotNav.hpp'") >= 0, "Get-Source.ps1 lists BotNav.hpp")

    # ── 3. Patch numbers are unique and patch targets exist ──────────────────────
    patch_dir = G / "fork" / "patches"
    patches = sorted(patch_dir.glob("*.patch")) if patch_dir.is_dir() else []
    prefixes = [p.name.split("-", 1)[0] for p in patches]
    check(len(prefixes) == len(set(prefixes)), "patch filename prefixes are unique")
    bad_names = [p.name for p in patches if not re.match(r"^\d{4}[a-z]?-.+\.patch$", p.name)]
    check(not bad_names, f"all patch names follow NNNN[suffix]-File.patch ({bad_names[:3]})")
    missing_targets = []
    for p in patches:
        text = p.read_text(encoding="utf-8", errors="ignore")
        tm = re.search(r"^\+\+\+ b/(.+)$", text, re.M)
        target = tm.group(1).split('\t')[0].strip() if tm else ''
        if not target or not (G / target).is_file():
            missing_targets.append(p.name)
    check(not missing_targets, f"every patch target exists in the prepared tree ({missing_targets[:3]})")
    for rel, pattern in (("README.md", r"(\d+) small unified diffs"), ("README.md", r"fork/patches/\s+(\d+) unified diffs")):
        hit = re.search(pattern, read(rel))
        check(hit is not None and int(hit.group(1)) == len(patches), f"{rel}: patch count {len(patches)} in '{pattern}'")

    # ── 4. Sounds: enum == kCues == manifests; every cue has a WAV ───────────────
    sounds_hpp = read("Client/Source/Game/Audio/Sounds.hpp")
    sounds_cpp = read("Client/Source/Game/Audio/Sounds.cpp")
    m = re.search(r"enum class Cue[^{]*\{(.*?)\};", sounds_hpp, re.S)
    enum = []
    if m:
        body = re.sub(r"//.*", "", m.group(1))
        enum = [x.strip().split("=")[0].strip() for x in body.split(",") if x.strip()]
        enum = [e for e in enum if e != "Count"]
    mm = re.search(r"kCues\[\]\s*=\s*\{(.*?)\n\};", sounds_cpp, re.S)
    rows = re.findall(r'\{\s*"([a-z0-9_]+)"\s*,\s*"([^"]+)"', mm.group(1)) if mm else []
    row_ids = [r[0] for r in rows]
    check(len(enum) == len(set(enum)) and len(row_ids) == len(set(row_ids)), "Cue enum and kCues have no duplicates")
    norm = lambda x: x.replace('_', '').lower()
    check({norm(e) for e in enum} == {norm(i) for i in row_ids}, "Sounds.hpp Cue enum matches Sounds.cpp kCues ids")
    check(all(f == i + ".wav" or f == "music/" + i + ".wav" for i, f in rows), "kCues WAV names match their ids (or music/)")
    base_man = json.loads(read("audio/manifest.json") or "{}")
    music_man = json.loads(read("audio/music_manifest.json") or "{}")
    base_ids = [c["id"] for c in base_man.get("cues", [])]
    music_ids = [c["id"] for c in music_man.get("cues", [])]
    check(len(base_ids) == len(set(base_ids)) and len(music_ids) == len(set(music_ids)), "audio manifests have no duplicate cue ids")
    check(set(row_ids) == set(base_ids) | set(music_ids), "kCues ids equal audio manifest + music manifest cue ids")
    check(all((G / "audio" / f).is_file() for _, f in rows), "every kCues WAV file exists (run gen_audio.py and audio_music.py)")

    # ── 5. Rules.cpp weapon rows vs service/catalog.py ───────────────────────────
    rules_cpp = read("Shared/Game/Rules.cpp")
    krows = re.findall(
        r'\{\s*(\d+),\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)",\s*WeaponClass::(\w+),\s*(\d+),\s*(true|false)',
        rules_cpp,
    )
    ids = [int(r[0]) for r in krows]
    codes = [r[1] for r in krows]
    models = [r[2] for r in krows]
    check(len(ids) == len(set(ids)), "Rules.cpp weapon ids are unique")
    check(len(codes) == len(set(codes)), "Rules.cpp weapon codes are unique")
    check(len(models) == len(set(models)), "Rules.cpp weapon models are unique")
    check(len(krows) == 88, f"Rules.cpp has 88 weapon rows ({len(krows)})")
    rules_by_id = {int(r[0]): r for r in krows}
    sys.path.insert(0, str(G / "service"))
    try:
        import catalog  # type: ignore
        weapons = catalog.WEAPONS
        check(len(weapons) == len({w["id"] for w in weapons}), "catalog ids are unique")
        check(len(weapons) == len({w["code"] for w in weapons}), "catalog codes are unique")
        slot_map = {"Pistol": "secondary", "Shotgun": "secondary", "Knife": "melee", "Grenade": "throw"}
        for w in weapons:
            row = rules_by_id.get(w["id"])
            ok = row is not None and (
                row[1], row[2], row[3], row[4], int(row[5])
            ) == (w["code"], w["model"], w["name"], w["klass"], w["sp_price"])
            check(bool(ok), f"catalog entry {w['code']} matches Rules.cpp row (id/code/model/name/class/SP price)")
            if w["code"] in ("A601", "A602", "A603", "A604", "A605", "A606"):
                check(w["price"] == w["sp_price"] // 100, f"catalog {w['code']} coin price = SP / 100")
            check(w["slot"] == slot_map.get(w["klass"], "primary"), f"catalog {w['code']} slot matches its class")
        for code in catalog.STARTER_CODES:
            check(any(w["code"] == code for w in weapons), f"starter code {code} is in the catalog")
    except Exception as exc:  # missing service folder or syntax error
        check(False, f"service/catalog.py could not be loaded: {exc}")

    # ── 6. Keybind docs list every action and its bind_<key> line ────────────────
    settings_cpp = read("Client/Source/Game/Settings.cpp")
    actions = re.findall(r'\{"([a-z0-9_]+)",\s*"[A-Z0-9_]+",\s*"([^"]+)",\s*([^,]+),\s*([^}]+)\}', settings_cpp)
    keybinds_doc = read("docs/KEYBINDS.md")
    check(len(actions) > 0, "Settings.cpp kActions parsed")
    for key, label, _default, _pad in actions:
        check(f"`bind_{key}`" in keybinds_doc, f"docs/KEYBINDS.md lists bind_{key}")
        check(label.split("(")[0].strip()[:12] in keybinds_doc or label in keybinds_doc,
              f"docs/KEYBINDS.md mentions the action label '{label}'")
    # The two default aliases (F and V) are the only duplicate default keys.
    defaults = [d.strip() for _, _, d, _ in actions]
    check(defaults.count("'F'") == 2 and defaults.count("'V'") == 2, "only the two default key pairs share a default key")

    # ── 7. HUD throwable row constants agree with the three throwable kinds ───────
    hudf = read("Shared/Game/HudFeedback.hpp")
    throw_hpp = read("Shared/Game/Throwables.hpp")
    mk = re.search(r"inline constexpr (?:u8|int) kKinds\s*=\s*(\d+)", throw_hpp or read("fork/devcontent/Throwables.hpp"))
    mt = re.search(r"inline constexpr int kThrowRowCount\s*=\s*(\d+)", hudf)
    check(mk is not None and mt is not None and int(mt.group(1)) == int(mk.group(1)) + 1,
          "kThrowRowCount is the three throwable kinds plus the cycle hint row")
    for token in ("kThrowRowPitch", "kThrowRowLift"):
        check(token in hudf, f"HudFeedback.hpp defines {token}")

    # ── 8. Throwables server guards and spawn reset ──────────────────────────────
    match_cpp = read("Server/Source/Match.cpp")
    spawn_m = re.search(r"void Match::spawn\(Player& p, double now\) \{(.*?)\n\}", match_cpp, re.S)
    spawn_body = spawn_m.group(1) if spawn_m else ""
    for field in ("p.frags = 1", "p.smokes = ::lsf::thrown::kCarry", "p.flashes = ::lsf::thrown::kCarry",
                  "p.frag_cooking = false", "p.blind_until = 0"):
        check(field in spawn_body, f"Match::spawn resets {field}")
    for fn in ("on_frag_action", "on_smoke_action", "on_flash_action"):
        fm = re.search(rf"void Match::{fn}\(Player& p, const FragAction& m, double now\) \{{(.*?)\n\}}", match_cpp, re.S)
        body = fm.group(1) if fm else ""
        check(bool(body), f"Match::{fn} exists")
        head = body[:400]
        check("phase_ != Phase::Live" in head and "!p.alive" in head and "p.downed" in head and "p.left" in head,
              f"Match::{fn} rejects dead, downed, left and post-match throws")
    for fn, count in (("on_smoke_action", "p.smokes"), ("on_flash_action", "p.flashes")):
        fm = re.search(rf"void Match::{fn}\(Player& p, const FragAction& m, double now\) \{{(.*?)\n\}}", match_cpp, re.S)
        body = fm.group(1) if fm else ""
        check(f"{count} == 0" in body, f"Match::{fn} rejects a throw with no grenade left")
        check("live >= ::lsf::thrown::kMaxLive" in body and "mine >= ::lsf::thrown::kMaxPerPlayer" in body,
              f"Match::{fn} enforces the live and per-player caps")
    check("void Match::clear_frags()" in match_cpp and "p.blind_until = 0" in match_cpp,
          "clear_frags clears live throwables and blinds")

    # ── 9. BotNav fixed arrays and empty-graph guards ────────────────────────────
    botnav = read("Shared/Game/BotNav.hpp")
    for token, what in (
        ("n_nodes_ >= u16(kMaxNodes)", "node count guard"),
        ("n_links_ + 2 > u16(kMaxLinks)", "link count guard"),
        ("degree[i] >= kMaxLinksPerNode", "per-node link cap"),
        ("if (n_nodes_ == 0) return false;", "empty graph plan guard"),
        ("if (n_nodes_ >= u16(kMaxNodes)) return -1;", "seed node guard"),
    ):
        check(token in botnav, f"BotNav.hpp has the {what}")
    bots_cpp = read("Server/Source/Bots.cpp")
    check("map_->bot_nav" in bots_cpp and "b.follow" in bots_cpp, "bot_think falls back when the nav plan fails")

    # ── 10. Gunsmith: data JSON, generator --check and generated header in sync ───
    import subprocess
    gs_json = json.loads(read("data/gunsmith_parts.json") or "{}")
    gs_json["parts"] = list(gs_json.get("parts", []))
    for extra in sorted((G / "data").glob("gunsmith_parts_*.json")):
        gs_json["parts"].extend(json.loads(extra.read_text(encoding="utf-8")).get("parts", []))
    gs_slots = [s["id"] for s in gs_json.get("slots", [])]
    expected_slots = ["receiver", "barrel", "muzzle", "handguard", "underbarrel", "rear_grip", "stock",
                      "magazine", "ammo", "optic", "reticle", "laser", "skin", "charm"]
    check(gs_slots == expected_slots, "data/gunsmith_parts.json defines the 14 slots in fixed order")
    gs_parts = gs_json.get("parts", [])
    gs_ids = [p["id"] for p in gs_parts]
    gs_codes = [p["code"] for p in gs_parts]
    check(len(gs_ids) == len(set(gs_ids)) and len(gs_codes) == len(set(gs_codes)), "gunsmith parts have unique ids and codes")
    gs_platforms = {p["id"] for p in gs_json.get("platforms", [])}
    gs_cosmetic = {s["id"] for s in gs_json.get("slots", []) if s.get("cosmetic")}
    gs_bad = []
    for p in gs_parts:
        ch = p.get("changes", {})
        if not p.get("asset") or p["slot"] not in gs_slots or not set(p.get("platforms", [])) <= gs_platforms:
            gs_bad.append(p.get("code", "?"))
        if p["slot"] in gs_cosmetic and any(abs(float(v)) > 1e-9 for v in ch.values()):
            gs_bad.append(p.get("code", "?") + " (cosmetic with stats)")
    check(not gs_bad, f"every gunsmith part has asset, valid slot and platforms; cosmetic parts change no stats ({gs_bad[:3]})")
    gs_hpp = read("fork/devcontent/GunsmithParts.hpp")
    check(f"kSlotCount = {len(gs_slots)}" in gs_hpp and f"kPartCount = {len(gs_parts)}" in gs_hpp,
          "GunsmithParts.hpp slot and part counts match the JSON")
    check(Path("tools/gunsmith/gen_gunsmith.py").is_file() and Path("data/gunsmith_parts.json").is_file(),
          "Gunsmith source files exist in the prepared tree (tools/gunsmith, data)")
    if Path("tools/gunsmith/gen_gunsmith.py").is_file():
        gen = subprocess.run([sys.executable, "tools/gunsmith/gen_gunsmith.py", "--check"], cwd=str(G),
                             capture_output=True, text=True)
        check(gen.returncode == 0, f"tools/gunsmith/gen_gunsmith.py --check passes ({gen.stdout.strip() or gen.stderr.strip()})")
    v3_file = G / "data" / "gunsmith_parts_v3.json"
    if v3_file.is_file():
        v3 = json.loads(v3_file.read_text(encoding="utf-8"))
        v3_parts = {p["code"]: p for p in gs_parts}
        v3_mods = v3.get("modules", [])
        v3_bad = [m.get("module") for m in v3_mods
                  if m.get("gunsmith_code") not in v3_parts or v3_parts[m["gunsmith_code"]]["slot"] != m.get("slot")]
        check(not v3_bad and not v3.get("unmapped_modules"),
              f"data/gunsmith_parts_v3.json maps every V3 module to a part in the same slot ({v3_bad[:3]})")
        v3_skin = (v3.get("skin") or {}).get("part_code", "")
        check(v3_skin in v3_parts and v3_parts[v3_skin]["slot"] == "skin",
              f"V3 skin maps to a skin part ({v3_skin})")
        v3_budgets = v3.get("budgets", {})
        check(v3_budgets == {"fp": 20000, "tp": 14000, "icon": 3000}, "V3 budgets stay fp 20000 / tp 14000 / icon 3000")
        check(f"kV3ModuleCount = {len(v3_mods)}" in gs_hpp and f"kV3SocketCount = {len(v3.get('sockets', {}))}" in gs_hpp
              and f'kV3SkinPartCode = "{v3_skin}"' in gs_hpp
              and "kV3BudgetFp = 20000, kV3BudgetTp = 14000, kV3BudgetIcon = 3000" in gs_hpp,
              "GunsmithParts.hpp V3 module/socket table, skin and budgets match gunsmith_parts_v3.json")
        check("GS174" in v3_parts and v3_parts["GS174"]["slot"] == "reticle",
              "GS174 Cross Reticle part is in the gunsmith parts list")
        check((G / "fork" / "devcontent" / "V3Kits.hpp").is_file() and "V3Kits.hpp" in read("Get-Source.ps1"),
              "V3Kits.hpp (kit save format and kit message) is copied by Get-Source.ps1")
    att = G / "fork" / "devcontent" / "Attachments.hpp"
    att_text = att.read_text(encoding="utf-8", errors="ignore") if att.is_file() else ""
    for token in ("compute_gun_stats", "attach_weapon", "sanitize_kit", "roll_br_kit", "attach_effect_text"):
        check(token in att_text, f"Attachments.hpp defines {token}")

    print(f"consistency_check: {checks} checks, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
