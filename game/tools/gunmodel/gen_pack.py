#!/usr/bin/env python3
"""Builds the Frontborne starter gun pack: six original modern guns (one per class) on top of
gunlib.py and render.py, plus the ZENITH AR-9 contact sheet.

  py -3 game/tools/gunmodel/gen_pack.py                    # all 6 guns + previews + sheet
  py -3 game/tools/gunmodel/gen_pack.py --no-images       # model files only (fast, for packing)
  py -3 game/tools/gunmodel/gen_pack.py --only viper      # one gun (comma separated ok)
  py -3 game/tools/gunmodel/gen_pack.py --sheet-only      # only gun_pack_sheet.png

Outputs per gun in game/devconsole/samples/guns_<id>/:
  sf_a_g_<id>.lma   game model (LMA): gun mesh only, nodes SF_B_root / flame / cartridge
  sf_a_g_<id>.png   512x512 generated class atlas (opaque)
  sf_a_g_<id>.obj/.mtl/.gltf/.glb   open exports (metres)
  preview_side.png, preview_firstperson.png   1320-wide RGBA previews, 2x supersampled
  manifest.json     counts, bounds, atlas style, template pairing, file sizes
And one sheet: game/devconsole/samples/gun_pack_sheet.png (all 7 guns with names and tri counts).

The six gun builders are pack_viper.py, pack_breacher.py, pack_longshot.py, pack_bulwark.py,
pack_pocket.py and pack_kestrel.py; pack_markings.py holds the shared marking-plate helper.  All guns are original designs (made-up names, proportions and
markings), not copies of any real firearm.  Sample only: no default weapon is replaced;
nothing loads without --dev.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gunlib as gl  # noqa: E402
from gunlib import (ATLAS, TEX, to_lma, write_lma_file, write_obj_glb, save_texture_png)  # noqa: E402
import gunpack_lib as gp  # noqa: E402
import gen_zenith  # noqa: E402
import sfcore as sfc  # noqa: E402
from pack_viper import build_viper  # noqa: E402
from pack_breacher import build_breacher  # noqa: E402
from pack_longshot import build_longshot  # noqa: E402
from pack_bulwark import build_bulwark  # noqa: E402
from pack_pocket import build_pocket  # noqa: E402
from pack_kestrel import build_kestrel  # noqa: E402

SAMPLES = HERE.parents[1] / "devconsole" / "samples"
SIDE_W, SIDE_H = 1320, 380
FP_W, FP_H = 1320, 360
SHEET_CELL_W, SHEET_CELL_H = 657, 252
PREVIEW_BUDGET = 88000


# ════════════════════════════════════════════════════════════════════════════════
# pack metadata
# ════════════════════════════════════════════════════════════════════════════════
PACK = [
    dict(id="viper", name="VIPER V9", klass="SMG", folder="guns_viper", builder=build_viper,
         role="Compact suppressed SMG, side-folding stock", blurb="SMG - SUPPRESSOR - FOLDING STOCK",
         template="mp5", replace="A004", slot="Primary", klass_key="Smg",
         accent=(52, 168, 178),
         atlas=dict(style="polymer", poly=(46, 52, 66), steel=(88, 94, 102), dark=(20, 23, 28),
                    rubber=(27, 29, 33), accent=(46, 166, 178), wear=0.40,
                    title="VIPER V9", maker="FRONTBORNE ARMS  9X19", calibre="9X19",
                    serial="SER VP-0917")),
    dict(id="breacher", name="BREACHER 12", klass="Shotgun", folder="guns_breacher", builder=build_breacher,
         role="Pump shotgun, wood furniture, 12-gauge", blurb="PUMP SHOTGUN - WOOD - TUBE MAG",
         template="m870", replace="A022", slot="Secondary", klass_key="Shotgun",
         accent=(198, 148, 72),
         atlas=dict(style="wood", poly=(150, 96, 52), poly_dark=(86, 50, 26), steel=(98, 102, 108),
                    dark=(22, 24, 27), rubber=(32, 29, 26), accent=(200, 152, 76), wear=0.50,
                    title="BREACHER 12", maker="FRONTBORNE ARMS  12GA", calibre="12GA 2.75",
                    serial="SER BR-1204")),
    dict(id="longshot", name="LONGSHOT X7", klass="Sniper", folder="guns_longshot", builder=build_longshot,
         role="Bolt-action sniper rifle, scope, muzzle brake", blurb="BOLT-ACTION SNIPER - SCOPE - BRAKE",
         template="awp", replace="B301", slot="Primary", klass_key="Sniper",
         accent=(188, 72, 56),
         atlas=dict(style="polymer", poly=(78, 90, 62), steel=(94, 98, 104), dark=(22, 25, 28),
                    rubber=(31, 33, 31), accent=(190, 74, 58), wear=0.45,
                    title="LONGSHOT X7", maker="FRONTBORNE ARMS  .338 LM", calibre=".338 LM",
                    serial="SER LS-7731")),
    dict(id="bulwark", name="BULWARK MG", klass="LMG", folder="guns_bulwark", builder=build_bulwark,
         role="Light machine gun, box magazine, belt, bipod", blurb="LMG - BOX MAG - BELT - BIPOD",
         template="m249", replace="A031", slot="Primary", klass_key="MachineGun",
         accent=(204, 158, 84),
         atlas=dict(style="polymer", poly=(152, 130, 94), steel=(88, 92, 98), dark=(25, 27, 30),
                    rubber=(33, 32, 30), accent=(206, 160, 86), wear=0.55,
                    title="BULWARK MG", maker="FRONTBORNE ARMS  7.62 NATO", calibre="7.62",
                    serial="SER BW-2231")),
    dict(id="pocket", name="POCKET-9", klass="Pistol", folder="guns_pocket", builder=build_pocket,
         role="Compact semi-auto pistol, slide, 3-dot sights", blurb="SEMI-AUTO PISTOL - 3-DOT SIGHTS",
         template="glock23", replace="A002", slot="Secondary", klass_key="Pistol",
         accent=(214, 76, 56),
         atlas=dict(style="polymer", poly=(46, 48, 54), steel=(122, 126, 132), dark=(22, 24, 28),
                    rubber=(30, 31, 33), accent=(214, 78, 58), wear=0.35,
                    title="POCKET-9", maker="FRONTBORNE ARMS  9X19", calibre="9X19",
                    serial="SER PK-0944")),
    dict(id="kestrel", name="KESTREL BP-5", klass="Bullpup rifle", folder="guns_kestrel", builder=build_kestrel,
         role="Bullpup assault rifle, camo, reflex sight", blurb="BULLPUP RIFLE - CAMO - REFLEX SIGHT",
         template="aug", replace="A008", slot="Primary", klass_key="Rifle",
         accent=(222, 126, 48),
         atlas=dict(style="camo", poly=(88, 102, 68), camo_dark=(46, 54, 42), camo_tan=(152, 134, 98),
                    steel=(88, 92, 98), dark=(22, 25, 28), rubber=(30, 32, 30), accent=(224, 128, 50),
                    wear=0.40, title="KESTREL BP-5", maker="FRONTBORNE ARMS  5.56X45",
                    calibre="5.56", serial="SER KB-0528")),
]
PACK_BY_ID = {m["id"]: m for m in PACK}
ACCENT = (214, 132, 48)


def build(meta):
    mb, muzzle, eject = meta["builder"]()
    lo, hi = mb.bounds()
    # the muzzle node must sit on the real muzzle: at the front-most point, on the bore axis
    assert abs(muzzle[0] - hi[0]) < 1.0, f"{meta['id']}: muzzle node x {muzzle[0]} != front {hi[0]}"
    tris = mb.tri_count()
    assert 2500 <= tris <= 7000, f"{meta['id']}: {tris} tris outside 2500-7000"
    return mb, muzzle, eject


def write_gun(meta, samples=SAMPLES, make_images=True):
    out = Path(samples) / meta["folder"]
    out.mkdir(parents=True, exist_ok=True)
    mb, muzzle, eject = build(meta)
    tris, verts = mb.tri_count(), len(mb.verts)
    atlas = gp.make_atlas(meta["atlas"])
    model = to_lma(mb, meta["id"], muzzle, eject)
    tex_name = f"sf_a_g_{meta['id']}"
    lma_path = out / f"{tex_name}.lma"
    blob = write_lma_file(model, lma_path)
    back = sfc.read_model_bytes(blob)
    stats = sfc.model_stats(back)
    assert stats["triangles"] == tris, "written LMA changed the triangle count"
    save_texture_png(out / f"{tex_name}.png", atlas, TEX, TEX)
    obj, glb = write_obj_glb(model, out, tex_name, f"{tex_name}.png")
    lo, hi = mb.bounds()
    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "gun": meta["name"], "id": meta["id"], "klass": meta["klass"], "role": meta["role"],
        "original": True,
        "format": "LMA (Shared/SF/Lma.cpp), gun mesh only, template rig/hands/clips borrowed on import",
        "generator": "game/tools/gunmodel/gen_pack.py",
        "template": {"id": meta["template"], "replace_code": meta["replace"], "slot": meta["slot"],
                     "klass": meta["klass_key"]},
        "nodes": [n["name"] for n in model["nodes"]],
        "muzzle_node_mm": [round(c, 1) for c in muzzle], "eject_node_mm": [round(c, 1) for c in eject],
        "native_units_per_mm": round(1.0 / gl.MM_PER_UNIT, 6),
        "triangles": tris, "vertices": verts, "lma": stats,
        "size_mm": [round(hi[0] - lo[0], 1), round(hi[1] - lo[1], 1), round(hi[2] - lo[2], 1)],
        "size_cm_in_game": [round((hi[i] - lo[i]) * gl.GUN_CM_PER_UNIT / gl.MM_PER_UNIT, 1) for i in range(3)],
        "bounds_mm": {"min": [round(x, 1) for x in lo], "max": [round(x, 1) for x in hi]},
        "texture": {"atlas_px": TEX, "style": meta["atlas"]["style"],
                    "bands": {k: list(v[:4]) for k, v in ATLAS.items()}},
        "files": {},
    }
    for p in [lma_path, out / f"{tex_name}.png", obj, out / f"{tex_name}.mtl", glb]:
        manifest["files"][p.name] = p.stat().st_size
    if make_images:
        cam = gp.fit_side_cam(lo, hi, SIDE_W, SIDE_H)
        img = gp.render_panel(mb, atlas, cam, SIDE_W, SIDE_H,
                              f"{meta['name']} - {tris} TRIS",
                              f"{meta['blurb']} - {verts} VERTS - 2X SUPERSAMPLED", meta["accent"])
        sz, mode = gp.save_preview(out / "preview_side.png", img, SIDE_W, SIDE_H, PREVIEW_BUDGET)
        manifest["files"]["preview_side.png"] = sz
        manifest["preview_side"] = f"{SIDE_W}x{SIDE_H} {mode}" + ("" if mode == "rgba8" else " (reduced to stay small)")
        cam = gp.fit_fp_cam(lo, hi, FP_W, FP_H)
        img = gp.render_panel(mb, atlas, cam, FP_W, FP_H,
                              f"{meta['name']} - FIRST-PERSON VIEW",
                              f"{tris} TRIS - {verts} VERTS - 2X SUPERSAMPLED", meta["accent"])
        sz, mode = gp.save_preview(out / "preview_firstperson.png", img, FP_W, FP_H, PREVIEW_BUDGET)
        manifest["files"]["preview_firstperson.png"] = sz
        manifest["preview_firstperson"] = f"{FP_W}x{FP_H} {mode}" + ("" if mode == "rgba8" else " (reduced to stay small)")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"{meta['name']}: {tris} tris, {verts} verts, {manifest['size_mm'][0]} mm long "
          f"({manifest['size_cm_in_game'][0]} cm in game), LMA {len(blob)} B, nodes {[n['name'] for n in back['nodes']]}")
    for k in ("preview_side.png", "preview_firstperson.png"):
        if k in manifest["files"]:
            print(f"   {k}: {manifest['files'][k]} B  ({manifest.get(k[:-4], '')})")
    return manifest


def write_sheet(samples=SAMPLES):
    """Contact sheet: all 7 guns (ZENITH + the six pack guns), names and tri counts."""
    rows = [("ZENITH AR-9", "CARBINE - 5.56 - SAMPLE", gen_zenith.build_zenith(), gen_zenith.make_atlas(), (214, 132, 48))]
    for meta in PACK:
        mb, _m, _e = build(meta)
        rows.append((meta["name"], f"{meta['blurb']}", mb, gp.make_atlas(meta["atlas"]), meta["accent"]))
    cells = []
    for name, sub, mb, atlas, accent in rows:
        lo, hi = mb.bounds()
        cam = gp.fit_side_cam(lo, hi, SHEET_CELL_W, SHEET_CELL_H, pad_top=48)
        # flat backdrop on the sheet: no gradient, so the PNG stays smooth at a small size
        cells.append(gp.render_panel(mb, atlas, cam, SHEET_CELL_W, SHEET_CELL_H,
                                     f"{name} - {mb.tri_count()} TRIS", sub, accent, bg="flat"))
    # last cell is a legend plate
    cw, ch = SHEET_CELL_W, SHEET_CELL_H
    leg = bytearray(bytes((23, 27, 33, 255)) * (cw * ch))
    gp.caption(leg, cw, ch, "STARTER GUN PACK", "6 NEW GUNS AND THE ZENITH SAMPLE", ACCENT)
    for i, line in enumerate(["ONE GUN PER CLASS - ALL ORIGINAL DESIGNS",
                              "BUILT BY SCRIPT - SAME LMA FORMAT AS THE GAME",
                              "GAME/TOOLS/GUNMODEL/GEN_PACK.PY",
                              "2X SUPERSAMPLED - FULL COLOUR ATLAS",
                              "SAMPLES ONLY - NO DEFAULT WEAPON IS REPLACED",
                              "SEE EACH SAMPLE FOLDER README AND MANIFEST"]):
        gp.rr._text(leg, cw, ch, 18, 76 + i * 26, line, 2, (196, 204, 212) if i else (232, 235, 238))
    cells.append(leg)
    rgba, W, H = gp.contact_sheet(cells, 2, cw, ch, gap=6)
    path = Path(samples) / "gun_pack_sheet.png"
    budget = 69000
    sz, mode = gp.save_preview(path, rgba, W, H, budget)
    print(f"contact sheet: {W}x{H} {mode}, {sz} B -> {path}")
    return sz, mode


def main(argv):
    only = ""
    if "--only" in argv:
        only = argv[argv.index("--only") + 1]
    no_images = "--no-images" in argv
    sheet_only = "--sheet-only" in argv
    samples = Path(argv[argv.index("--out") + 1]) if "--out" in argv else SAMPLES
    if not sheet_only:
        ids = [s for s in only.split(",") if s] if only else [m["id"] for m in PACK]
        for gid in ids:
            if gid not in PACK_BY_ID:
                raise SystemExit(f"unknown gun {gid!r}; choose from {', '.join(PACK_BY_ID)}")
            write_gun(PACK_BY_ID[gid], samples, make_images=not no_images)
    if sheet_only or not only:
        write_sheet(samples)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
