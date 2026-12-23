"""Map exported M4A1 V3 modules to the 14 Gunsmith slots and to real part ids on main.

Reads the export manifest (game/assets/m4a1_v3/out/m4a1_v3_manifest.json) and the
Gunsmith data files, verifies that every mapped part code exists for the m4a1
platform, and writes game/data/gunsmith_parts_v3.json.

Decisions applied (Austin, step F round):
- reticle_CROSS gets a real part entry GS174 (id 7174, cosmetic like the other
  reticles, values copied from GS173 Mil-Dot Reticle) so all four reticles are
  selectable.
- Skin: one finish for now. The baked atlas (DUNE camo, BLACK finish) maps to the
  existing GS182 Desert Tan Skin part. No GS181/GS183 bake.
- Budgets stay FP 20,000, TP 14,000, icon 3,000. TP stays decimated.
- Stat and price values of the V3 variants are copies of the part each maps to.

Run: python game/tools/m4a1_v3/m4v3_gunsmith.py
"""
import argparse
import copy
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

# Module -> Gunsmith part code. "GS174" is the new reticle_CROSS part added here.
CODE_MAP = {
    "base": "GS101",            # receiver (fixed body of the approved model)
    "muzzle_CAN": "AT204",      # Suppressor
    "muzzle_VENT": "AT201",     # Compensator
    "underbarrel_VERT": "AT301",
    "underbarrel_ANGLE": "AT302",
    "stock_FIELD": "GS141",
    "stock_LIGHT": "GS142",
    "magazine_LONG": "AT401",
    "magazine_SHORT": "AT404",
    "rear_grip_TAPE": "GS131",
    "optic_AT101": "AT101",
    "optic_AT102": "AT102",
    "optic_AT103": "AT103",
    "reticle_CIRCLE": "GS171",
    "reticle_CHEVRON": "GS172",
    "reticle_DOT": "GS173",
    "reticle_CROSS": "GS174",   # new part (was unmapped on main)
}
SKIN_PART = "GS182"             # baked DUNE camo + BLACK finish = Desert Tan Skin
SKIN_NOTE = ("One finish for now: the DUNE camo with BLACK finish is baked into the "
             "atlas and maps to GS182 Desert Tan Skin. A new skin needs a new bake: "
             "change finish/skin in fb4_preview on M4A1_ROOT in a copy of test1.blend, "
             "run m4v3_export.py again, add the new part entry here and map its slot "
             "to the new module.")
CROSS_NOTE = ("New part entry for reticle_CROSS. Cosmetic like the other reticles "
              "(no stat changes). id, price, unlock_level, colour, starter, zoom, "
              "reticle and sound are copied from GS173 Mil-Dot Reticle; only id, "
              "code, name and asset are its own.")
# Part fields copied from the mapped part (decision 4: copy values, change nothing else).
COPIED_FIELDS = ("price", "unlock_level", "colour", "starter", "zoom", "reticle", "sound", "changes")
EXTRA_NOTES = {
    "handguard": "Fixed to the base mesh; GS121 stays as the stat part, skin handled by the atlas.",
    "barrel": "No separate V3 geometry; part of the base mesh. GS111-GS113 stay as stat parts.",
    "ammo": "No V3 geometry. GS151-GS153 stay as stat parts.",
    "laser": "No V3 geometry in the reference (Socket_Laser exists).",
    "charm": "No V3 geometry in the reference.",
}


