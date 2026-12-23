"""Map exported M4A1 V3 modules to the 14 Gunsmith slots and to real part ids on main.

Reads the export manifest (game/assets/m4a1_v3/out/m4a1_v3_manifest.json) and the
Gunsmith data files, verifies that every mapped part code exists for the m4a1
platform, and writes game/data/gunsmith_parts_v3.json.

Run: python game/tools/m4a1_v3/m4v3_gunsmith.py
"""
import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

# Module -> Gunsmith part code on main. None = no matching part exists yet.
# Barrel, ammo, laser, charm have no V3 geometry and are not listed.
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
    "reticle_CROSS": None,      # shape has no part entry on main
}
EXTRA_SLOTS = {
    "handguard": "Fixed to the base mesh; GS121 stays as the stat part, skin handled by the atlas.",
    "barrel": "No separate V3 geometry; part of the base mesh. GS111-GS113 stay as stat parts.",
    "ammo": "No V3 geometry. GS151-GS153 stay as stat parts.",
    "laser": "No V3 geometry in the reference (Socket_Laser exists).",
    "charm": "No V3 geometry in the reference.",
    "skin": "Colour is baked into the atlas (DUNE camo, BLACK finish = GS182 look). "
            "A skin change needs a new bake; skins are not swapped at runtime yet.",
}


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
    modules = []
    errors = []
    for key in sorted(manifest["modules"]):
        if key in ("default", "fp", "tp", "icon"):
            continue  # assembled assets, not slot modules
        m = manifest["modules"][key]
        slot = m.get("slot") or "receiver"
        code = CODE_MAP.get(key, "??")
        part = parts.get(code) if code else None
        if code == "??":
            errors.append(f"{key}: no mapping entry")
        if code and part is None:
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
        })
    budgets = {"fp": 20000, "tp": 14000, "icon": 3000}
    assets = {}
    for key in ("default", "fp", "tp", "icon"):
        if key in manifest["modules"]:
            m = manifest["modules"][key]
            assets[key] = {k: m[k] for k in ("lma", "dds", "texture_stem", "tris", "tris_before_budget",
                                             "submeshes", "atlas_size", "dds_bytes", "lma_bytes",
                                             "validate_ok", "bounds_file")}
    out = {
        "version": 1,
        "source": manifest["source"],
        "source_unchanged_after_export": manifest.get("source_unchanged"),
        "frame": manifest["frame"],
        "sockets": manifest["sockets"],
        "slots": slot_ids,
        "default_preview": manifest.get("preview"),
        "budgets": budgets,
        "assets": assets,
        "modules": modules,
        "unmapped_modules": [m["module"] for m in modules if not m["mapped"]],
        "slots_without_v3_geometry": EXTRA_SLOTS,
        "errors": errors,
    }
    Path(args.out).write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"wrote {args.out}: {len(modules)} modules, mapped {sum(1 for m in modules if m['mapped'])}, errors {len(errors)}")
    for e in errors:
        print("ERROR", e)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
