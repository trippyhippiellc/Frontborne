from sfcore import *  # noqa: F401,F403

# ── OBJ / MTL export ────────────────────────────────────────────────────────────
def _mat_name(i: int, mat: dict | None) -> str:
    return f"mat{i}_{sanitise(mat['name']) if mat else 'none'}"


def export_obj(m: dict, out_dir, name: str, scale: float = 1.0):
    """Write <name>.obj and <name>.mtl, return (obj_path, mtl_path)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    obj_path = out / f"{name}.obj"
    mtl_path = out / f"{name}.mtl"
    mtl_lines = [f"# Frontborne Dev Console {VERSION} material library"]
    for i, mat in enumerate(m["materials"]):
        tex = mat["layers"][0] if mat.get("layers") else ""
        mtl_lines += [f"newmtl {_mat_name(i, mat)}", "Kd 1.000 1.000 1.000", "Ka 0.000 0.000 0.000",
                      "Ks 0.000 0.000 0.000", "d 1.0", "illum 1"]
        if tex:
            # Texture files are written beside the OBJ with the stem as their name (plus .png/.jpg).
            stem = tex.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
            mtl_lines.append(f"map_Kd {sanitise(stem)}.png")
    mtl_path.write_text("\n".join(mtl_lines) + "\n", encoding="utf-8")

    lines = [f"# Frontborne Dev Console {VERSION} export of {m.get('kind', 'LMA')} "
             f"({len(m['nodes'])} nodes, {len(m['meshes'])} meshes, scale {scale:g})",
             f"mtllib {mtl_path.name}", f"o {sanitise(name)}"]
    nv = nvt = nvn = 1
    for mesh in m["meshes"]:
        node = m["nodes"][mesh["node"]]["name"] if mesh["node"] < len(m["nodes"]) else f"node{mesh['node']}"
        for si, sub in enumerate(mesh["submeshes"]):
            mat_i = sub["material"]
            mat = m["materials"][mat_i] if mat_i < len(m["materials"]) else None
            lines.append(f"g {sanitise(node)}_s{si}")
            lines.append(f"usemtl {_mat_name(mat_i, mat)}")
            lines.append("s off")
            for v in sub["vertices"]:
                p = v["pos"]
                nn = v["normal"]
                uv = v["uv"]
                lines.append(f"v {p[0] * scale:.6f} {p[1] * scale:.6f} {p[2] * scale:.6f}")
                lines.append(f"vt {uv[0]:.6f} {1.0 - uv[1]:.6f}")
                lines.append(f"vn {nn[0]:.6f} {nn[1]:.6f} {nn[2]:.6f}")
            count = len(sub["vertices"])
            for t in range(0, len(sub["indices"]), 3):
                a, b, c = sub["indices"][t:t + 3]
                lines.append(f"f {nv + a}/{nvt + a}/{nvn + a} {nv + b}/{nvt + b}/{nvn + b} {nv + c}/{nvt + c}/{nvn + c}")
            nv += count
            nvt += count
            nvn += count
    obj_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return obj_path, mtl_path


# ── glTF 2.0 export (.gltf with embedded buffer, and .glb) ──────────────────────
def _gltf_geometry(m: dict, scale: float):
    """Flatten the model into primitives (one per submesh) with a shared per-submesh buffer."""
    prims = []
    for mesh in m["meshes"]:
        for si, sub in enumerate(mesh["submeshes"]):
            if not sub["vertices"] or not sub["indices"]:
                continue
            pos, nrm, uv, idx = [], [], [], []
            for v in sub["vertices"]:
                pos += [v["pos"][0] * scale, v["pos"][1] * scale, v["pos"][2] * scale]
                nrm += [v["normal"][0], v["normal"][1], v["normal"][2]]
                uv += [v["uv"][0], 1.0 - v["uv"][1]]
            idx = list(sub["indices"])
            prims.append({"node": mesh["node"], "material": sub["material"], "pos": pos, "nrm": nrm, "uv": uv, "idx": idx,
                          "name": f"{sanitise(m['nodes'][mesh['node']]['name'] if mesh['node'] < len(m['nodes']) else 'node')}_{si}"})
    return prims


def export_gltf(m: dict, out_dir, name: str, scale: float = 1.0, tex_uris: dict | None = None):
    """Write <name>.gltf and <name>.glb. tex_uris maps material index -> file URI beside the gltf."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    prims = _gltf_geometry(m, scale)
    tex_uris = tex_uris or {}
    bin_buf = bytearray()
    accessors, buffer_views, primitives, materials, textures, images = [], [], [], [], [], []
    mat_index = {}
    mat_to_tex = {}
    for i, mat in enumerate(m["materials"]):
        uri = tex_uris.get(i)
        gmat = {"name": _mat_name(i, mat), "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}}
        if uri:
            if i not in mat_to_tex:
                images.append({"uri": uri})
                textures.append({"source": len(images) - 1, "sampler": 0})
                mat_to_tex[i] = len(textures) - 1
            gmat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": mat_to_tex[i]}
        mat_index[i] = len(materials)
        materials.append(gmat)

    def add_view(blob: bytes, target: int | None = None):
        while len(bin_buf) % 4:
            bin_buf.append(0)
        view = {"buffer": 0, "byteOffset": len(bin_buf), "byteLength": len(blob)}
        if target:
            view["target"] = target
        bin_buf.extend(blob)
        buffer_views.append(view)
        return len(buffer_views) - 1

    for p in prims:
        vcount = len(p["pos"]) // 3
        pos_blob = struct.pack(f"<{len(p['pos'])}f", *p["pos"])
        nrm_blob = struct.pack(f"<{len(p['nrm'])}f", *p["nrm"])
        uv_blob = struct.pack(f"<{len(p['uv'])}f", *p["uv"])
        small = len(p["pos"]) // 3 < 65536
        idx_fmt = ("<%dH" if small else "<%dI") % len(p["idx"])
        idx_blob = struct.pack(idx_fmt, *p["idx"])
        pv = add_view(pos_blob, 34962)
        nv = add_view(nrm_blob, 34962)
        uv_v = add_view(uv_blob, 34962)
        iv = add_view(idx_blob, 34963)
        xs = p["pos"][0::3]
        ys = p["pos"][1::3]
        zs = p["pos"][2::3]
        acc = [
            {"bufferView": pv, "componentType": 5126, "count": vcount, "type": "VEC3",
             "min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)]},
            {"bufferView": nv, "componentType": 5126, "count": vcount, "type": "VEC3"},
            {"bufferView": uv_v, "componentType": 5126, "count": len(p["uv"]) // 2, "type": "VEC2"},
            {"bufferView": iv, "componentType": 5123 if small else 5125, "count": len(p["idx"]), "type": "SCALAR"},
        ]
        base = len(accessors)
        accessors += acc
        g = {"attributes": {"POSITION": base, "NORMAL": base + 1, "TEXCOORD_0": base + 2}, "indices": base + 3, "mode": 4}
        if p["material"] in mat_index:
            g["material"] = mat_index[p["material"]]
        primitives.append(g)

    # Skeleton as joint nodes (kept for Blender's armature import when it has bones).
    root_nodes = []
    joint_nodes = []
    for n in m.get("nodes", []):
        joint_nodes.append({"name": n.get("name") or "bone", "translation": list(n.get("pos", (0, 0, 0)))})
    if joint_nodes:
        by_name = {n["name"]: i for i, n in enumerate(joint_nodes)}
        for i, n in enumerate(m.get("nodes", [])):
            parent = by_name.get(n.get("parent", ""))
            if parent is not None and parent != i:
                joint_nodes[parent].setdefault("children", []).append(i)
            else:
                root_nodes.append(i)
    mesh_node_index = len(joint_nodes)
    scene_nodes = list(root_nodes) + [mesh_node_index]
    doc = {
        "asset": {"version": "2.0", "generator": f"Frontborne Dev Console {VERSION}"},
        "scene": 0,
        "scenes": [{"name": sanitise(name), "nodes": scene_nodes or [0]}],
        "nodes": joint_nodes + [{"name": sanitise(name), "mesh": 0}],
        "meshes": [{"name": sanitise(name), "primitives": primitives}],
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_buf)}],
        "materials": materials,
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
    }
    if textures:
        doc["textures"] = textures
        doc["images"] = images
    gltf = out / f"{name}.gltf"
    doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(bytes(bin_buf)).decode("ascii")
    gltf.write_text(json.dumps(doc, indent=1), encoding="utf-8")

    # GLB: JSON chunk (buffer without URI) + BIN chunk
    doc_glb = json.loads(json.dumps(doc))
    del doc_glb["buffers"][0]["uri"]
    jb = json.dumps(doc_glb, separators=(",", ":")).encode("utf-8")
    while len(jb) % 4:
        jb += b" "
    bb = bytes(bin_buf)
    while len(bb) % 4:
        bb += b"\0"
    total = 12 + 8 + len(jb) + 8 + len(bb)
    glb = out / f"{name}.glb"
    with open(glb, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(jb), b"JSON"))
        f.write(jb)
        f.write(struct.pack("<I4s", len(bb), b"BIN\0"))
        f.write(bb)
    return gltf, glb


