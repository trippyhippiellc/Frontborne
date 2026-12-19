"""Second half of sfmodel.py: compare_models, summarize_model, the editable JSON form and
the skin sidecar helpers.  sfmodel.py imports this module at its end and re-exports every
name, so `import sfmodel` gives the whole API.  Python 3.12 standard library only.
"""
from __future__ import annotations

import json

from sfcore import *  # noqa: F401,F403
from sfmodel import bone_parents, clip_times  # noqa: F401


# ── Comparing two models (round-trip proof, edits check) ────────────────────────
def _close(a, b, tol):
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return a == b


def compare_models(a: dict, b: dict, tol: float = 1e-5) -> dict:
    """Compare two parsed models.  Returns {"same": bool, "diffs": [...], "summary": {...}}."""
    diffs = []

    def diff(where, msg):
        diffs.append(f"{where}: {msg}")

    # Bones / nodes
    na, nb = a.get("nodes", []), b.get("nodes", [])
    if len(na) != len(nb):
        diff("bones", f"{len(na)} vs {len(nb)} nodes")
    for i, (x, y) in enumerate(zip(na, nb)):
        for f in ("name", "parent"):
            if (x.get(f) or "") != (y.get(f) or ""):
                diff(f"bone[{i}]", f"{f} {x.get(f)!r} vs {y.get(f)!r}")
        for f in ("pos", "rot", "scale"):
            if not _close(x.get(f, ()), y.get(f, ()), tol):
                diff(f"bone[{i}] {x.get('name')}", f"{f} {x.get(f)} vs {y.get(f)}")

    # Geometry, skin, materials
    ma, mb = a.get("meshes", []), b.get("meshes", [])
    if len(ma) != len(mb):
        diff("meshes", f"{len(ma)} vs {len(mb)}")
    verts_a = verts_b = tris_a = tris_b = 0
    for mi, (x, y) in enumerate(zip(ma, mb)):
        if x.get("node") != y.get("node"):
            diff(f"mesh[{mi}]", f"node {x.get('node')} vs {y.get('node')}")
        if x.get("original_vertices") != y.get("original_vertices"):
            diff(f"mesh[{mi}]", f"original_vertices {x.get('original_vertices')} vs {y.get('original_vertices')}")
        sa, sb = x.get("submeshes", []), y.get("submeshes", [])
        if len(sa) != len(sb):
            diff(f"mesh[{mi}]", f"{len(sa)} vs {len(sb)} submeshes")
        for si, (p, q) in enumerate(zip(sa, sb)):
            va, vb = p.get("vertices", []), q.get("vertices", [])
            ia, ib = p.get("indices", []), q.get("indices", [])
            verts_a += len(va)
            verts_b += len(vb)
            tris_a += len(ia) // 3
            tris_b += len(ib) // 3
            if p.get("material") != q.get("material"):
                diff(f"mesh[{mi}].sub[{si}]", f"material {p.get('material')} vs {q.get('material')}")
            if len(va) != len(vb):
                diff(f"mesh[{mi}].sub[{si}]", f"{len(va)} vs {len(vb)} vertices")
            if ia != ib:
                diff(f"mesh[{mi}].sub[{si}]", f"indices differ ({len(ia)} vs {len(ib)})")
            for vi, (u, v) in enumerate(zip(va, vb)):
                if u.get("original") != v.get("original"):
                    diff(f"mesh[{mi}].sub[{si}].v[{vi}]", f"original {u.get('original')} vs {v.get('original')}")
                    break
                if not (_close(u.get("pos", ()), v.get("pos", ()), tol) and _close(u.get("normal", ()), v.get("normal", ()), tol)
                        and _close(u.get("uv", ()), v.get("uv", ()), tol)):
                    diff(f"mesh[{mi}].sub[{si}].v[{vi}]", "position/normal/uv differ")
                    break
        ka, kb = x.get("skin") or [], y.get("skin") or []
        if len(ka) != len(kb):
            diff(f"mesh[{mi}].skin", f"{len(ka)} vs {len(kb)} original vertices")
        for vi, (p, q) in enumerate(zip(ka, kb)):
            pa = sorted((int(bn), round(float(w), 5)) for bn, w in p)
            qb = sorted((int(bn), round(float(w), 5)) for bn, w in q)
            if len(pa) != len(qb) or any(bn1 != bn2 or abs(w1 - w2) > 1e-4 for (bn1, w1), (bn2, w2) in zip(pa, qb)):
                diff(f"mesh[{mi}].skin[{vi}]", f"{p} vs {q}")
                break
    if a.get("materials", []) != b.get("materials", []):
        diff("materials", f"{a.get('materials')} vs {b.get('materials')}")

    # Motion clips
    ca, cb = a.get("motion", []), b.get("motion", [])
    if len(ca) != len(cb):
        diff("motion", f"{len(ca)} vs {len(cb)} parts")
    for pi, (x, y) in enumerate(zip(ca, cb)):
        if (x.get("name") or "") != (y.get("name") or ""):
            diff(f"motion[{pi}]", f"name {x.get('name')!r} vs {y.get('name')!r}")
        for f in ("pos", "rot", "scale"):
            if not _close(x.get(f, ()), y.get(f, ()), tol):
                diff(f"motion[{pi}] {x.get('name')}", f"{f} differs")
        for tk, vk in (("pos_times", "positions"), ("rot_times", "rotations")):
            ta, tb = x.get(tk, []), y.get(tk, [])
            va, vb = x.get(vk, []), y.get(vk, [])
            if len(ta) != len(tb) or len(va) != len(vb):
                diff(f"motion[{pi}] {x.get('name')}", f"{vk}: {len(va)}/{len(ta)} vs {len(vb)}/{len(tb)} keys")
                continue
            if not _close(tuple(ta), tuple(tb), tol):
                diff(f"motion[{pi}] {x.get('name')}", f"{tk} differ")
            for ki, (p, q) in enumerate(zip(va, vb)):
                if not _close(p, q, tol):
                    diff(f"motion[{pi}] {x.get('name')}", f"{vk}[{ki}] {p} vs {q}")
                    break
    return {
        "same": not diffs,
        "diffs": diffs,
        "summary": {"nodes": (len(na), len(nb)), "vertices": (verts_a, verts_b), "triangles": (tris_a, tris_b),
                    "materials": (len(a.get("materials", [])), len(b.get("materials", []))),
                    "motion_parts": (len(ca), len(cb)),
                    "motion_keys": (sum(len(p.get("positions", [])) + len(p.get("rotations", [])) for p in ca),
                                    sum(len(p.get("positions", [])) + len(p.get("rotations", [])) for p in cb))},
    }


