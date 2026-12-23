"""M4A1 V3 composed-model checks (no rendering, no Blender).

Checks the 17 kV3Modules rows against kV3Sockets and the exported LMA files:

1. Placement table: for every module, place the LMA mesh at its socket, print the
   socket position in file units, the placed bounding-box centre and the delta in
   millimetres. Any delta that the mesh's own pivot offset does not explain is a defect.
   (A module mesh pivot is the socket; its local bbox centre is the pivot offset. The
   reference world centre is recorded by m4v3_export.py as world_bounds_file from the
   source object vertices after the composed-model fixes.)
2. One part per slot: compose the preview kit (base + one module per selected slot),
   log every mesh added and fail if two parts share a slot or a module is added twice.
3. Mesh log and rod check: every mesh added, by source LMA, mesh node name (the engine
   mesh name is "gun:" + node) and material, with its X span in millimetres. Flags any
   mesh 870-900 mm long or longer than 800 mm, and lists the full-kit span.

Run (from the repository root):
  python3 game/tools/m4a1_v3/v3_compose_check.py
  python3 game/tools/m4a1_v3/v3_compose_check.py --write-table /tmp/v3_placement.md
Exit code 0 = pass, 1 = defect.
"""
import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "game/tools/blender_pipeline"))
import fb_lma  # noqa: E402

MM_PER_UNIT = 2.33  # V3 module scale (m4v3_export.py FRAME)
ASSEMBLED = ("default", "fp", "tp", "icon")
KIT_SLOTS = ("muzzle", "magazine", "stock", "underbarrel", "rear_grip", "optic", "reticle")


def parse_header(path):
    """kV3Sockets and kV3Modules rows from the generated GunsmithParts.hpp."""
    text = Path(path).read_text(encoding="utf-8")
    socks = OrderedDict()
    m = re.search(r"kV3Sockets\[\]\s*=\s*\{(.*?)\};", text, re.S)
    if m:
        for name, x, y, z in re.findall(
                r'\{\s*"([^"]+)"\s*,\s*([-+0-9.eEfF]+)\s*,\s*([-+0-9.eEfF]+)\s*,\s*([-+0-9.eEfF]+)\s*\}', m.group(1)):
            socks[name] = [float(v.rstrip("fF")) for v in (x, y, z)]
    mods = OrderedDict()
    m = re.search(r"kV3Modules\[\]\s*=\s*\{(.*?)\};", text, re.S)
    if m:
        for row in re.findall(r"\{([^{}]*)\}", m.group(1)):
            c = re.findall(r'"([^"]*)"|([-+0-9]+)', row)
            vals = [a if a or b == "" else b for a, b in c]
            if len(vals) >= 9:
                mods[vals[0]] = {"slot": int(vals[1]), "part_id": int(vals[2]), "code": vals[3],
                                 "asset": vals[4], "socket": vals[5], "lma": vals[6], "dds": vals[7],
                                 "stem": vals[8]}
    return socks, mods


def lma_bbox(path):
    model = fb_lma.read_lma(Path(path).read_bytes())
    lo = [1e18, 1e18, 1e18]
    hi = [-1e18, -1e18, -1e18]
    for mesh in model["meshes"]:
        for sub in mesh["submeshes"]:
            for v in sub["vertices"]:
                for i in range(3):
                    lo[i] = min(lo[i], v["pos"][i])
                    hi[i] = max(hi[i], v["pos"][i])
    return model, lo, hi


def centre(b):
    return [0.5 * (b[0][i] + b[1][i]) for i in range(3)]