# ── OBJ / MTL import ────────────────────────────────────────────────────────────
def parse_mtl(path) -> dict:
    mats = {}
    cur = None
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if parts[0].lower() == "newmtl":
            cur = parts[1].strip() if len(parts) > 1 else "material"
            mats[cur] = {"name": cur, "texture": ""}
        elif cur and parts[0].lower().startswith("map_kd") and len(parts) > 1:
            mats[cur]["texture"] = parts[1].strip()
    return mats


def parse_obj(path) -> dict:
    """Return {'groups': [{'name','material','verts','normals','uvs','faces'}], 'mtllib': str|None}."""
    p = Path(path)
    if not p.is_file():
        raise FormatError(f"{path}: no such OBJ")
    mtllib = None
    verts, uvs, norms = [], [], []
    groups = []
    cur = None
    cur_mat = ""
    cur_name = "default"

    def start(name):
        nonlocal cur
        cur = {"name": name, "material": "", "verts": [], "normals": [], "uvs": [], "faces": []}
        groups.append(cur)

    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        tag = parts[0]
        if tag == "mtllib" and len(parts) > 1:
            mtllib = " ".join(parts[1:])
        elif tag == "v" and len(parts) >= 4:
            verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif tag == "vt" and len(parts) >= 3:
            uvs.append((float(parts[1]), float(parts[2])))
        elif tag == "vn" and len(parts) >= 4:
            norms.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif tag == "usemtl" and len(parts) > 1:
            cur_mat = " ".join(parts[1:])
            if cur is None:
                start(cur_name)
            cur["material"] = cur_mat
        elif tag in ("g", "o") and len(parts) > 1:
            cur_name = " ".join(parts[1:])
            if cur is not None and (cur["verts"] or cur["faces"]):
                cur = None
        elif tag == "f" and len(parts) >= 4:
            if cur is None:
                start(cur_name)
            face = []
            for tok in parts[1:]:
                bits = tok.split("/")
                vi = int(bits[0])
                vi = vi - 1 if vi > 0 else len(verts) + vi
                ti = None
                ni = None
                if len(bits) > 1 and bits[1]:
                    ti = int(bits[1])
                    ti = ti - 1 if ti > 0 else len(uvs) + ti
                if len(bits) > 2 and bits[2]:
                    ni = int(bits[2])
                    ni = ni - 1 if ni > 0 else len(norms) + ni
                face.append((vi, ti, ni))
            # fan triangulation
            for k in range(1, len(face) - 1):
                cur["faces"].append((face[0], face[k], face[k + 1]))
    return {"groups": groups, "mtllib": mtllib, "verts": verts, "uvs": uvs, "norms": norms}