# ── Human-readable summary ─────────────────────────────────────────────────────
def node_tree_lines(nodes) -> list[str]:
    """The skeleton as indented text, parents before children."""
    parents = bone_parents(nodes)
    children = {}
    for i, p in enumerate(parents):
        children.setdefault(p, []).append(i)
    lines = []

    def walk(i, depth, seen):
        if i in seen:
            return
        seen.add(i)
        n = nodes[i]
        pos = n.get("pos", (0, 0, 0))
        lines.append(f"{'  ' * depth}{n.get('name', '')}"
                     + (f"  [{n.get('parent')}]" if depth == 0 and n.get("parent") else "")
                     + f"  pos=({pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f})")
        for c in children.get(i, []):
            walk(c, depth + 1, seen)

    seen = set()
    for i in range(len(nodes)):
        if parents[i] < 0:
            walk(i, 0, seen)
    for i in range(len(nodes)):  # a loop would leave nodes unvisited
        if i not in seen:
            walk(i, 0, seen)
    return lines


def summarize_model(m: dict, name: str = "", verbose: bool = True) -> str:
    """A human-readable text summary: bones, counts, materials, animations."""
    s = model_stats(m)
    out = []
    out.append(f"== {name or '(model)'} ==")
    out.append(f"kind: {s['kind']}   nodes: {s['nodes']}   meshes: {s['meshes']}   submeshes: {s['submeshes']}   "
               f"materials: {s['materials']}")
    out.append(f"vertices: {s['vertices']}   triangles: {s['triangles']}   skinned: {s['skinned']}   "
               f"animation parts: {s['animations']}")
    if m.get("nodes"):
        out.append(f"bones ({len(m['nodes'])}):")
        out.extend("  " + ln for ln in node_tree_lines(m["nodes"]))
    for mi, mesh in enumerate(m.get("meshes", [])):
        node = m["nodes"][mesh["node"]]["name"] if mesh.get("node", 0) < len(m.get("nodes", [])) else f"node{mesh.get('node')}"
        skin = mesh.get("skin") or []
        infl = {}
        for x in skin:
            infl[len(x)] = infl.get(len(x), 0) + 1
        out.append(f"mesh {mi}: node={node!r} original_vertices={mesh.get('original_vertices')} "
                   f"submeshes={len(mesh.get('submeshes', []))} skin={'yes' if skin else 'no'}"
                   + (f" (influences per vertex: {dict(sorted(infl.items()))})" if skin else ""))
        for si, sub in enumerate(mesh.get("submeshes", [])):
            mat = m["materials"][sub["material"]] if sub.get("material", 0) < len(m.get("materials", [])) else None
            out.append(f"  submesh {si}: material={sub.get('material')}"
                       + (f" ({mat.get('name')})" if mat else "")
                       + f" vertices={len(sub.get('vertices', []))} triangles={len(sub.get('indices', [])) // 3}")
    if m.get("materials"):
        out.append("materials:")
        for i, mat in enumerate(m["materials"]):
            out.append(f"  [{i}] {mat.get('name', '')!r} layers={mat.get('layers', [])}")
    if m.get("motion"):
        times = clip_times(m)
        dur = times[-1]
        npos = sum(1 for p in m["motion"] if p.get("positions"))
        nrot = sum(1 for p in m["motion"] if p.get("rotations"))
        out.append(f"animation: {len(m['motion'])} parts, {npos} translation tracks, {nrot} rotation tracks, "
                   f"{len(times)} key times, duration {dur:.4f} s, {round(dur * 30) + 1} frames at 30 fps")
        if verbose:
            for p in m["motion"]:
                pt = p.get("pos_times", [])
                rt = p.get("rot_times", [])
                out.append(f"  part {p.get('name', '')!r}: pos_keys={len(p.get('positions', []))}"
                           + (f" ({min(pt):.3f}-{max(pt):.3f}s)" if pt else "")
                           + f" rot_keys={len(p.get('rotations', []))}"
                           + (f" ({min(rt):.3f}-{max(rt):.3f}s)" if rt else ""))
    return "\n".join(out)


