#!/usr/bin/env python3
"""Previews for the Frontborne sample soldier v2 (pure-Python software renderer).

  python3 render_previews.py                      new soldier: front / 3-4 / side / back
  python3 render_previews.py --real-data <data>   also: posed in a real clip, and the old
                                                  Delta Force soldier beside the new one

The old soldier is assembled from the owner's own play-soldier-front data folder exactly
as Shared/SF/Model.cpp's load_force does (default outfit = the pieces whose outfit is
empty).  Those renders are for your eyes only: they are written to --out and are not
meant to be committed.

Options:
  --new PATH        the v2 model (default frontborne_soldier_v2.lma beside this script)
  --out DIR         where the PNGs go (default: preview beside this script)
  --real-data DIR   a Soldier Front data folder (has force/ and area/) or play-soldier-front
  --clip NAME       clip for the posed preview (default u_04_wait)
  --skip-new        do not render the new model alone (compare-only run)
  --size WxH        per-view size (default 420x620)
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
if str(DEV) not in sys.path:
    sys.path.insert(0, str(DEV))

import sfcore as core  # noqa: E402
import sfmodel as sm  # noqa: E402
import sfrender as rd  # noqa: E402

VIEWS = {
    "front": ((-16.0, 186.0, -600.0), (-6.0, 180.0, -20.0)),
    "three_quarter": ((330.0, 214.0, -520.0), (-6.0, 180.0, -20.0)),
    "side": ((610.0, 190.0, -20.0), (-6.0, 178.0, -30.0)),
    "back": ((60.0, 196.0, 560.0), (-6.0, 180.0, -20.0)),
}


def sfcore_leaf(key: str) -> str:
    return key.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].rsplit(".", 1)[0]


def assemble_old_soldier(index, force_id: str = "delta"):
    """Default pieces of a real force, as models to draw together (mirrors load_force)."""
    import sfexport as sx
    force = next((f for f in sx.force_sets(index) if f["id"] == force_id), None)
    if force is None:
        raise SystemExit(f"force {force_id!r} not found in {index.root}")
    items = []
    for piece in force["pieces"]:
        key = piece["key"]
        if core.ext_of(key) != ".lma":
            continue
        blob = index.read_key(key)
        if blob is None:
            continue
        m = core.read_model_bytes(blob)
        if not m["meshes"] or m["meshes"][0].get("node", 0) >= len(m["nodes"]):
            continue
        node_name = m["nodes"][m["meshes"][0]["node"]]["name"]
        slot = node_name[len(force["prefix"]):] if node_name.startswith(force["prefix"]) else node_name
        outfit = "" if piece["name"] == slot else (piece["name"][len(slot):].lstrip("_") if piece["name"].startswith(slot) else piece["name"])
        if outfit == "":
            items.append((slot, m))
    return items


def old_texture_folder(index, models, out_dir: Path):
    """Decode the old pieces' texture layers into PNGs so the renderer can sample them.

    PNG/TGA/BMP/DDS decode with the stdlib; JPEG game textures need Pillow (optional).
    Layers that cannot be decoded stay flat-coloured.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    done = set()
    for _slot, m in models:
        for mat in m.get("materials", []):
            layer = (mat.get("layers") or [""])[0]
            if not layer or layer.lower() in done:
                continue
            done.add(layer.lower())
            leaf = layer.lower().rsplit("/", 1)[-1]
            blob = None
            # The force archives keep a piece's texture beside it: <folder>/<layer>.<ext>.
            for row in index.by_pack.get("force", []):
                key = row["key"]
                if sfcore_leaf(key).lower() != leaf or core.ext_of(key) not in core.IMAGE_EXTS:
                    continue
                blob = index.read_key(key)
                if blob is not None:
                    break
            if blob is None:
                continue
            try:
                mode, data, ext = core.image_to_png(blob)
            except Exception:
                continue
            if ext == ".png":
                (out_dir / (layer.rsplit("/", 1)[-1] + ".png")).write_bytes(data)
            elif ext == ".jpg":
                try:
                    from PIL import Image  # optional, local only
                    import io
                    im = Image.open(io.BytesIO(blob)).convert("RGBA")
                    im.save(out_dir / (layer.rsplit("/", 1)[-1] + ".png"))
                except Exception:
                    pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--new", default=str(HERE / "frontborne_soldier_v2.lma"))
    ap.add_argument("--out", default=str(HERE / "preview"))
    ap.add_argument("--real-data", default="")
    ap.add_argument("--clip", default="u_04_wait")
    ap.add_argument("--skip-new", action="store_true")
    ap.add_argument("--only-compare", action="store_true")
    ap.add_argument("--size", default="420x620")
    args = ap.parse_args(argv)
    W, H = (int(x) for x in args.size.lower().split("x"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    new_path = Path(args.new)
    new_model = core.read_model(new_path)
    new_tex = rd.TextureSet([new_path.parent])
    print(f"new soldier: {core.model_stats(new_model)['triangles']} tris, {core.model_stats(new_model)['vertices']} verts")

    if args.real_data:
        import sfexport as sx
        index = sx.DataIndex(args.real_data)
        clip_file = index.find(f"motion/{args.clip.lower()}.lma")
        clip = core.read_model_bytes(index.read_key(f"motion/{args.clip.lower()}.lma")) if clip_file else None
        old_parts = assemble_old_soldier(index, "delta")
        old_tris = sum(core.model_stats(m)["triangles"] for _s, m in old_parts)
        print(f"old Delta soldier: {len(old_parts)} pieces, {old_tris} tris ({', '.join(s for s, _ in old_parts)})")
        print(f"clip {args.clip}: {'found' if clip else 'NOT FOUND'}")
        pose_t = sm.clip_duration(clip) * 0.45 if clip else 0.0
        temp = Path(tempfile.mkdtemp(prefix="fb_oldtex_"))
        old_texture_folder(index, old_parts, temp)
        old_tex = rd.TextureSet([temp])
        old_items_bind = [rd.RenderItem(m, old_tex) for _s, m in old_parts]
        new_item_bind = rd.RenderItem(new_model, new_tex)
        if not args.skip_new and not args.only_compare:
            for name, (eye, tgt) in VIEWS.items():
                w, h, rgba, _ = rd.render_scene([new_item_bind], W, H, eye, tgt, 36.0)
                rd.save_png(out / f"{name}.png", w, h, rgba)
            print(f"wrote {out}/front.png, three_quarter.png, side.png, back.png")
            if clip:
                for name, (eye, tgt) in (("front", VIEWS["front"]), ("three_quarter", VIEWS["three_quarter"])):
                    it = rd.RenderItem(new_model, new_tex, clip=clip, t=pose_t)
                    w, h, rgba, _ = rd.render_scene([it], W, H, eye, tgt, 36.0)
                    rd.save_png(out / f"posed_{name}.png", w, h, rgba)
                print(f"wrote {out}/posed_front.png, posed_three_quarter.png  (clip {args.clip}, {pose_t:.2f} s)")
        if args.only_compare or not args.skip_new:
            for name in ("front", "three_quarter"):
                eye, tgt = VIEWS[name]
                wo, ho, ro, _ = rd.render_scene(old_items_bind, W, H, eye, tgt, 36.0)
                wn, hn, rn, _ = rd.render_scene([new_item_bind], W, H, eye, tgt, 36.0)
                cw, ch, cr = rd.hstack([(wo, ho, ro), (wn, hn, rn)], gap=6)
                rd.save_png(out / f"compare_{name}.png", cw, ch, cr)
            if clip:
                eye, tgt = VIEWS["three_quarter"]
                old_posed = [rd.RenderItem(m, old_tex, clip=clip, t=pose_t) for _s, m in old_parts]
                new_posed = rd.RenderItem(new_model, new_tex, clip=clip, t=pose_t)
                wo, ho, ro, _ = rd.render_scene(old_posed, W, H, eye, tgt, 36.0)
                wn, hn, rn, _ = rd.render_scene([new_posed], W, H, eye, tgt, 36.0)
                cw, ch, cr = rd.hstack([(wo, ho, ro), (wn, hn, rn)], gap=6)
                rd.save_png(out / "compare_posed.png", cw, ch, cr)
            print(f"wrote {out}/compare_front.png, compare_three_quarter.png" + (", compare_posed.png" if clip else "") +
                  "  (old | new; old is your own data, do not commit these)")
        return 0

    # No real data: new model only.
    item = rd.RenderItem(new_model, new_tex)
    for name, (eye, tgt) in VIEWS.items():
        w, h, rgba, _ = rd.render_scene([item], W, H, eye, tgt, 36.0)
        rd.save_png(out / f"{name}.png", w, h, rgba)
    print(f"wrote {out}/front.png, three_quarter.png, side.png, back.png")
    print("Pass --real-data <play-soldier-front/data> to render the old soldier beside it and a posed preview.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