# ── glTF / GLB import ───────────────────────────────────────────────────────────
def _load_gltf(path) -> tuple[dict, list[bytes]]:
    p = Path(path)
    data = p.read_bytes()
    if data[:4] == b"glTF":
        magic, ver, total = struct.unpack_from("<4sII", data, 0)
        at = 12
        doc = None
        binchunk = b""
        while at + 8 <= len(data):
            clen, ctype = struct.unpack_from("<I4s", data, at)
            chunk = data[at + 8:at + 8 + clen]
            if ctype == b"JSON":
                doc = json.loads(chunk.decode("utf-8"))
            elif ctype == b"BIN\0":
                binchunk = chunk
            at += 8 + clen
        if doc is None:
            raise FormatError("GLB: no JSON chunk")
        return doc, [binchunk]
    doc = json.loads(data.decode("utf-8"))
    buffers = []
    for buf in doc.get("buffers", []):
        uri = buf.get("uri", "")
        if uri.startswith("data:"):
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        elif uri:
            buffers.append((p.parent / uri).read_bytes())
        else:
            buffers.append(b"")
    return doc, buffers


def _accessor_floats(doc, buffers, idx, comps):
    acc = doc["accessors"][idx]
    view = doc["bufferViews"][acc["bufferView"]]
    raw = buffers[view.get("buffer", 0)]
    off = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    ctype = acc["componentType"]
    fmt = {5126: "f", 5123: "H", 5125: "I", 5121: "B"}[ctype]
    size = struct.calcsize("<" + fmt)
    stride = view.get("byteStride") or size * comps
    out = []
    for i in range(acc["count"]):
        vals = struct.unpack_from("<" + fmt * comps, raw, off + i * stride)
        out.append(vals if comps > 1 else vals[0])
    return out