# ── Editable JSON (export / rebuild) ────────────────────────────────────────────
def model_to_json(m: dict) -> dict:
    """Parsed model -> plain JSON (tuples become lists; everything kept)."""
    doc = {"format": "frontborne-model/1", "kind": m.get("kind", "LMA")}
    for k in ("nodes", "materials", "meshes", "motion"):
        doc[k] = json.loads(json.dumps(m.get(k, [])))
    return doc


def model_from_json(doc: dict) -> dict:
    """JSON -> parsed model for write_model; validates the numbers the writer needs."""
    if not isinstance(doc, dict):
        raise FormatError("model JSON must be an object")
    kind = str(doc.get("kind", "LMA")).upper()
    if kind not in ("LMA", "FXA", "FXM"):
        raise FormatError(f"kind must be LMA, FXA or FXM (got {kind!r})")

    def vec(v, n, where):
        if not isinstance(v, (list, tuple)) or len(v) < n:
            raise FormatError(f"{where}: expected {n} numbers")
        try:
            return tuple(float(x) for x in v[:n])
        except (TypeError, ValueError):
            raise FormatError(f"{where}: not numbers")

    m = new_model(kind)
    for i, n in enumerate(doc.get("nodes", [])):
        m["nodes"].append({"name": str(n.get("name", "")), "parent": str(n.get("parent", "")),
                           "pos": vec(n.get("pos", (0, 0, 0)), 3, f"node[{i}].pos"),
                           "rot": vec(n.get("rot", (0, 0, 0, 1)), 4, f"node[{i}].rot"),
                           "scale": vec(n.get("scale", (1, 1, 1)), 3, f"node[{i}].scale")})
    for mat in doc.get("materials", []):
        # keep empty layer names: some shipped FXA files carry one
        m["materials"].append({"name": str(mat.get("name", "material")), "layers": [str(x) if x is not None else "" for x in mat.get("layers", [])]})
    for mi, mesh in enumerate(doc.get("meshes", [])):
        out = {"node": int(mesh.get("node", 0)), "original_vertices": int(mesh.get("original_vertices", 0)), "submeshes": []}
        if "unknown" in mesh:
            out["unknown"] = int(mesh["unknown"])
        if "uv_sets" in mesh:
            out["uv_sets"] = int(mesh["uv_sets"])
        for si, sub in enumerate(mesh.get("submeshes", [])):
            s = {"material": int(sub.get("material", 0)), "vertices": [], "indices": [int(x) for x in sub.get("indices", [])]}
            for vi, v in enumerate(sub.get("vertices", [])):
                s["vertices"].append({"original": int(v.get("original", vi)),
                                      "pos": vec(v.get("pos", (0, 0, 0)), 3, f"mesh[{mi}].sub[{si}].v[{vi}].pos"),
                                      "normal": vec(v.get("normal", (0, 1, 0)), 3, f"mesh[{mi}].sub[{si}].v[{vi}].normal"),
                                      "uv": vec(v.get("uv", (0, 0)), 2, f"mesh[{mi}].sub[{si}].v[{vi}].uv")})
            out["submeshes"].append(s)
        skin = mesh.get("skin")
        if skin is not None:
            out["skin"] = [[[int(b), float(w)] for b, w in infl] for infl in skin]
        m["meshes"].append(out)
    for pi, part in enumerate(doc.get("motion", [])):
        p = {"name": str(part.get("name", "")),
             "pos": vec(part.get("pos", (0, 0, 0)), 3, f"motion[{pi}].pos"),
             "rot": vec(part.get("rot", (0, 0, 0, 1)), 4, f"motion[{pi}].rot"),
             "scale": vec(part.get("scale", (1, 1, 1)), 3, f"motion[{pi}].scale"),
             "pos_times": [float(x) for x in part.get("pos_times", [])],
             "positions": [vec(v, 3, f"motion[{pi}].positions") for v in part.get("positions", [])],
             "rot_times": [float(x) for x in part.get("rot_times", [])],
             "rotations": [vec(v, 4, f"motion[{pi}].rotations") for v in part.get("rotations", [])]}
        if len(p["positions"]) != len(p["pos_times"]) and p["positions"]:
            raise FormatError(f"motion[{pi}] {p['name']!r}: {len(p['positions'])} positions but {len(p['pos_times'])} pos_times")
        if len(p["rotations"]) != len(p["rot_times"]) and p["rotations"]:
            raise FormatError(f"motion[{pi}] {p['name']!r}: {len(p['rotations'])} rotations but {len(p['rot_times'])} rot_times")
        m["motion"].append(p)
    return m


