#!/usr/bin/env python3
"""Generate Shared/Game/GunsmithParts.hpp from data/gunsmith_parts.json.

Usage (from game/):
  py -3 tools/gunsmith/gen_gunsmith.py            write fork/devcontent/GunsmithParts.hpp
  py -3 tools/gunsmith/gen_gunsmith.py --check    exit 1 if the committed header is stale

The JSON files in data/ (gunsmith_parts.json plus gunsmith_parts_*.json part lists) are the one
source of truth for the modular weapon (Gunsmith) slots and parts.
The service (service/catalog_attachments.py) reads the same JSON at run time. This generator
turns it into a constexpr header for the client and server. No third-party modules.

gunsmith_parts_v3.json is read too: its "parts" list adds the new V3 part entries (GS174 Cross
Reticle), and its sockets/modules become the M4A1 V3 module and socket tables (kV3Sockets,
kV3Modules) used by fork/devcontent/V3Kits.hpp (modular placement, kit save, kit message).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "gunsmith_parts.json"
PARTS_GLOB = "gunsmith_parts_*.json"
OUT = ROOT / "fork" / "devcontent" / "GunsmithParts.hpp"
STATS = ["damage", "accuracy", "recoil_control", "mobility", "handling", "ads_time", "reload_time", "magazine_capacity"]
REQUIRED_SLOTS = ["receiver", "barrel", "muzzle", "handguard", "underbarrel", "rear_grip", "stock",
                  "magazine", "ammo", "optic", "reticle", "laser", "skin", "charm"]


def cstr(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def num(x):
    v = float(x)
    if abs(v - round(v)) < 1e-9:
        return "%.1ff" % v
    return ("%.4f" % v).rstrip("0").rstrip(".") + "f"


def fnum(x):
    # Full float precision for socket positions (repr round-trips exactly, e.g. -18.0258f).
    return repr(float(x)) + "f"


V3_BUDGETS = {"fp": 20000, "tp": 14000, "icon": 3000}
V3_COPIED_FIELDS = ("price", "unlock_level", "colour", "starter", "zoom", "reticle", "sound", "changes")


def validate(data):
    errs = []
    slots = data.get("slots", [])
    ids = [s["id"] for s in slots]
    if ids != REQUIRED_SLOTS:
        errs.append("slots must be exactly %s in order (got %s)" % (REQUIRED_SLOTS, ids))
    cosmetic = {s["id"]: bool(s.get("cosmetic")) for s in slots}
    platforms = [p["id"] for p in data.get("platforms", [])]
    if len(platforms) > 128:
        errs.append("at most 128 platforms fit the two 64-bit masks (got %d)" % len(platforms))
    if len(set(platforms)) != len(platforms):
        errs.append("duplicate platform ids")
    pset = set(platforms)
    limit = int(data.get("part_limit", 5))
    if limit < 0:
        errs.append("part_limit must be >= 0")
    codes, pids = set(), set()
    for p in data.get("parts", []):
        tag = "%s/%s" % (p.get("code"), p.get("id"))
        if p.get("slot") not in ids:
            errs.append(tag + ": unknown slot " + str(p.get("slot")))
        if p.get("code") in codes:
            errs.append(tag + ": duplicate code")
        if p.get("id") in pids:
            errs.append(tag + ": duplicate id")
        codes.add(p.get("code"))
        pids.add(p.get("id"))
        if not p.get("asset"):
            errs.append(tag + ": missing asset")
        if not p.get("platforms"):
            errs.append(tag + ": no compatible platforms")
        for m in p.get("platforms", []):
            if m not in pset:
                errs.append(tag + ": unknown platform " + str(m))
        ch = p.get("changes", {})
        for k, v in ch.items():
            if k not in STATS:
                errs.append(tag + ": unknown stat " + k)
            try:
                float(v)
            except (TypeError, ValueError):
                errs.append(tag + ": stat %s is not a number" % k)
        # Phase 0: every part is a trade (helps one stat, costs another). No zero-change parts,
        # no all-positive parts, and no cosmetic slot exempt from stats.
        vals = [float(ch.get(k, 0)) for k in STATS]
        if not any(v > 1e-9 for v in vals) or not any(v < -1e-9 for v in vals):
            errs.append(tag + ": part must be a trade (needs one positive and one negative stat change)")
        for k in ("price", "unlock_level", "id"):
            if not isinstance(p.get(k, 0), int):
                errs.append(tag + ": %s must be an integer" % k)
    for m, n in data.get("mode_part_limits", {}).items():
        if not isinstance(n, int) or n < 0:
            errs.append("mode_part_limits[%s] must be a non-negative integer" % m)
    v3 = data.get("v3")
    if v3:
        by_code = {p.get("code"): p for p in data.get("parts", [])}
        socks = v3.get("sockets", {})
        if not socks:
            errs.append("v3: no sockets")
        names = set()
        for m in v3.get("modules", []):
            tag = "v3 module %s" % m.get("module")
            if not m.get("module") or m.get("module") in names:
                errs.append(tag + ": missing or duplicate module name")
            names.add(m.get("module"))
            if m.get("slot") not in ids:
                errs.append(tag + ": unknown slot " + str(m.get("slot")))
            p = by_code.get(m.get("gunsmith_code"))
            if p is None:
                errs.append(tag + ": part code %s is not in the Gunsmith parts" % m.get("gunsmith_code"))
                continue
            if p.get("id") != m.get("gunsmith_part_id"):
                errs.append(tag + ": part id %s != %s in parts" % (m.get("gunsmith_part_id"), p.get("id")))
            if p.get("slot") != m.get("slot"):
                errs.append(tag + ": slot %s != part slot %s" % (m.get("slot"), p.get("slot")))
            if p.get("asset") != m.get("gunsmith_asset"):
                errs.append(tag + ": asset %s != part asset %s" % (m.get("gunsmith_asset"), p.get("asset")))
            if "m4a1" not in p.get("platforms", []):
                errs.append(tag + ": %s is not for m4a1" % p.get("code"))
            pv = m.get("part_values")
            if not isinstance(pv, dict):
                errs.append(tag + ": part_values missing")
            else:
                for f in V3_COPIED_FIELDS:
                    if pv.get(f) != p.get(f):
                        errs.append(tag + ": part_values.%s must copy %s from %s" % (f, f, p.get("code")))
            sk = m.get("socket")
            if sk != "M4A1_ROOT" and sk not in socks:
                errs.append(tag + ": unknown socket " + str(sk))
            files = m.get("files") or {}
            for f in ("texture_stem", "lma", "dds"):
                src = m if f == "texture_stem" else files
                if not src.get(f):
                    errs.append(tag + ": missing " + f)
            if not isinstance(m.get("tris"), int) or m.get("tris", 0) <= 0:
                errs.append(tag + ": tris must be a positive integer")
            if int(m.get("atlas_size", 0)) not in (256, 512, 1024, 2048):
                errs.append(tag + ": atlas_size must be 256/512/1024/2048")
        if v3.get("unmapped_modules"):
            errs.append("v3: unmapped modules remain: %s" % v3["unmapped_modules"])
        skin = v3.get("skin") or {}
        sp = by_code.get(skin.get("part_code"))
        if sp is None or sp.get("slot") != "skin":
            errs.append("v3: skin part %s is not a skin part" % skin.get("part_code"))
        if v3.get("budgets") != V3_BUDGETS:
            errs.append("v3: budgets must stay %s (got %s)" % (V3_BUDGETS, v3.get("budgets")))
        if not v3.get("covers_weapon"):
            errs.append("v3: covers_weapon missing")
    return errs


def emit_array(a, row_type, name, count_name, rows):
    """Write one constexpr row array and its count constant.

    C++ has no zero-size array, and MSVC rejects `Row name[] = {};` (error C2466). An empty