def test_gltf_roundtrip(obj_path) -> bool:
    """Small self-check helper used by tests: True when a .gltf beside the OBJ parses."""
    try:
        _load_gltf(Path(obj_path).with_suffix(".gltf"))
        return True
    except Exception:
        return False


def import_obj_raw(path) -> dict:
    """OBJ (or .gltf/.glb) -> {'groups': [{'name','material','texture','positions','normals','uvs','faces'}]}
    in the file's own units, with one vertex per unique (v, vt, vn) triple inside each group."""
    p = Path(path)
    if p.suffix.lower() in (".gltf", ".glb"):
        return _import_gltf_raw(p)
    obj = parse_obj(p)
    mtl = {}
    if obj.get("mtllib"):
        mpath = p.parent / obj["mtllib"]
        if mpath.is_file():
            mtl = parse_mtl(mpath)
    verts, uvs, norms = obj["verts"], obj["uvs"], obj["norms"]
    groups = []
    for g in obj["groups"]:
        if not g["faces"]:
            continue
        remap = {}
        positions, normals, out_uvs, faces = [], [], [], []
        for tri in g["faces"]:
            face = []
            for (vi, ti, ni) in tri:
                key = (vi, ti, ni)
                if key not in remap:
                    remap[key] = len(positions)
                    positions.append(verts[vi] if 0 <= vi < len(verts) else (0.0, 0.0, 0.0))
                    normals.append(norms[ni] if ni is not None and 0 <= ni < len(norms) else (0.0, 1.0, 0.0))
                    out_uvs.append(uvs[ti] if ti is not None and 0 <= ti < len(uvs) else (0.0, 0.0))
                face.append(remap[key])
            faces.append(tuple(face))
        m = mtl.get(g["material"], {})
        groups.append({"name": g["name"], "material": g["material"], "texture": m.get("texture", ""),
                       "positions": positions, "normals": normals, "uvs": out_uvs, "faces": faces})
    if not groups:
        raise FormatError(f"{p.name}: no faces found")
    return {"groups": groups, "doc_name": p.stem}