def dump_compact(obj):
    """Compact JSON with one top-level key per line and one module/part per line."""
    lines = ["{"]
    items = list(obj.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        if k in ("modules", "parts") and isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            lines.append("  %s: [" % json.dumps(k))
            for j, x in enumerate(v):
                lines.append("    %s%s" % (json.dumps(x, separators=(",", ":")), "," if j < len(v) - 1 else ""))
            lines.append("  ]" + comma)
        else:
            lines.append("  %s: %s%s" % (json.dumps(k), json.dumps(v, separators=(",", ":")), comma))
    lines.append("}")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(REPO / "game/assets/m4a1_v3/out/m4a1_v3_manifest.json"))
    ap.add_argument("--data", default=str(REPO / "game/data"))
    ap.add_argument("--out", default=str(REPO / "game/data/gunsmith_parts_v3.json"))
    args = ap.parse_args()
    manifest = json.loads(Path(args.manifest).read_text())
    data_dir = Path(args.data)
    parts = {}
    for name in ("gunsmith_parts_at_a.json", "gunsmith_parts_at_b.json", "gunsmith_parts_gs.json"):
        for p in json.loads((data_dir / name).read_text())["parts"]:
            parts[p["code"]] = p
    cfg = json.loads((data_dir / "gunsmith_parts.json").read_text())
    slot_ids = [s["id"] for s in cfg["slots"]]
    errors = []

    # New V3-only part entries, copied from the existing part of the same slot.
    new_parts = []
    base173 = parts.get("GS173")
    if base173 is None:
        errors.append("GS173 Mil-Dot Reticle not found; cannot build the CROSS part entry")
    else:
        for code, (pid, name, asset) in {"GS174": (7174, "Cross Reticle", "gs_reticle_m4_cross")}.items():
            for existing in parts.values():
                if existing["id"] == pid or existing["code"] == code:
                    errors.append(f"{code}: id/code collides with {existing['code']}")
            p = {"id": pid, "code": code, "name": name, "slot": "reticle",
                 "platforms": list(base173["platforms"])}
            for f in ("changes", "asset", "price", "colour", "starter", "unlock_level", "zoom", "reticle", "sound"):
                p[f] = copy.deepcopy(base173[f])
            p["asset"] = asset
            new_parts.append(p)
            parts[code] = p

    skin = parts.get(SKIN_PART)
    if skin is None or skin.get("slot") != "skin":
        errors.append(f"skin part {SKIN_PART} not found in the skin slot")

    modules = []
    for key in sorted(manifest["modules"]):
        if key in ("default", "fp", "tp", "icon"):
            continue  # assembled assets, not slot modules
        m = manifest["modules"][key]
        slot = m.get("slot") or "receiver"
        code = CODE_MAP.get(key, "??")
        part = parts.get(code) if code and code != "??" else None
        if code == "??":
            errors.append(f"{key}: no mapping entry")
        if code and code != "??" and part is None:
            errors.append(f"{key}: code {code} not found in Gunsmith data")
        if part is not None:
            if part["slot"] != slot:
                errors.append(f"{key}: slot mismatch {part['slot']} != {slot}")
            if "m4a1" not in part["platforms"]:
                errors.append(f"{key}: {code} is not available for m4a1")
        modules.append({
            "module": key, "slot": slot, "variant": m.get("variant"), "socket": m.get("socket"),
            "files": {"lma": m["lma"], "dds": m["dds"], "atlas_png": m["atlas_png"]},
            "texture_stem": m["texture_stem"], "tris": m["tris"], "submeshes": m["submeshes"],
            "atlas_size": m["atlas_size"], "dds_bytes": m["dds_bytes"], "lma_bytes": m["lma_bytes"],
            "bounds_file": m.get("bounds_file"), "validate_ok": m["validate_ok"],
            "gunsmith_part_id": part["id"] if part else None,
            "gunsmith_code": code, "gunsmith_asset": part["asset"] if part else None,
            "gunsmith_name": part["name"] if part else None,
            "mapped": part is not None,
            "uses_part_values_of": "GS173" if code == "GS174" else code,
            "part_values": {f: copy.deepcopy(part[f]) for f in COPIED_FIELDS} if part else None,
            "new_part": bool(part and part["code"] in [p["code"] for p in new_parts]),
        })

    # Every module that exists must be mapped now (reticle_CROSS has GS174).
    if [m["module"] for m in modules if not m["mapped"]]:
        errors.append("unmapped modules remain: " + ", ".join(m["module"] for m in modules if not m["mapped"]))

    budgets = {"fp": 20000, "tp": 14000, "icon": 3000}
    assets = {}
    for key in ("default", "fp", "tp", "icon"):
        if key in manifest["modules"]:
            m = manifest["modules"][key]
            assets[key] = {k: m[k] for k in ("lma", "dds", "texture_stem", "tris", "tris_before_budget",
                                             "submeshes", "atlas_size", "dds_bytes", "lma_bytes",
                                             "validate_ok", "bounds_file")}
    out = {
        "version": 2,
        "source": manifest["source"],
        "source_unchanged_after_export": manifest.get("source_unchanged"),
        "frame": manifest["frame"],
        "sockets": manifest["sockets"],
        "slots": slot_ids,
        "default_preview": manifest.get("preview"),
        "decisions": {
            "reticle_CROSS": "part GS174 added; cosmetic, values copied from GS173",
            "skins": "one finish: baked DUNE camo + BLACK finish -> GS182; no GS181/GS183 bake",
            "budgets": budgets,
            "tp": "decimated 14,000 triangles; no second TP mesh",
            "stats_and_price": "copied from the mapped part; nothing else changed",
        },
        "budgets": budgets,
        "assets": assets,
        # Extra parts for tools/gunsmith/gen_gunsmith.py and the service (glob gunsmith_parts_*.json -> "parts").
        "parts": new_parts,
        "skin": {"part_code": SKIN_PART, "part_id": skin["id"] if skin else None,
                 "asset": skin["asset"] if skin else None, "name": skin["name"] if skin else None,
                 "baked_preview": {k: manifest.get("preview", {}).get(k) for k in ("finish", "skin", "wear")},
                 "note": SKIN_NOTE},
        "covers_weapon": "A006",
        "modules": modules,
        "unmapped_modules": [m["module"] for m in modules if not m["mapped"]],
        "new_parts": [p["code"] for p in new_parts],
        "new_part_notes": {"GS174": CROSS_NOTE},
        "slots_without_v3_geometry": EXTRA_NOTES,
        "errors": errors,
    }
    Path(args.out).write_text(dump_compact(out))
    print(f"wrote {args.out}: {len(modules)} modules, mapped {sum(1 for m in modules if m['mapped'])}, "
          f"new parts {len(new_parts)}, errors {len(errors)}")
    for e in errors:
        print("ERROR", e)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