table therefore gets one zero placeholder row and the count stays 0, so no code reads it.
    """
    a("inline constexpr %s %s[] = {" % (row_type, name))
    if rows:
        for r in rows:
            a("    " + r)
    else:
        a("    {},  // placeholder row: %s is 0, so this row is never read" % count_name)
    a("};")
    a("inline constexpr std::size_t %s = %d;" % (count_name, len(rows)))


def render(data):
    lines = []
    a = lines.append
    a("// GENERATED by tools/gunsmith/gen_gunsmith.py from data/gunsmith_parts.json.")
    a("// Do not edit by hand: change the JSON and run the generator (consistency_check.py checks it).")
    a("#pragma once")
    a("")
    a("#include <cstddef>")
    a("#include <cstdint>")
    a("")
    a("namespace lsf::gunsmith_data {")
    a("")
    a("struct SlotRow {")
    a("    const char* id;")
    a("    const char* name;")
    a("    const char* short_name;")
    a("    bool cosmetic;")
    a("    const char* socket;")
    a("};")
    emit_array(a, "SlotRow", "kSlots", "kSlotCount", [
        "{%s, %s, %s, %s, %s}," % (cstr(s["id"]), cstr(s["name"]), cstr(s["short"]),
                                    "true" if s.get("cosmetic") else "false", cstr(s.get("socket", "")))
        for s in data["slots"]])
    a("")
    a("struct PlatformRow {")
    a("    const char* id;")
    a("    const char* weapon_code;")
    a("    const char* klass;")
    a("};")
    emit_array(a, "PlatformRow", "kPlatforms", "kPlatformCount", [
        "{%s, %s, %s}," % (cstr(p["id"]), cstr(p.get("weapon", "")), cstr(p.get("klass", "")))
        for p in data["platforms"]])
    a("")
    a("inline constexpr int kPartLimit = %d;" % int(data.get("part_limit", 5)))
    a("")
    a("struct ModeLimitRow {")
    a("    const char* mode;")
    a("    int limit;")
    a("};")
    ml = data.get("mode_part_limits", {})
    emit_array(a, "ModeLimitRow", "kModeLimits", "kModeLimitCount", [
        "{%s, %d}," % (cstr(m), int(n)) for m, n in ml.items()])
    a("")
    # Slot index and platform mask.
    slot_index = {s["id"]: i for i, s in enumerate(data["slots"])}
    pindex = {p["id"]: i for i, p in enumerate(data["platforms"])}
    a("struct PartRow {")
    a("    std::uint16_t id;")
    a("    const char* code;")
    a("    const char* name;")
    a("    std::uint8_t slot;")
    a("    std::uint64_t platforms_lo;")
    a("    std::uint64_t platforms_hi;")
    a("    const char* asset;")
    a("    std::uint32_t price;")
    a("    std::uint16_t unlock_level;")
    a("    std::uint32_t colour;")
    a("    bool starter;")
    a("    bool cosmetic;")
    a("    float damage, accuracy, recoil_control, mobility, handling, ads_time, reload_time, magazine_capacity;")
    a("    float zoom;")
    a("    const char* reticle;")
    a("    const char* sound;")
    a("    std::uint8_t change_count;")
    a("};")
    part_rows = []
    for p in data["parts"]:
        ch = p.get("changes", {})
        mask_lo = 0
        mask_hi = 0
        for m in p["platforms"]:
            idx = pindex[m]
            if idx < 64:
                mask_lo |= 1 << idx
            else:
                mask_hi |= 1 << (idx - 64)
        colour = p.get("colour", "#FFFFFF").lstrip("#")
        try:
            colour_val = int(colour, 16) | 0xFF000000
        except ValueError:
            colour_val = 0xFFFFFFFF
        change_count = sum(1 for k in STATS if abs(float(ch.get(k, 0))) > 1e-9)
        cosmetic = bool(data["slots"][slot_index[p["slot"]]].get("cosmetic"))
        vals = ", ".join(num(ch.get(k, 0)) for k in STATS)
        part_rows.append("{%d, %s, %s, %d, 0x%Xull, 0x%Xull, %s, %d, %d, 0x%08Xu, %s, %s, %s, %s, %s, %s, %d}," % (
            int(p["id"]), cstr(p["code"]), cstr(p["name"]), slot_index[p["slot"]], mask_lo, mask_hi,
            cstr(p["asset"]), int(p.get("price", 0)), int(p.get("unlock_level", 0)), colour_val,
            "true" if p.get("starter") else "false", "true" if cosmetic else "false",
            vals, num(p.get("zoom", 1.0)), cstr(p.get("reticle", "")), cstr(p.get("sound", "")), change_count))
    emit_array(a, "PartRow", "kParts", "kPartCount", part_rows)
    a("")
    v3 = data.get("v3")
    if v3:
        by_code = {p["code"]: p for p in data["parts"]}
        socks = v3.get("sockets", {})
        a("// M4A1 V3 module and socket table (from data/gunsmith_parts_v3.json; origin test1.blend).")
        a("// Positions are M4A1_ROOT child-local model units (same numbers as the manifest sockets).")
        a("struct V3SocketRow {")
        a("    const char* name;")
        a("    float x, y, z;")
        a("};")
        emit_array(a, "V3SocketRow", "kV3Sockets", "kV3SocketCount", [
            "{%s, %s, %s, %s}," % (cstr(name), fnum(socks[name][0]), fnum(socks[name][1]), fnum(socks[name][2]))
            for name in sorted(socks)])
        a("")
        a("// One row per exported V3 module: the LMA/DDS pair to load and where it sits.")
        a("// socket \"M4A1_ROOT\" is the root module (receiver base mesh); other sockets are kV3Sockets rows.")
        a("struct V3ModuleRow {")
        a("    const char* module;")
        a("    std::uint8_t slot;")
        a("    std::uint16_t part_id;")
        a("    const char* part_code;")
        a("    const char* asset;")
        a("    const char* socket;")
        a("    const char* lma;")
        a("    const char* dds;")
        a("    const char* texture_stem;")
        a("    std::uint32_t tris;")
        a("    std::uint16_t atlas_size;")
        a("};")
        emit_array(a, "V3ModuleRow", "kV3Modules", "kV3ModuleCount", [
            "{%s, %d, %d, %s, %s, %s, %s, %s, %s, %d, %d}," % (
                cstr(m["module"]), slot_index[m["slot"]], int(m["gunsmith_part_id"]), cstr(m["gunsmith_code"]),
                cstr(m["gunsmith_asset"]), cstr(m["socket"]), cstr(m["files"]["lma"]), cstr(m["files"]["dds"]),
                cstr(m["texture_stem"]), int(m["tris"]), int(m["atlas_size"]))
            for m in sorted(v3.get("modules", []), key=lambda m: (slot_index[m["slot"]], m["module"]))])
        a("")
        skin = v3.get("skin") or {}
        skin_code = skin.get("part_code", "")
        a("// V3 kit scope and baked skin (DUNE camo + BLACK finish atlas -> part code below).")
        a("inline constexpr const char* kV3WeaponCode = %s;" % cstr(v3.get("covers_weapon", "")))
        a("inline constexpr const char* kV3SkinPartCode = %s;" % cstr(skin_code))
        a("inline constexpr std::uint16_t kV3SkinPartId = %d;" % (int(by_code[skin_code]["id"]) if skin_code in by_code else 0))
        a("inline constexpr std::uint32_t kV3BudgetFp = %d, kV3BudgetTp = %d, kV3BudgetIcon = %d;" % (
            v3["budgets"]["fp"], v3["budgets"]["tp"], v3["budgets"]["icon"]))
        a("")
    a("}  // namespace lsf::gunsmith_data")
    a("")
    return "\n".join(lines)


def load_data():
    """The base file (version, limit, slots, platforms) plus every gunsmith_parts_*.json part list."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    parts = list(data.get("parts", []))
    for extra in sorted(DATA.parent.glob(PARTS_GLOB)):
        parts.extend(json.loads(extra.read_text(encoding="utf-8")).get("parts", []))
    data["parts"] = parts
    v3_path = DATA.parent / "gunsmith_parts_v3.json"
    if v3_path.is_file():
        data["v3"] = json.loads(v3_path.read_text(encoding="utf-8"))
    return data


def main():
    data = load_data()
    errs = validate(data)
    if errs:
        for e in errs:
            print("gunsmith data error:", e)
        return 1
    text = render(data)
    if "--check" in sys.argv[1:]:
        cur = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if cur != text:
            print("GunsmithParts.hpp is stale: run tools/gunsmith/gen_gunsmith.py")
            return 1
        v3 = data.get("v3") or {}
        print("gunsmith: header matches data (%d slots, %d platforms, %d parts, %d v3 modules, %d v3 sockets)" % (
            len(data["slots"]), len(data["platforms"]), len(data["parts"]),
            len(v3.get("modules", [])), len(v3.get("sockets", {}))))
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    v3 = data.get("v3") or {}
    print("wrote", OUT, "(%d parts, %d v3 modules, %d v3 sockets)" % (
        len(data["parts"]), len(v3.get("modules", [])), len(v3.get("sockets", {}))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