def _import_gltf_raw(p: Path) -> dict:
    doc, buffers = _load_gltf(p)
    images = doc.get("images", [])
    textures = doc.get("textures", [])
    materials = doc.get("materials", [])

    def mat_texture(mi):
        if mi is None or mi >= len(materials):
            return ""
        m = materials[mi]
        ti = (m.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}) or {}).get("index")
        if ti is None or ti >= len(textures):
            return ""
        src = textures[ti].get("source")
        if src is None or src >= len(images):
            return ""
        uri = images[src].get("uri", "")
        if uri and not uri.startswith("data:"):
            return uri
        if "bufferView" in images[src]:
            view = doc["bufferViews"][images[src]["bufferView"]]
            raw = buffers[view.get("buffer", 0)][view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
            ext = ".png" if raw[:4] == b"\x89PNG" else ".jpg" if raw[:2] == b"\xff\xd8" else ".bin"
            out = p.parent / f"{p.stem}_img{src}{ext}"
            out.write_bytes(raw)
            return out.name
        return ""
    groups = []
    for mesh_i, mesh in enumerate(doc.get("meshes", [])):
        for pi, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                continue
            positions = _accessor_floats(doc, buffers, attrs["POSITION"], 3)
            normals = _accessor_floats(doc, buffers, attrs["NORMAL"], 3) if "NORMAL" in attrs else [(0.0, 1.0, 0.0)] * len(positions)
            uvs = _accessor_floats(doc, buffers, attrs["TEXCOORD_0"], 2) if "TEXCOORD_0" in attrs else [(0.0, 0.0)] * len(positions)
            idx = _accessor_floats(doc, buffers, prim["indices"], 1) if "indices" in prim else list(range(len(positions)))
            faces = [(idx[t], idx[t + 1], idx[t + 2]) for t in range(0, len(idx) - 2, 3)]
            mi = prim.get("material")
            mname = materials[mi].get("name", f"mat{mi}") if mi is not None and mi < len(materials) else "material"
            groups.append({"name": f"{mesh.get('name', 'mesh')}_{pi}", "material": mname, "texture": mat_texture(mi),
                           "positions": positions, "normals": normals, "uvs": uvs, "faces": faces})
    if not groups:
        raise FormatError(f"{p.name}: no mesh primitives with POSITION")
    return {"groups": groups, "doc_name": p.stem}


def raw_to_lma(raw: dict, name: str, template: dict | None = None, texture_stem: str | None = None,
               invert_scale: float = 1.0, skin_table: list[dict] | None = None) -> dict:
    """Build an LMA model from parsed OBJ/glTF groups. template supplies nodes/skin/material names.

    invert_scale turns the imported file's units (metres) back into native model units.
    skin_table is the exported sidecar's "skin" list: the weights are matched back to the
    imported vertices by bind position, so an OBJ round trip keeps the rig.
    """
    if template is None:
        m = new_model()
        m["nodes"].append({"name": sanitise(name), "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)})
    else:
        m = {"kind": "LMA", "nodes": [dict(n) for n in template.get("nodes", [])], "meshes": [], "materials": [],
             "motion": [dict(p) for p in template.get("motion", [])]}
        if not m["nodes"]:
            m["nodes"].append({"name": sanitise(name), "parent": "", "pos": (0, 0, 0), "rot": (0, 0, 0, 1), "scale": (1, 1, 1)})
    t_meshes = template.get("meshes", []) if template else []
    node_i = t_meshes[0]["node"] if t_meshes else 0
    if node_i >= len(m["nodes"]):
        node_i = 0

    # Materials. With a template the template's own material table stays, index for index
    # (the game addresses materials by index, and the first one is the empty "EMFX Default"
    # placeholder real files carry); an imported texture replaces the layer of the material
    # that had one. Without a template: one material per OBJ material name.
    mat_index = {}
    if template and template.get("materials"):
        m["materials"] = [{"name": mat.get("name", ""),
                           "layers": ([texture_stem] if (texture_stem and mat.get("layers")) else list(mat.get("layers", [])))}
                          for mat in template["materials"]]
        t_subs = t_meshes[0].get("submeshes", []) if t_meshes else []
        default_mat = int(t_subs[0].get("material", 0)) if t_subs else 0
        if default_mat >= len(m["materials"]):
            default_mat = len(m["materials"]) - 1
        byname = {mat.get("name", "").lower(): i for i, mat in enumerate(template["materials"])}
        for mat in template["materials"]:
            for layer in mat.get("layers", []):
                byname.setdefault(str(layer).lower(), byname.get(mat.get("name", "").lower(), 0))
        for g in raw["groups"]:
            mname = (g.get("material") or "material").lower()
            if mname in mat_index:
                continue
            hit = byname.get(mname)
            if hit is None:  # "mat1_sf_c_deltaforce_upperbody" -> match by the part after the prefix
                for nm, i in byname.items():
                    if nm and (nm in mname or mname.endswith("_" + nm)):
                        hit = i
                        break
            mat_index[g.get("material") or "material"] = default_mat if hit is None else hit
    else:
        for g in raw["groups"]:
            mname = g.get("material") or "material"
            if mname in mat_index:
                continue
            tex = g.get("texture", "")
            stem = texture_stem if texture_stem is not None else (Path(tex).stem if tex else "")
            m["materials"].append({"name": mname, "layers": [stem] if stem else []})
            mat_index[mname] = len(m["materials"]) - 1

    # Combine groups that use the same material into submeshes of one mesh.
    subs = []
    original_count = 0
    orig_map = []
    for g in raw["groups"]:
        mname = g.get("material") or "material"
        verts = []
        for i, pos in enumerate(g["positions"]):
            verts.append({"original": 0, "pos": (pos[0] * invert_scale, pos[1] * invert_scale, pos[2] * invert_scale),
                          "normal": g["normals"][i], "uv": (g["uvs"][i][0], 1.0 - g["uvs"][i][1])})
        # original vertex ids: dedupe by position so a skin (one entry per original vertex) can be reused
        seen = {}
        for v in verts:
            key = (round(v["pos"][0], 4), round(v["pos"][1], 4), round(v["pos"][2], 4))
            if key not in seen:
                seen[key] = original_count
                orig_map.append(len(orig_map))
                original_count += 1
            v["original"] = seen[key]
        indices = []
        for f in g["faces"]:
            indices += [f[0], f[1], f[2]]
        subs.append({"material": mat_index[mname], "vertices": verts, "indices": indices})
    mesh = {"node": node_i, "original_vertices": max(1, original_count), "submeshes": subs}
    # Skin: the sidecar's weights win (matched by bind position); else reuse the template skin
    # when the mesh is the same shape; else the mesh stays rigid.
    if skin_table:
        from sfmodel import apply_skin_table
        for entry in skin_table:
            if isinstance(entry, dict) and apply_skin_table(mesh, entry):
                break
    if "skin" not in mesh and t_meshes and t_meshes[0].get("skin") and len(t_meshes[0]["skin"]) == mesh["original_vertices"]:
        mesh["skin"] = [list(x) for x in t_meshes[0]["skin"]]
    # Make original ids valid for the skin: they are sequential per unique position; cap to original_vertices.
    max_orig = max((v["original"] for s in subs for v in s["vertices"]), default=0)
    mesh["original_vertices"] = max(mesh["original_vertices"], max_orig + 1)
    if "skin" in mesh and len(mesh["skin"]) != mesh["original_vertices"]:
        del mesh["skin"]
    m["meshes"] = [mesh]
    return m