# ── Skin through the OBJ + sidecar round trip ───────────────────────────────────
def skin_sidecar(model: dict) -> list[dict]:
    """The skin of every skinned mesh in a form a JSON sidecar can carry.

    One entry per mesh: the original-vertex bind positions (native model units) and each
    original vertex's bone influences, with bones named as well as numbered.
    """
    out = []
    nodes = model.get("nodes", [])
    for mi, mesh in enumerate(model.get("meshes", [])):
        skin = mesh.get("skin") or []
        if not skin:
            continue
        bind = [None] * len(skin)
        for sub in mesh.get("submeshes", []):
            for v in sub.get("vertices", []):
                o = v.get("original", 0)
                if 0 <= o < len(skin) and bind[o] is None:
                    bind[o] = [round(float(c), 6) for c in v["pos"]]
        weights = []
        for infl in skin:
            weights.append([[int(b), round(float(w), 6),
                             (nodes[b].get("name", "") if 0 <= b < len(nodes) else "")] for b, w in infl])
        out.append({"mesh": mi, "node": nodes[mesh["node"]]["name"] if mesh.get("node", 0) < len(nodes) else "",
                    "original_vertices": len(skin), "bind": bind, "weights": weights})
    return out


def apply_skin_table(mesh: dict, entry: dict, tol: float = 0.02) -> int:
    """Give an imported mesh the skin from a sidecar entry by matching bind positions.

    The imported vertices already carry `original` ids (raw_to_lma numbers the unique
    positions); each id is matched to the nearest original bind position of the sidecar.
    Returns the number of original vertices that got weights (0 when nothing matched).
    """
    binds = entry.get("bind") or []
    weights = entry.get("weights") or []
    if not binds or len(binds) != len(weights):
        return 0
    pos_of = {}
    for sub in mesh.get("submeshes", []):
        for v in sub.get("vertices", []):
            o = v.get("original", 0)
            if o not in pos_of:
                pos_of[o] = v["pos"]
    skin = [None] * max(1, mesh.get("original_vertices", 0))
    matched = 0
    for o, p in pos_of.items():
        if o >= len(skin):
            continue
        best, best_d = None, None
        for k, b in enumerate(binds):
            if b is None:
                continue
            d = (p[0] - b[0]) ** 2 + (p[1] - b[1]) ** 2 + (p[2] - b[2]) ** 2
            if best_d is None or d < best_d:
                best, best_d = k, d
            if d == 0.0:
                break
        if best is not None and best_d <= tol * tol:
            skin[o] = [[int(b), float(w)] for b, w, _name in weights[best]]
            matched += 1
    if matched == 0:
        return 0
    # Every original vertex needs an influence list (the loader rejects an empty one): unmatched
    # ones borrow their nearest matched neighbour.
    filled = [s for s in skin if s]
    for o in range(len(skin)):
        if not skin[o]:
            p = pos_of.get(o)
            if p is None:
                continue
            best, best_d = None, None
            for k, s in enumerate(skin):
                q = pos_of.get(k)
                if not s or q is None:
                    continue
                d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                if best_d is None or d < best_d:
                    best, best_d = s, d
            skin[o] = [list(x) for x in best] if best else [list(x) for x in filled[0]]
    mesh["skin"] = skin
    return matched
