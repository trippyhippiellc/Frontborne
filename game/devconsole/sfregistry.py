from sfcore import *  # noqa: F401,F403
from sfgeo import *  # noqa: F401,F403
from sfdata import *  # noqa: F401,F403
from sfexport import *  # noqa: F401,F403

def default_registry_path(game_root) -> Path:
    return Path(game_root) / "bin" / "dev_registry.json"


def default_layer_dir(game_root) -> Path:
    return Path(game_root) / "bin" / "devdata"


def new_registry() -> dict:
    return {"version": 1, "console": VERSION, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "weapons": [], "characters": [], "items": [], "textures": [], "sounds": [], "props": [], "assets": []}


def load_registry(path) -> dict:
    p = Path(path)
    if not p.is_file():
        return new_registry()
    try:
        reg = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FormatError(f"{p}: registry is not valid JSON ({exc})")
    if not isinstance(reg, dict):
        raise FormatError(f"{p}: registry is not a JSON object")
    base = new_registry()
    for k, v in base.items():
        reg.setdefault(k, v)
    return reg


def save_registry(path, reg: dict):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    reg["version"] = 1
    reg["console"] = VERSION
    reg["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(reg, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def upsert_registry_list(reg: dict, section: str, item: dict, match_key: str):
    rows = reg.setdefault(section, [])
    for i, row in enumerate(rows):
        if row.get(match_key) == item.get(match_key):
            rows[i] = item
            return
    rows.append(item)


def layer_archive_path(layer_dir, pack: str) -> Path:
    return Path(layer_dir) / pack / "x001.sff"


def layer_read(layer_dir, pack: str) -> list[tuple[str, bytes]]:
    """Entries of the layer's archive for `pack`, keyed like the game looks them up (lower slash)."""
    p = layer_archive_path(layer_dir, pack)
    if not p.is_file():
        return []
    try:
        return [(norm_key(n), b) for n, b in read_archive_all(p)]
    except (FormatError, OSError):
        return []


def layer_write(layer_dir, pack: str, entries: list[tuple[str, bytes]]):
    write_archive(layer_archive_path(layer_dir, pack), entries)


def layer_replace_folder(layer_dir, pack: str, folder_key: str, new_entries: list[tuple[str, bytes]]):
    """Replace every entry under `folder_key/` (or key) in the dev layer's archive for `pack`, keeping the rest."""
    prefix = folder_key.rstrip("/").lower() + "/"
    kept = [(n, b) for (n, b) in layer_read(layer_dir, pack) if not norm_key(n).startswith(prefix) and norm_key(n) != folder_key.lower()]
    layer_write(layer_dir, pack, kept + new_entries)


def layer_put_file(layer_dir, pack: str, key: str, blob: bytes):
    kw = norm_key(key)
    kept = [(n, b) for (n, b) in layer_read(layer_dir, pack) if norm_key(n) != kw]
    layer_write(layer_dir, pack, kept + [(kw, blob)])


# ── Template discovery (for importing into a weapon / character slot) ───────────
def weapon_sets(index: DataIndex) -> list[dict]:
    """The weapon folders in the data archives, the way sf::discover_weapons groups them."""
    found: dict[str, dict] = {}
    for row in index.by_pack.get("weapon", []):
        key = row["key"]
        if not key.startswith("bhw/") or ext_of(key) not in MODEL_EXTS + (".sfc", ".sfm"):
            continue
        folder = folder_of(key)
        nested = folder[4:].find("/")
        if nested != -1:
            continue
        leaf = leaf_of(key)
        stem = stem_of(key)
        wid = leaf_of(folder)
        if wid.startswith("sf_a_"):
            wid = wid[5:]
        if not wid or wid == "texture":
            continue
        s = found.setdefault(folder, {"id": wid, "folder": folder, "gun": "", "rig": "", "hands": "", "clips": {},
                                      "config": "", "manifest": "", "textures": []})
        if ext_of(key) == ".sfm":
            s["manifest"] = key
        elif ext_of(key) == ".sfc":
            if leaf.endswith("_opt"):
                continue
            if leaf == f"sf_a_{wid}.sfc" or not s["config"]:
                s["config"] = key
        elif ext_of(key) == ".lma":
            if stem.startswith("sf_a_m_") or stem.startswith("sf_m_"):
                action = stem[5:] if stem.startswith("sf_a_m_") else stem[4:]
                s["clips"][action] = key
            elif stem.startswith("sf_a_b_") or stem.startswith("sf_b_"):
                s["rig"] = key
            elif stem.startswith("sf_a_hand") or stem.startswith("sf_hand"):
                if stem == "sf_a_hand" or stem == "sf_hand":
                    s.setdefault("generic_hands", key)
                else:
                    s["hands"] = key
            elif stem.startswith("sf_a_o_"):
                pass
            elif stem.startswith("sf_a_g_") or stem.startswith("sf_a_a_") or stem == f"sf_a_{wid}":
                s["gun"] = key
        # textures inside the folder
        if ext_of(key) in IMAGE_EXTS:
            s["textures"].append(key)
    out = []
    for s in found.values():
        if not s["gun"]:
            continue
        if not s["hands"]:
            s["hands"] = s.get("generic_hands", "")
        out.append(s)
    out.sort(key=lambda s: s["id"])
    return out


def force_sets(index: DataIndex) -> list[dict]:
    """The character folders in the force archive (sf::discover_forces)."""
    folders: dict[str, dict] = {}
    for row in index.by_pack.get("force", []):
        key = row["key"]
        if not (key.startswith("sf_c/") or key.startswith("sf_c_")):
            continue
        parts = key.split("/")
        if len(parts) != 2:
            continue
        folder, leaf = parts
        stem = stem_of(leaf)
        f = folders.setdefault(folder, {"id": folder[5:] if folder.startswith("sf_c_") else folder, "folder": folder,
                                        "prefix": folder + "_", "bone": "", "pieces": [], "accessories": [], "files": [], "textures": []})
        f["files"].append(key)
        if ext_of(key) in IMAGE_EXTS:
            f["textures"].append(key)
            continue
        if leaf.endswith("_bone" + ext_of(key)):
            f["bone"] = key
            if stem.endswith("_bone"):
                f["prefix"] = stem[:-5] + "_"
        elif stem.startswith("sf_o_"):
            f["accessories"].append({"name": stem[5:], "key": key})
        elif stem.startswith(f["prefix"]):
            name = stem[len(f["prefix"]):]
            if name != "collisionmesh":
                f["pieces"].append({"name": name, "key": key})
    # second pass now that prefixes are known from the bone files
    out = []
    for f in folders.values():
        fixed = []
        for key in f["files"]:
            if ext_of(key) not in MODEL_EXTS + IMAGE_EXTS:
                continue
            stem = stem_of(key)
            if stem.endswith("_bone") or stem.startswith("sf_o_"):
                continue
            if stem.startswith(f["prefix"]):
                name = stem[len(f["prefix"]):]
                if name != "collisionmesh":
                    fixed.append({"name": name, "key": key})
        f["pieces"] = sorted({p["name"]: p for p in fixed}.values(), key=lambda p: p["name"])
        if f["pieces"] or f["bone"]:
            out.append(f)
    out.sort(key=lambda f: f["id"])
    return out


def _clean_lma_for_storage(model: dict) -> dict:
    """Strip helper keys and clamp names to the 40-byte fixed buffers the LMA format has."""
    return model


def import_texture_into(tex_path, dest_stem: str, layer_dir, pack: str, key_prefix: str = "") -> dict:
    """Convert a texture file to PNG (or keep JPEG) and put it in the dev layer; returns info."""
    p = Path(tex_path)
    if not p.is_file():
        raise FormatError(f"{tex_path}: no such texture")
    raw = p.read_bytes()
    mode, data, ext_out = image_to_png(raw)
    stem = sanitise(dest_stem)
    key = (key_prefix.rstrip("/") + "/" if key_prefix else "") + stem + ext_out
    layer_put_file(layer_dir, pack, key, data)
    return {"stem": stem, "key": key, "file": stem + ext_out, "bytes": len(data), "format": ext_out.lstrip(".")}


# ── Weapon import ───────────────────────────────────────────────────────────────
def import_weapon(index: DataIndex, reg: dict, layer_dir, name: str, template_id: str, mesh_path,
                  texture_paths: list[str] | None = None, replace_code: str = "", display_name: str = "",
                  stats: dict | None = None, sounds: dict | None = None) -> dict:
    """Import an OBJ/glTF (+ textures) as a dev weapon built on a base weapon's rig and clips."""
    name = sanitise(name).lower()
    sets = weapon_sets(index)
    tmpl = next((s for s in sets if s["id"] == template_id), None)
    if tmpl is None:
        raise FormatError(f"template weapon {template_id!r} not found in {index.root} (choices: {', '.join(s['id'] for s in sets[:12])}...)")
    tgun_blob = index.read_key(tmpl["gun"])
    if tgun_blob is None:
        raise FormatError(f"template gun {tmpl['gun']} is unreadable")
    tgun = read_model_bytes(tgun_blob)
    raw = import_obj_raw(mesh_path)
    # Texture: first supplied texture (or keep the template's own layers).
    outer_tex = {}
    stem = None
    if texture_paths:
        stem = f"dev_{name}"
        outer_tex = import_texture_into(texture_paths[0], stem, layer_dir, "weapon", f"x/dev/bhw/sf_a_{name}")
    new_gun = raw_to_lma(raw, f"sf_a_g_{name}", template=tgun, texture_stem=stem)
    # Export-scale -> native units: OBJ was exported metres (native * 0.233/100); divide back.
    # raw_to_lma was called with invert_scale=1.0 above; rescale here from the OBJ's own scale.
    scale_used = None
    side_j = Path(mesh_path).with_suffix(".json")
    if side_j.is_file():
        try:
            scale_used = float(json.loads(side_j.read_text(encoding="utf-8")).get("scale", {}).get("export_scale", 0)) or None
        except (OSError, ValueError, TypeError):
            scale_used = None
    if scale_used is None:
        scale_used = round(default_export_scale("weapon/" + tmpl["folder"] + "/x"), 8)
    inv = 1.0 / scale_used
    for sm in new_gun["meshes"]:
        for sub in sm["submeshes"]:
            for v in sub["vertices"]:
                v["pos"] = (v["pos"][0] * inv, v["pos"][1] * inv, v["pos"][2] * inv)
    folder = f"x/dev/bhw/sf_a_{name}"
    entries: list[tuple[str, bytes]] = []
    gun_key = f"{folder}/sf_a_g_{name}.lma"
    entries.append((gun_key, write_lma(new_gun)))
    # Copy the template's rig, hands, clips, config and manifest bytes (new folder, own names).
    for what in ("rig", "hands", "config", "manifest"):
        k = tmpl.get(what, "")
        if k:
            blob = index.read_key(k)
            if blob is not None:
                leaf = leaf_of(k)
                if what == "config":
                    leaf = f"sf_a_{name}.sfc"
                elif what == "manifest":
                    leaf = f"sf_a_{name}.sfm"
                entries.append((f"{folder}/{leaf}", blob))
    for action, k in tmpl.get("clips", {}).items():
        blob = index.read_key(k)
        if blob is not None:
            entries.append((f"{folder}/{leaf_of(k)}", blob))
    # The template's own textures: copy them into the dev folder too, so an import without a
    # new texture still resolves the material layer (folder/<layer>.<ext>) in the game.
    for layer in model_textures(tgun):
        found = index.resolve_texture(layer, tmpl["gun"], "weapon")
        if found:
            tex_key, tbytes = found
            entries.append((f"{folder}/{leaf_of(tex_key)}", tbytes))
    layer_replace_folder(layer_dir, "weapon", folder, entries)
    # Texture entries for an imported texture were placed before layer_replace_folder; re-add them.
    if stem and texture_paths:
        mode, data, ext_out = image_to_png(Path(texture_paths[0]).read_bytes())
        layer_put_file(layer_dir, "weapon", f"{folder}/{stem}{ext_out}", data)
    new_stats = dict(stats or {})
    entry = {
        "name": name, "display": display_name or name, "code": f"x:dev:{name}", "template": template_id,
        "replace": replace_code or "", "model": folder,
        "slot": new_stats.get("slot", "Primary"), "klass": new_stats.get("klass", "Rifle"),
        "stats": new_stats, "sounds": dict(sounds or {}),
        "source": {"mesh": str(mesh_path), "textures": [str(t) for t in (texture_paths or [])], "template": template_id},
        "output": {"lma": gun_key, "vertices": model_stats(new_gun)["vertices"], "triangles": model_stats(new_gun)["triangles"]},
        "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    for key in ("damage", "head_multiplier", "range", "falloff_start", "falloff_min", "rpm", "automatic", "magazine", "reserve",
                "reload_time", "draw_time", "spread_stand", "spread_crouch", "spread_move", "spread_per_shot", "spread_max",
                "spread_recover", "melee_range", "move_speed"):
        if key in new_stats:
            entry[key] = new_stats[key]
    upsert_registry_list(reg, "weapons", entry, "name")
    upsert_registry_list(reg, "assets", {
        "name": name, "type": "weapon", "slot": {"weapon": name, "replaces": replace_code or None, "template": template_id},
        "stats": entry.get("stats", {}), "sounds": entry.get("sounds", {}), "source": entry["source"],
        "imported_at": entry["imported_at"],
    }, "name")
    return entry


# ── Character import ────────────────────────────────────────────────────────────
def import_character(index: DataIndex, reg: dict, layer_dir, name: str, template_id: str, mesh_path,
                     piece_name: str, texture_paths: list[str] | None = None, display_name: str = "",
                     stats: dict | None = None) -> dict:
    """Import an OBJ/glTF as a new dev soldier skin, built on a base force's rig and other pieces."""
    name = sanitise(name).lower()
    sets = force_sets(index)
    tmpl = next((s for s in sets if s["id"] == template_id), None)
    if tmpl is None:
        raise FormatError(f"template character {template_id!r} not found (choices: {', '.join(s['id'] for s in sets[:14])}...)")
    piece = next((p for p in tmpl["pieces"] if p["name"] == piece_name), None)
    if piece is None:
        raise FormatError(f"template piece {piece_name!r} not found (choices: {', '.join(p['name'] for p in tmpl['pieces'])})")
    piece_blob = index.read_key(piece["key"])
    if piece_blob is None:
        raise FormatError(f"template piece {piece['key']} is unreadable")
    tpiece = read_model_bytes(piece_blob)
    raw = import_obj_raw(mesh_path)
    stem = None
    if texture_paths:
        stem = f"dev_{name}"
    # Sidecar beside the OBJ: its export scale (metres -> native units) and its skin weights.
    side_doc = {}
    side_j = Path(mesh_path).with_suffix(".json")
    if side_j.is_file():
        try:
            side_doc = json.loads(side_j.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            side_doc = {}
    scale_used = None
    try:
        scale_used = float(side_doc.get("scale", {}).get("export_scale", 0)) or None
    except (TypeError, ValueError):
        scale_used = None
    if scale_used is None:
        scale_used = round(FORCE_CM_PER_UNIT / 100.0, 8)
    inv = 1.0 / scale_used
    new_piece = raw_to_lma(raw, piece["name"], template=tpiece, texture_stem=stem, invert_scale=inv,
                           skin_table=side_doc.get("skin"))
    folder = f"x/dev/sf_c_{name}"
    entries: list[tuple[str, bytes]] = []
    for key in tmpl["files"]:
        if key == piece["key"]:
            entries.append((f"{folder}/{leaf_of(key)}", write_lma(new_piece)))
            continue
        blob = index.read_key(key)
        if blob is not None:
            entries.append((f"{folder}/{leaf_of(key)}", blob))
    layer_replace_folder(layer_dir, "force", folder, entries)
    if stem and texture_paths:
        mode, data, ext_out = image_to_png(Path(texture_paths[0]).read_bytes())
        layer_put_file(layer_dir, "force", f"{folder}/{stem}{ext_out}", data)
    base_def = next((f for f in forces_table() if f["model"] == template_id), None)
    entry = {
        "name": name, "display": display_name or name, "code": f"x:dev:{name}", "template": template_id, "piece": piece_name,
        "model": folder, "force": template_id, "art": template_id, "stats": dict(stats or {}),
        "source": {"mesh": str(mesh_path), "textures": [str(t) for t in (texture_paths or [])], "template": template_id, "piece": piece_name},
        "output": {"lma": f"{folder}/{leaf_of(piece['key'])}", **model_stats(new_piece)},
        "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    upsert_registry_list(reg, "characters", entry, "name")
    upsert_registry_list(reg, "assets", {
        "name": name, "type": "character", "slot": {"character": name, "template": template_id, "piece": piece_name},
        "stats": entry.get("stats", {}), "source": entry["source"], "imported_at": entry["imported_at"],
    }, "name")
    return entry


def forces_table() -> list[dict]:
    """The base twelve forces as Rules.cpp declares them (ids for the dev registry's 'force')."""
    return [
        {"id": 0, "model": "artc", "name": "ARTC"}, {"id": 1, "model": "delta", "name": "Delta Force"},
        {"id": 2, "model": "rokmc", "name": "ROKMC"}, {"id": 3, "model": "ksf", "name": "KSF"},
        {"id": 4, "model": "sas", "name": "SAS"}, {"id": 5, "model": "spetsnaz", "name": "Spetsnaz"},
        {"id": 6, "model": "ura", "name": "URA"}, {"id": 7, "model": "kormarine", "name": "KorMarine"},
        {"id": 8, "model": "mulan", "name": "Mulan"}, {"id": 9, "model": "psu", "name": "PSU"},
        {"id": 10, "model": "forcerecon", "name": "Force Recon"}, {"id": 11, "model": "undead", "name": "Undead"},
    ]


# ── Prop import ─────────────────────────────────────────────────────────────────
def import_prop(index: DataIndex | None, reg: dict, layer_dir, name: str, mesh_path, texture_paths: list[str] | None = None,
                placement: dict | None = None, label: str = "", behaviour: str = "static") -> dict:
    """Import an OBJ/glTF as a map prop: LMA stored in the dev force layer under x/dev/props/."""
    name = sanitise(name).lower()
    raw = import_obj_raw(mesh_path)
    stem = f"devprop_{name}"
    new_model = raw_to_lma(raw, name, template=None, texture_stem=stem if texture_paths else None)
    scale_used = None
    side_j = Path(mesh_path).with_suffix(".json")
    if side_j.is_file():
        try:
            scale_used = float(json.loads(side_j.read_text(encoding="utf-8")).get("scale", {}).get("export_scale", 0)) or None
        except (OSError, ValueError, TypeError):
            scale_used = None
    if scale_used is None:
        scale_used = round(FORCE_CM_PER_UNIT / 100.0, 8)
    inv = 1.0 / scale_used
    for sm in new_model["meshes"]:
        for sub in sm["submeshes"]:
            for v in sub["vertices"]:
                v["pos"] = (v["pos"][0] * inv, v["pos"][1] * inv, v["pos"][2] * inv)
    # The game's load_force_prop() asks for <model>.lma, so the registry stores the key without
    # the extension (e.g. "x/dev/props/crate"); the layer file itself keeps it.
    model_key = f"x/dev/props/{name}"
    key = model_key + ".lma"
    layer_put_file(layer_dir, "force", key, write_lma(new_model))
    if texture_paths:
        mode, data, ext_out = image_to_png(Path(texture_paths[0]).read_bytes())
        layer_put_file(layer_dir, "force", f"{stem}{ext_out}", data)
    if behaviour not in PROP_BEHAVIOURS:
        behaviour = "static"
    entry = {
        "id": f"prop_{name}", "name": name, "label": label or name, "type": "prop", "model": model_key, "behaviour": behaviour,
        "weapon": "", "map": (placement or {}).get("map", "") or "",
        "x": float((placement or {}).get("x", 0.0)), "y": float((placement or {}).get("y", 0.0)),
        "z": float((placement or {}).get("z", 0.0)), "yaw": float((placement or {}).get("yaw", 0.0)),
        "scale": float((placement or {}).get("scale", 1.0)),
        "source": {"mesh": str(mesh_path), "textures": [str(t) for t in (texture_paths or [])]},
        "output": {"lma": key, **model_stats(new_model)},
        "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    upsert_registry_list(reg, "props", entry, "id")
    upsert_registry_list(reg, "assets", {
        "name": name, "type": "prop", "slot": {"prop": entry["id"], "map": entry["map"] or None, "behaviour": entry["behaviour"]},
        "stats": {}, "sounds": {}, "source": entry["source"], "imported_at": entry["imported_at"],
    }, "name")
    return entry


def import_item(reg: dict, name: str, display_name: str = "", slot: dict | None = None, stats: dict | None = None,
                sounds: dict | None = None) -> dict:
    """Register an item (labelling only: the registry carries it for the console and for future hooks)."""
    name = sanitise(name).lower()
    entry = {"name": name, "display": display_name or name, "type": "item", "slot": dict(slot or {}),
             "stats": dict(stats or {}), "sounds": dict(sounds or {}), "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    upsert_registry_list(reg, "items", entry, "name")
    upsert_registry_list(reg, "assets", entry, "name")
    return entry


def import_sound(reg: dict, layer_dir, name: str, sound_path, display_name: str = "", slot: dict | None = None) -> dict:
    """Copy a sound file into the dev sound layer and register it (labelling: no game sound hook yet)."""
    p = Path(sound_path)
    if not p.is_file():
        raise FormatError(f"{sound_path}: no such sound")
    name = sanitise(name).lower()
    ext = p.suffix.lower() or ".wav"
    key = f"x/dev/sound/{name}{ext}"
    layer_put_file(layer_dir, "sound", key, p.read_bytes())
    entry = {"name": name, "display": display_name or name, "type": "sound", "slot": dict(slot or {}),
             "sounds": {name: key}, "output": {"file": key}, "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    upsert_registry_list(reg, "sounds", entry, "name")
    upsert_registry_list(reg, "assets", entry, "name")
    return entry


# ── CLI ─────────────────────────────────────────────────────────────────────────


# ── Registry validation (content pipeline diagnostics) ─────────────────────────
# Returns {"ok": bool, "errors": [..], "warnings": [..]}. Errors mean the registry or the
# dev layer it points at is broken (the game will silently ignore or misload that entry).
# Warnings mean the entry loads but is incomplete or a later entry may win.
REGISTRY_SECTIONS = ("weapons", "characters", "props", "items", "textures", "sounds", "assets")
ASSET_TYPES = ("weapon", "character", "prop", "item", "texture", "sound")


def _layer_keys(layer_dir, pack: str) -> set[str]:
    return {norm_key(n) for n, _b in layer_read(layer_dir, pack)}


def validate_registry(reg: dict, layer_dir=None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(reg, dict):
        return {"ok": False, "errors": ["registry is not a JSON object"], "warnings": []}
    ver = reg.get("version", 1)
    if not isinstance(ver, int) or isinstance(ver, bool):
        errors.append("version must be an integer")
    elif ver > 1:
        warnings.append(f"registry version {ver} is newer than this console understands (1); unknown fields are kept")
    for sec in REGISTRY_SECTIONS:
        if sec in reg and not isinstance(reg[sec], list):
            errors.append(f"{sec}: must be a list")
    if errors and any("must be a list" in e for e in errors):
        return {"ok": False, "errors": errors, "warnings": warnings}

    layer = Path(layer_dir) if layer_dir else None
    force_keys = _layer_keys(layer, "force") if layer else None
    weapon_keys = _layer_keys(layer, "weapon") if layer else None
    sound_keys = _layer_keys(layer, "sound") if layer else None

    def rows(sec):
        return [r for r in reg.get(sec, []) if isinstance(r, dict)]

    def seen(sec, field):
        out: dict[str, int] = {}
        for i, r in enumerate(rows(sec)):
            val = str(r.get(field, "") or "").strip().lower()
            if not val:
                errors.append(f"{sec}[{i}]: missing {field}")
                continue
            if val in out:
                warnings.append(f"{sec}[{i}]: duplicate {field} '{val}' (also at index {out[val]}); the later entry wins")
            out[val] = i
        return out

    weapon_names = seen("weapons", "name")
    weapon_codes = seen("weapons", "code")
    for i, w in enumerate(rows("weapons")):
        name = str(w.get("name", "")).strip().lower()
        model = str(w.get("model", "")).strip().replace("\\", "/").strip("/").lower()
        code = str(w.get("code", ""))
        if not model:
            errors.append(f"weapons[{i}] ({name or '?'}): missing model folder")
        elif weapon_keys is not None:
            gun = f"{model}/sf_a_g_{name}.lma"
            if gun not in weapon_keys and not any(k.startswith(model + "/") and k.endswith(".lma") for k in weapon_keys):
                errors.append(f"weapons[{i}] ({name or '?'}): model folder '{model}' is not in the weapon dev layer")
        if code and not code.startswith("x:dev:") and not w.get("replace"):
            warnings.append(f"weapons[{i}] ({name or '?'}): code '{code}' is not an x:dev: code and has no replace slot")
        if not w.get("template") and not w.get("replace"):
            warnings.append(f"weapons[{i}] ({name or '?'}): no template weapon; stats fall back to defaults")

    char_names = seen("characters", "name")
    for i, c in enumerate(rows("characters")):
        name = str(c.get("name", "")).strip().lower()
        model = str(c.get("model", "")).strip().replace("\\", "/").strip("/").lower()
        if model and force_keys is not None:
            if not any(k.startswith(model + "/") for k in force_keys):
                errors.append(f"characters[{i}] ({name or '?'}): model folder '{model}' is not in the force dev layer")
        if not c.get("piece"):
            warnings.append(f"characters[{i}] ({name or '?'}): no piece name; the whole template is used")

    prop_ids = seen("props", "id")
    for i, p in enumerate(rows("props")):
        pid = str(p.get("id", ""))
        beh = str(p.get("behaviour", "static") or "static")
        model = str(p.get("model", "")).strip().replace("\\", "/").strip("/").lower()
        if beh not in PROP_BEHAVIOURS:
            errors.append(f"props[{i}] ({pid or '?'}): unknown behaviour '{beh}' (allowed: {', '.join(PROP_BEHAVIOURS)})")
        if not model:
            errors.append(f"props[{i}] ({pid or '?'}): missing model key")
        else:
            if model.endswith(".lma") or model.endswith(".fxa"):
                warnings.append(f"props[{i}] ({pid or '?'}): model key should not have an extension ('{model}')")
            if force_keys is not None and (model + ".lma") not in force_keys:
                errors.append(f"props[{i}] ({pid or '?'}): model '{model}.lma' is not in the force dev layer")
        if beh in ("weapon_spawn", "pickup") and not str(p.get("weapon", "")).strip():
            warnings.append(f"props[{i}] ({pid or '?'}): behaviour '{beh}' has no weapon code")
        if str(p.get("map", "")).strip() == "" and str(p.get("id", "")).strip():
            warnings.append(f"props[{i}] ({pid or '?'}): no map; the prop is saved but never placed")
        for k in ("x", "y", "z", "yaw", "scale"):
            if k in p and not isinstance(p[k], (int, float)):
                try:
                    float(p[k])
                except (TypeError, ValueError):
                    errors.append(f"props[{i}] ({pid or '?'}): {k} is not a number")

    seen("textures", "name")
    for i, t in enumerate(rows("textures")):
        key = norm_key(str(t.get("file", "")))
        if not key:
            errors.append(f"textures[{i}] ({t.get('name', '?')}): missing file key")
        elif layer is not None:
            pack = str(t.get("pack", "weapon") or "weapon")
            if key not in _layer_keys(layer, pack):
                errors.append(f"textures[{i}] ({t.get('name', '?')}): '{key}' is not in the '{pack}' dev layer")

    seen("sounds", "name")
    for i, s in enumerate(rows("sounds")):
        out = s.get("output") if isinstance(s.get("output"), dict) else {}
        key = norm_key(str(out.get("file", "") or s.get("file", "")))
        if not key:
            errors.append(f"sounds[{i}] ({s.get('name', '?')}): missing output file key")
        elif sound_keys is not None and key not in sound_keys:
            errors.append(f"sounds[{i}] ({s.get('name', '?')}): '{key}' is not in the sound dev layer")

    assets = seen("assets", "name")
    for i, a in enumerate(rows("assets")):
        atype = str(a.get("type", ""))
        if atype not in ASSET_TYPES:
            warnings.append(f"assets[{i}] ({a.get('name', '?')}): unknown type '{atype}'")
        elif atype == "weapon" and a.get("name") and str(a.get("name")).lower() not in weapon_names:
            errors.append(f"assets[{i}] ({a.get('name', '?')}): weapon entry does not exist in weapons")
        elif atype == "character" and a.get("name") and str(a.get("name")).lower() not in char_names:
            errors.append(f"assets[{i}] ({a.get('name', '?')}): character entry does not exist in characters")
        elif atype == "prop" and a.get("name") and str(a.get("name")).lower() not in prop_ids:
            errors.append(f"assets[{i}] ({a.get('name', '?')}): prop entry does not exist in props")

    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "counts": {s: len(rows(s)) for s in REGISTRY_SECTIONS}}