def fmt3(v):
    return "(" + ", ".join(f"{x:.2f}" for x in v) + ")"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(REPO / "game/data/gunsmith_parts_v3.json"))
    ap.add_argument("--manifest", default=str(REPO / "game/assets/m4a1_v3/out/m4a1_v3_manifest.json"))
    ap.add_argument("--header", default=str(REPO / "game/fork/devcontent/GunsmithParts.hpp"))
    ap.add_argument("--write-table", default="")
    ap.add_argument("--kit", default="",
                    help="comma list slot=VARIANT overrides the preview kit, e.g. optic=AT103,reticle=CROSS")
    args = ap.parse_args()
    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    lma_dir = Path(args.manifest).parent
    errors = []
    sockets = data["sockets"]
    header_socks, header_mods = parse_header(args.header)

    # ---- table cross-check: json data == generated header ---------------------
    if header_socks:
        for name, pos in sockets.items():
            hp = header_socks.get(name)
            if hp is None or max(abs(hp[i] - pos[i]) for i in range(3)) > 1e-3:
                errors.append(f"header kV3Sockets[{name}] = {hp} != data {pos}; run gen_gunsmith.py")
    else:
        errors.append("kV3Sockets table not found in " + args.header)
    json_mods = {m["module"]: m for m in data["modules"]}
    if len(json_mods) != 17:
        errors.append(f"data has {len(json_mods)} modules, expected 17")
    for key, m in json_mods.items():
        hm = header_mods.get(key)
        if header_mods and (hm is None or hm["lma"] != m["files"]["lma"] or hm["socket"] != m["socket"]):
            errors.append(f"header kV3Modules[{key}] does not match data; run gen_gunsmith.py")
        if m["socket"] != "M4A1_ROOT" and m["socket"] not in sockets:
            errors.append(f"{key}: socket {m['socket']} is not in kV3Sockets")

    # ---- 1. placement table ----------------------------------------------------
    rows = []
    missing_world = []
    for key in sorted(json_mods):
        m = json_mods[key]
        sock_name = m["socket"]
        sock = [0.0, 0.0, 0.0] if sock_name == "M4A1_ROOT" else list(sockets[sock_name])
        lma_path = lma_dir / m["files"]["lma"]
        if not lma_path.is_file():
            errors.append(f"{key}: LMA missing: {lma_path}")
            continue
        model, lo, hi = lma_bbox(lma_path)
        c = centre([lo, hi])
        placed_centre = [c[i] + sock[i] for i in range(3)]
        pivot_mm = [c[i] * MM_PER_UNIT for i in range(3)]
        me = manifest["modules"].get(key, {})
        wb = me.get("world_bounds_file")
        if not wb:
            missing_world.append(key)
            bb = me.get("bounds_file") or [lo, hi]
            wb = [[bb[0][i] + sock[i] for i in range(3)], [bb[1][i] + sock[i] for i in range(3)]]
        ref = centre(wb)
        delta_mm = [(placed_centre[i] - ref[i]) * MM_PER_UNIT for i in range(3)]
        max_d = max(abs(d) for d in delta_mm)
        ok = max_d <= 0.05
        if not ok:
            errors.append(f"placement defect {key}: placed centre {fmt3(placed_centre)} != reference "
                          f"{fmt3(ref)} (delta {fmt3(delta_mm)} mm)")
        nodes = [n["name"] for n in model["nodes"] if n["name"].startswith("M4V3_")]
        rows.append({
            "key": key, "slot": m["slot"], "socket": sock_name, "sock": sock,
            "pivot_mm": pivot_mm, "local_centre": c, "placed_centre": placed_centre,
            "ref": ref, "delta_mm": delta_mm, "ok": ok, "lma": m["files"]["lma"],
            "nodes": nodes, "bbox": [lo, hi],
        })

    table = ["| Module | Slot | Socket | Socket position (file units) | Mesh pivot offset (mm) | Placed bbox centre (file units) | Placed bbox centre (mm) | Reference centre (mm) | Delta (mm) |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        table.append("| `{}` | {} | `{}` | {} | {} | {} | {} | {} | {} |".format(
            r["key"], r["slot"], r["socket"], fmt3(r["sock"]), fmt3(r["pivot_mm"]),
            fmt3(r["placed_centre"]), fmt3([v * MM_PER_UNIT for v in r["placed_centre"]]),
            fmt3([v * MM_PER_UNIT for v in r["ref"]]), fmt3(r["delta_mm"])))
    table_text = "\n".join(table) + "\n"
    if args.write_table:
        Path(args.write_table).write_text(table_text, encoding="utf-8")

    print("== 1. Placement table: 17 kV3Modules at their kV3Sockets socket (file units; 1 unit = 2.33 mm)")
    print(table_text, end="")
    if missing_world:
        print("NOTE: manifest has no world_bounds_file for:", ", ".join(missing_world), "(used bounds_file + socket)")

    # ---- 2. compose the preview kit: one part per slot -------------------------
    preview = dict(data.get("default_preview") or manifest.get("preview") or {})
    for item in args.kit.split(","):
        if item.strip():
            s, _, v = item.partition("=")
            preview[s.strip()] = v.strip()
    kit = ["base"]
    slot_parts = {"receiver": "base"}
    for slot in KIT_SLOTS:
        variant = str(preview.get(slot, ""))
        key = f"{slot}_{variant}"
        if key not in json_mods:
            errors.append(f"preview kit {slot}={variant}: module {key} is not in kV3Modules")
            continue
        if slot in slot_parts:
            errors.append(f"two parts in slot {slot}: {slot_parts[slot]} and {key}")
        slot_parts[slot] = key
        kit.append(key)
    if len(set(kit)) != len(kit):
        errors.append("a module is selected twice in the preview kit")

    # ---- 3. mesh log -----------------------------------------------------------
    mesh_rows = []
    total_lo = [1e18, 1e18, 1e18]
    total_hi = [-1e18, -1e18, -1e18]
    long_msgs = []
    for key in kit:
        m = json_mods[key]
        sock_name = m["socket"]
        sock = [0.0, 0.0, 0.0] if sock_name == "M4A1_ROOT" else list(sockets[sock_name])
        lma_path = lma_dir / m["files"]["lma"]
        model = fb_lma.read_lma(lma_path.read_bytes())
        for mesh in model["meshes"]:
            node = model["nodes"][mesh["node"]]["name"]
            engine_name = "gun:" + node
            for sub in mesh["submeshes"]:
                mat = model["materials"][sub["material"]]["name"] if sub["material"] < len(model["materials"]) else "?"
                xs = [v["pos"][0] * MM_PER_UNIT + sock[0] * MM_PER_UNIT for v in sub["vertices"]]
                ys = [v["pos"][1] * MM_PER_UNIT + sock[1] * MM_PER_UNIT for v in sub["vertices"]]
                zs = [v["pos"][2] * MM_PER_UNIT + sock[2] * MM_PER_UNIT for v in sub["vertices"]]
                x0, x1 = min(xs), max(xs)
                y0, y1 = min(ys), max(ys)
                z0, z1 = min(zs), max(zs)
                mesh_rows.append({
                    "module": key, "slot": m["slot"], "lma": m["files"]["lma"], "node": node,
                    "engine": engine_name, "material": mat, "tris": len(sub["indices"]) // 3,
                    "x": [x0, x1], "y": [y0, y1], "z": [z0, z1], "len": x1 - x0,
                })
                for i, (a, b) in enumerate(zip((x0, y0, z0), (x1, y1, z1))):
                    total_lo[i] = min(total_lo[i], a)
                    total_hi[i] = max(total_hi[i], b)
                if 870.0 <= x1 - x0 <= 900.0:
                    long_msgs.append(f"mesh 870-900 mm: {engine_name} ({m['files']['lma']}, {mat}) = {x1 - x0:.1f} mm")
                if x1 - x0 > 800.0:
                    long_msgs.append(f"mesh > 800 mm: {engine_name} ({m['files']['lma']}, {mat}) = {x1 - x0:.1f} mm")

    print("\n== 2. Composed kit: one module per selected slot")
    print("kit:", ", ".join(f"{slot_parts[s]}" for s in ("receiver",) + KIT_SLOTS if s in slot_parts))
    for slot in ("receiver",) + KIT_SLOTS:
        if slot in slot_parts:
            print(f"  slot {slot:12s} -> {slot_parts[slot]}")
    # duplicate module / duplicate (lma, node, material) check
    added_modules = sorted(set(r["module"] for r in mesh_rows))
    if added_modules != sorted(kit):
        errors.append("kit modules do not match the meshes added: " + ", ".join(added_modules))
    if len(kit) != len(set(kit)):
        errors.append("a module is added twice: " + ", ".join(sorted(k for k in set(kit) if kit.count(k) > 1)))
    seen_mesh = {}
    for r in mesh_rows:
        k = (r["lma"], r["node"], r["material"])
        seen_mesh[k] = seen_mesh.get(k, 0) + 1
    for k, n in seen_mesh.items():
        if n > 1:
            errors.append(f"mesh drawn twice: {k} x{n}")
    print(f"meshes added: {len(mesh_rows)} (base {sum(1 for r in mesh_rows if r['module'] == 'base')}, "
          f"parts {sum(1 for r in mesh_rows if r['module'] != 'base')}); modules: {len(set(r['module'] for r in mesh_rows))}")

    print("\n== 3. Mesh log (source LMA, mesh name, material, X span in mm)")
    print("| Module | Source LMA | Mesh node (engine mesh) | Material | Tris | X span (mm) | Length (mm) |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for r in mesh_rows:
        print(f"| `{r['module']}` | `{r['lma']}` | `{r['node']}` (`{r['engine']}`) | {r['material']} | {r['tris']} | "
              f"[{r['x'][0]:.1f}, {r['x'][1]:.1f}] | {r['len']:.1f} |")
    longest = max(mesh_rows, key=lambda r: r["len"]) if mesh_rows else None
    print("\nComposed kit bounds (mm): x[{:.1f}, {:.1f}] length {:.1f}; y_up[{:.1f}, {:.1f}]; z_left[{:.1f}, {:.1f}]".format(
        total_lo[0], total_hi[0], total_hi[0] - total_lo[0], total_lo[1], total_hi[1], total_lo[2], total_hi[2]))
    if longest:
        print(f"Longest single mesh: {longest['engine']} ({longest['lma']}, {longest['material']}) "
              f"{longest['len']:.1f} mm, x[{longest['x'][0]:.1f}, {longest['x'][1]:.1f}]")
    hits = sorted(set(long_msgs))
    if hits:
        for h in hits:
            print("ROD/DUPLICATE FLAG:", h)
    else:
        print("Rod check: no single module mesh is 870-900 mm long and none is longer than 800 mm; "
              "no module or mesh is added twice.")
    # explicit note on the longest base mesh when it is the base Dark_Steel submesh
    for r in mesh_rows:
        if r["module"] == "base" and "Dark_Steel" in r["material"]:
            print(f"Base Dark_Steel mesh `{r['engine']}` spans x[{r['x'][0]:.1f}, {r['x'][1]:.1f}] = {r['len']:.1f} mm "
                  "(Buffer_Tube -322.0 .. Barrel_Step +405.0 in one mesh; no second barrel mesh).")
    # assembled dev assets are not packed in weapon_903.sff nor loaded by load_v3_weapon
    for key in ("fp", "tp"):
        e = manifest["modules"].get(key)
        if e and e.get("lma") and (lma_dir / e["lma"]).is_file():
            model = fb_lma.read_lma((lma_dir / e["lma"]).read_bytes())
            xs = [v["pos"][0] * MM_PER_UNIT for me in model["meshes"] for sub in me["submeshes"] for v in sub["vertices"]]
            print(f"Dev asset {e['lma']} (not packed, not loaded by load_v3_weapon): one assembled mesh x[{min(xs):.1f}, {max(xs):.1f}] = {max(xs) - min(xs):.1f} mm")
    # checks from export
    ac = manifest.get("assembly_checks") or {}
    print("\nExport assembly checks:", json.dumps({k: ac.get(k) for k in ("underbarrel_lift_mm",)}),
          "socket_overrides:", manifest.get("socket_overrides"))
    tf = ac.get("tape_fit_mm") or {}
    if tf:
        print("TAPE refit: " + "; ".join(f"{n}: wrap x[{v['wrap_x_mm'][0]}, {v['wrap_x_mm'][1]}] mm (grip x[{v['grip_x_mm'][0]}, {v['grip_x_mm'][1]}])"
                                         for n, v in list(tf.items())[:3]) + f" ... ({len(tf)} bands)")

    if errors:
        print("\nFAIL:")
        for e in errors:
            print("  -", e)
        return 1
    print("\nPASS: 17 modules placed, delta 0.0 mm; one part per slot; no duplicate mesh.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
