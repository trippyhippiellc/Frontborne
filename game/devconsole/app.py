#!/usr/bin/env python3
"""Frontborne Dev Console: local web tool to browse, export, import, label and place assets.

  py -3 game\\devconsole\\app.py                 start and open the browser
  py -3 game\\devconsole\\app.py --data PATH     start with a data folder
  py -3 game\\devconsole\\app.py --port 8790 --no-browser

Python 3.12 standard library only (http.server). The page it serves is one inline
HTML file: dark gunmetal and orange, no CDN, no external library, no internet.
The page lives in ui.py (INDEX_HTML); the asset engine is sfexport.py and its modules.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME_ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import sfexport as sx  # noqa: E402

DEFAULT_PORT = 8790


# ── Console state ───────────────────────────────────────────────────────────────
class Console:
    def __init__(self, data_dir: str = "", out_dir: str = "", registry: str = "", layer: str = "", port: int = DEFAULT_PORT, inbox: str = ""):
        self.data_dir = data_dir or self._default_data()
        self.out_dir = out_dir or str(GAME_ROOT / "devconsole_export")
        self.registry_path = registry or str(sx.default_registry_path(GAME_ROOT))
        self.layer_dir = layer or str(sx.default_layer_dir(GAME_ROOT))
        self.inbox_dir = inbox or str(GAME_ROOT / "devconsole_import")
        self.port = port
        self._index: sx.DataIndex | None = None
        self._index_dir = ""
        self._inbox_seq = 0
        self._lock = threading.Lock()
        self.jobs: dict[str, dict] = {}
        self._job_seq = 0

    @staticmethod
    def _default_data() -> str:
        candidates = [
            GAME_ROOT / "bin" / "data",
            GAME_ROOT.parent / "play-soldier-front" / "data",
            GAME_ROOT.parent.parent / "play-soldier-front" / "data",
            Path(os.environ.get("FRONTBORNE_DATA", "")) if os.environ.get("FRONTBORNE_DATA") else Path(""),
        ]
        for c in candidates:
            if str(c) and sx.find_data_dir(c) is not None:
                return str(sx.find_data_dir(c))
        return str(GAME_ROOT / "bin" / "data")

    # data index (cached per folder)
    def index(self) -> sx.DataIndex | None:
        if not self.data_dir:
            return None
        d = os.path.abspath(self.data_dir)
        try:
            if self._index is not None and self._index_dir == d:
                return self._index
            idx = sx.DataIndex(d)
            self._index, self._index_dir = idx, d
            return idx
        except Exception:
            return None

    def status(self) -> dict:
        idx = self.index()
        reg = sx.load_registry(self.registry_path)
        return {
            "console": sx.VERSION, "game_root": str(GAME_ROOT),
            "data_dir": self.data_dir, "data_dir_resolved": str(idx.root) if idx else None,
            "data_ok": idx is not None, "entries": len(idx.entries) if idx else 0,
            "out_dir": self.out_dir, "registry_path": self.registry_path,
            "layer_dir": self.layer_dir, "inbox_dir": self.inbox_dir,
            "behaviours": list(sx.PROP_BEHAVIOURS),
            "layer_archives": sorted(str(p.relative_to(self.layer_dir)) for p in Path(self.layer_dir).rglob("*")) if Path(self.layer_dir).is_dir() else [],
            "registry_counts": {k: len(reg.get(k, [])) for k in ("weapons", "characters", "props", "items", "textures", "sounds", "assets")},
        }

    # jobs
    def start_job(self, kind: str, total: int, fn) -> str:
        with self._lock:
            self._job_seq += 1
            jid = f"{int(time.time())}-{self._job_seq}"
            job = {"id": jid, "kind": kind, "state": "running", "total": total, "done": 0, "ok": 0, "failed": 0,
                   "current": "", "errors": [], "results": [], "started": time.time(), "finished": None, "summary": ""}
            self.jobs[jid] = job

        def run():
            try:
                fn(job)
                job["state"] = "done"
            except Exception as exc:
                job["errors"].append({"item": "(job)", "error": str(exc)})
                job["failed"] += 1
                job["state"] = "failed"
            job["finished"] = time.time()

        threading.Thread(target=run, daemon=True).start()
        return jid

    def job(self, jid: str) -> dict | None:
        return self.jobs.get(jid)


CONSOLE: Console | None = None


def job_step(job: dict, label: str, fn):
    job["current"] = label
    try:
        res = fn()
        job["ok"] += 1
        job["results"].append({"item": label, "ok": True, "back": res if isinstance(res, (str, int, float)) else None})
        return res
    except Exception as exc:
        job["failed"] += 1
        job["errors"].append({"item": label, "error": str(exc)})
        return None
    finally:
        job["done"] += 1


# ── API handlers ────────────────────────────────────────────────────────────────
def api_config(c: Console, body: dict) -> dict:
    for key, attr in (("data_dir", "data_dir"), ("out_dir", "out_dir"), ("registry_path", "registry_path"), ("layer_dir", "layer_dir")):
        if key in body and isinstance(body[key], str):
            setattr(c, attr, body[key])
    if "data_dir" in body:
        c._index = None
        c._index_dir = ""
    return c.status()


def api_browse(c: Console, query: dict) -> dict:
    idx = c.index()
    if idx is None:
        return {"error": f"No Soldier Front data folder at {c.data_dir}. Pick the data folder (area/ and lobby/ inside it).", "rows": []}
    kind = query.get("kind", ["all"])[0]
    text = query.get("q", [""])[0]
    rows = idx.browse(kind=kind, text=text)
    counts: dict[str, int] = {}
    for r in idx.entries:
        k = idx.entry_kind(r["pack"], r["key"])
        counts[k] = counts.get(k, 0) + 1
    return {"rows": rows[:2500], "total": len(rows), "counts": counts, "data_dir": str(idx.root)}


def api_templates(c: Console) -> dict:
    idx = c.index()
    if idx is None:
        return {"weapons": [], "characters": [], "forces": sx.forces_table()}
    ws = [{"id": s["id"], "folder": s["folder"], "gun": s["gun"], "clips": len(s["clips"]), "has_config": bool(s["config"])}
          for s in sx.weapon_sets(idx)]
    fs = [{"id": f["id"], "folder": f["folder"], "pieces": [p["name"] for p in f["pieces"]], "bone": f["bone"]}
          for f in sx.force_sets(idx)]
    return {"weapons": ws, "characters": fs, "forces": sx.forces_table()}


def api_export(c: Console, body: dict) -> dict:
    idx = c.index()
    if idx is None:
        return {"error": "No data folder open."}
    keys = [str(k) for k in body.get("keys", []) if k]
    if not keys:
        return {"error": "Nothing selected."}
    out_dir = str(body.get("out") or c.out_dir)
    scale = body.get("scale")
    scale = float(scale) if scale not in (None, "", 0) else None
    gltf = bool(body.get("gltf", True))

    def work(job):
        for key in keys:
            job_step(job, key, lambda key=key: (lambda o: o.get("obj") or o.get("file"))(sx.export_asset(idx, key, out_dir, scale=scale, gltf=gltf)["output"]))
        job["summary"] = f"{job['ok']} exported, {job['failed']} failed -> {out_dir}"

    jid = c.start_job("export", len(keys), work)
    return {"job": jid}


def api_import(c: Console, body: dict) -> dict:
    kind = str(body.get("kind", "")).lower()
    reg = sx.load_registry(c.registry_path)
    layer = c.layer_dir
    idx = c.index()

    def finish_entry(message: str):
        sx.save_registry(c.registry_path, reg)
        return {"message": message, "registry_counts": {k: len(reg.get(k, [])) for k in ("weapons", "characters", "props", "items", "textures", "sounds", "assets")}}

    if kind == "weapon":
        if idx is None:
            return {"error": "No data folder open (needed to read the template weapon)."}
        keys = [str(k) for k in body.get("keys", [])]
        mesh = body.get("mesh") or ""
        name = (body.get("name") or "").strip()
        template = body.get("template") or ""
        if not name or not mesh or not template:
            return {"error": "Weapon import needs name, template weapon and a mesh file."}
        textures = [str(t) for t in body.get("textures", []) if str(t).strip()]

        def work(job):
            job_step(job, f"weapon {name}", lambda: sx.import_weapon(idx, reg, layer, name, template, mesh, textures,
                                                                     replace_code=body.get("replace", ""),
                                                                     display_name=body.get("display", ""),
                                                                     stats=body.get("stats") or {}, sounds=body.get("sounds") or {})["code"])
            sx.save_registry(c.registry_path, reg)
            job["summary"] = f"Imported weapon {name} -> {c.registry_path}"
        if keys:  # batch: one import per (name#N, mesh)
            pass
        jid = c.start_job("import", 1, work)
        return {"job": jid}
    if kind == "character":
        if idx is None:
            return {"error": "No data folder open (needed to read the template character)."}
        mesh = body.get("mesh") or ""
        name = (body.get("name") or "").strip()
        template = body.get("template") or ""
        piece = body.get("piece") or ""
        if not name or not mesh or not template or not piece:
            return {"error": "Character import needs name, template character, piece and a mesh file."}
        textures = [str(t) for t in body.get("textures", []) if str(t).strip()]

        def work(job):
            job_step(job, f"character {name}", lambda: sx.import_character(idx, reg, layer, name, template, mesh, piece, textures,
                                                                           display_name=body.get("display", ""),
                                                                           stats=body.get("stats") or {})["code"])
            sx.save_registry(c.registry_path, reg)
            job["summary"] = f"Imported character {name} -> {c.registry_path}"
        return {"job": c.start_job("import", 1, work)}
    if kind == "prop":
        mesh = body.get("mesh") or ""
        name = (body.get("name") or "").strip()
        if not name or not mesh:
            return {"error": "Prop import needs name and a mesh file."}
        textures = [str(t) for t in body.get("textures", []) if str(t).strip()]
        placement = {k: body.get(k) for k in ("map", "x", "y", "z", "yaw", "scale") if k in body}

        def work(job):
            job_step(job, f"prop {name}", lambda: sx.import_prop(idx, reg, layer, name, mesh, textures, placement,
                                                                 label=body.get("label", ""), behaviour=body.get("behaviour", "static"))["id"])
            sx.save_registry(c.registry_path, reg)
            job["summary"] = f"Imported prop {name} (in the map: {placement.get('map') or 'unplaced'})"
        return {"job": c.start_job("import", 1, work)}
    if kind == "texture":
        src = body.get("file") or ""
        name = (body.get("name") or Path(src).stem or "").strip()
        pack = body.get("pack") or "weapon"
        if not src:
            return {"error": "Texture import needs a file path."}
        try:
            info = sx.import_texture_into(src, name, layer, pack, body.get("folder") or "")
            sx.upsert_registry_list(reg, "textures", {"name": name, "file": info["key"], "pack": pack, "source": src,
                                                      "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, "name")
            sx.upsert_registry_list(reg, "assets", {"name": name, "type": "texture", "slot": {"texture": name, "pack": pack},
                                                    "source": {"file": src, "layer_key": info["key"]},
                                                    "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, "name")
            return finish_entry(f"Texture {name} -> {info['key']}")
        except Exception as exc:
            return {"error": str(exc)}
    if kind == "sound":
        src = body.get("file") or ""
        name = (body.get("name") or Path(src).stem or "").strip()
        if not src:
            return {"error": "Sound import needs a file path."}
        try:
            entry = sx.import_sound(reg, layer, name, src, body.get("display", ""), body.get("slot") or {})
            return finish_entry(f"Sound {name} -> {entry['output']['file']}")
        except Exception as exc:
            return {"error": str(exc)}
    if kind == "item":
        name = (body.get("name") or "").strip()
        if not name:
            return {"error": "Item needs a name."}
        e = sx.import_item(reg, name, body.get("display", ""), body.get("slot") or {}, body.get("stats") or {}, body.get("sounds") or {})
        return finish_entry(f"Item {e['name']} registered")
    return {"error": f"Unknown import kind {kind!r}"}


MESH_EXTS = (".obj", ".gltf", ".glb")
TEX_EXTS = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".dds")


def _collect_upload(c: Console, files: list[tuple[str, bytes]]) -> dict:
    """Save dropped files into the inbox folder; unzip .zip archives; list mesh/texture candidates."""
    with c._lock:
        c._inbox_seq += 1
        seq = c._inbox_seq
    dest = Path(c.inbox_dir) / f"drop-{int(time.time())}-{seq}"
    dest.mkdir(parents=True, exist_ok=True)
    saved = 0
    for name, blob in files:
        rel = sx.sanitise_path(name)
        if not rel:
            continue
        target = (dest / rel).resolve()
        try:
            target.relative_to(dest.resolve())
        except ValueError:
            continue
        if target.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(__import__("io").BytesIO(blob)) as zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        sub = sx.sanitise_path(info.filename)
                        if not sub:
                            continue
                        out = (dest / sub).resolve()
                        try:
                            out.relative_to(dest.resolve())
                        except ValueError:
                            continue
                        out.parent.mkdir(parents=True, exist_ok=True)
                        out.write_bytes(zf.read(info))
                        saved += 1
            except zipfile.BadZipFile as exc:
                return {"error": f"{name}: not a valid zip ({exc})"}
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            saved += 1
    meshes, textures, others = [], [], []
    for p in sorted(dest.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(dest)).replace("\\", "/")
        ext = p.suffix.lower()
        if ext in MESH_EXTS:
            meshes.append(rel)
        elif ext in TEX_EXTS:
            textures.append(rel)
        else:
            others.append(rel)
    return {"dir": str(dest), "saved": saved, "meshes": meshes, "textures": textures, "others": others[:200]}


def api_import_batch(c: Console, body: dict) -> dict:
    """Batch import: every mesh in a folder (or the upload inbox) becomes one asset of `kind`."""
    kind = str(body.get("kind", "weapon")).lower()
    folder = str(body.get("dir") or body.get("folder") or "").strip()
    if not folder or not Path(folder).is_dir():
        return {"error": "Batch import needs a folder with .obj / .gltf / .glb files."}
    root = Path(folder)
    meshes = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in MESH_EXTS)
    if not meshes:
        return {"error": f"No .obj / .gltf / .glb files in {folder}."}
    if kind in ("weapon", "character") and c.index() is None:
        return {"error": "No data folder open (needed to read the template)."}
    reg = sx.load_registry(c.registry_path)
    layer = c.layer_dir
    idx = c.index()
    template = body.get("template") or ""
    piece = body.get("piece") or ""
    prefix = sx.sanitise((body.get("prefix") or "")).lower()
    textures = [str(t) for t in body.get("textures", []) if str(t).strip()]
    stats = body.get("stats") or {}
    sounds = body.get("sounds") or {}

    def work(job):
        def one(mesh: Path):
            stem = sx.sanitise(mesh.stem).lower()
            name = sx.sanitise((prefix + stem) if prefix else stem).lower()
            tex = [t for t in textures]
            if not tex:
                for cand in sorted(mesh.parent.iterdir()):
                    if cand.is_file() and cand.suffix.lower() in TEX_EXTS and cand.stem.lower().startswith(mesh.stem.lower()):
                        tex = [str(cand)]
                        break
            if kind == "weapon":
                tmpl = template or body.get("template_for", "")
                return sx.import_weapon(idx, reg, layer, name, tmpl, mesh, tex, replace_code=body.get("replace", ""),
                                        display_name=stem, stats=stats, sounds=sounds)["code"]
            if kind == "character":
                return sx.import_character(idx, reg, layer, name, template, mesh, piece, tex, display_name=stem, stats=stats)["code"]
            if kind == "prop":
                placement = {k: body.get(k) for k in ("map", "x", "y", "z", "yaw", "scale") if k in body}
                return sx.import_prop(idx, reg, layer, name, mesh, tex, placement, label=body.get("label", "") or stem,
                                      behaviour=body.get("behaviour", "static"))["id"]
            raise sx.FormatError(f"batch kind {kind!r} is not supported")
        for mesh in meshes:
            job_step(job, str(mesh.relative_to(root)).replace("\\", "/"), lambda m=mesh: one(m))
        sx.save_registry(c.registry_path, reg)
        job["summary"] = f"Imported {job['ok']} of {len(meshes)} {kind}(s) -> {c.registry_path}"

    jid = c.start_job("import-batch", len(meshes), work)
    return {"job": jid}


def api_registry(c: Console, body: dict | None) -> dict:
    if body is not None:
        try:
            problems = sx.validate_registry(body, c.layer_dir)
            sx.save_registry(c.registry_path, body)
            return {"saved": True, "registry_counts": {k: len(body.get(k, [])) for k in ("weapons", "characters", "props", "items", "textures", "sounds", "assets")},
                    "validation": problems}
        except Exception as exc:
            return {"error": str(exc)}
    return {"registry": sx.load_registry(c.registry_path), "path": c.registry_path}


def api_validate(c: Console) -> dict:
    """Check the saved registry against the dev layer: missing models, bad references, duplicate ids."""
    try:
        reg = sx.load_registry(c.registry_path)
    except Exception as exc:
        return {"ok": False, "errors": [str(exc)], "warnings": [], "counts": {}}
    out = sx.validate_registry(reg, c.layer_dir)
    out["registry_path"] = c.registry_path
    out["layer_dir"] = c.layer_dir
    return out


def api_prop(c: Console, body: dict) -> dict:
    reg = sx.load_registry(c.registry_path)
    props = reg.setdefault("props", [])
    action = body.get("action", "upsert")
    pid = body.get("id") or ""
    if action == "delete":
        reg["props"] = [p for p in props if p.get("id") != pid]
    else:
        entry = {k: body.get(k) for k in ("id", "name", "label", "model", "behaviour", "weapon", "map")}
        if entry.get("model"):
            entry["model"] = str(entry["model"]).replace("\\", "/").lstrip("/").lower()
            for ext in (".lma", ".fxa"):
                if entry["model"].endswith(ext):
                    entry["model"] = entry["model"][:-len(ext)]
        if entry.get("behaviour") not in sx.PROP_BEHAVIOURS:
            entry["behaviour"] = "static"
        for k in ("x", "y", "z", "yaw", "scale"):
            try:
                entry[k] = float(body.get(k, 0) or 0)
            except (TypeError, ValueError):
                entry[k] = 0.0
        entry.setdefault("type", "prop")
        entry["behaviour"] = entry.get("behaviour") or "static"
        if not pid:
            entry["id"] = "prop_" + sx.sanitise((entry.get("name") or entry.get("label") or f"p{len(props)}")).lower()
            entry["name"] = entry.get("name") or entry["id"]
            pid = entry["id"]
        entry["id"] = pid
        entry["name"] = entry.get("name") or pid
        found = False
        for i, p in enumerate(props):
            if p.get("id") == pid:
                props[i] = {**p, **{k: v for k, v in entry.items() if v is not None}}
                found = True
                break
        if not found:
            props.append(entry)
    sx.save_registry(c.registry_path, reg)
    return {"props": reg["props"], "saved": True}


def api_fs(query: dict) -> dict:
    """Tiny folder browser for picking a data folder / mesh / texture on this PC."""
    raw = query.get("path", [""])[0]
    p = Path(raw) if raw else Path.home()
    try:
        p = p.expanduser().resolve()
        if p.is_file():
            p = p.parent
        if not p.is_dir():
            p = p.parent if p.parent.is_dir() else Path.home()
        dirs = []
        files = []
        for child in sorted(p.iterdir(), key=lambda c: c.name.lower()):
            try:
                if child.is_dir():
                    dirs.append(child.name)
                elif len(files) < 400:
                    files.append(child.name)
            except OSError:
                continue
        return {"path": str(p), "parent": str(p.parent), "dirs": dirs[:300], "files": files,
                "is_data": sx.find_data_dir(p) is not None}
    except Exception as exc:
        return {"error": str(exc), "path": raw, "parent": "", "dirs": [], "files": []}


# ── HTTP layer ──────────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    server_version = "FrontborneDevConsole/" + sx.VERSION

    def log_message(self, fmt, *args):  # quiet the request log on the console window
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
            if n <= 0:
                return {}
            raw = self.rfile.read(min(n, 64 << 20))
            val = json.loads(raw.decode("utf-8"))
            return val if isinstance(val, dict) else {}
        except Exception:
            return {}

    def do_PUT(self):
        # Raw file upload for drag-and-drop import: PUT /api/upload?name=<relative path>, body = bytes.
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/upload":
            return self._json({"error": f"not found: {parsed.path}"}, 404)
        try:
            query = urllib.parse.parse_qs(parsed.query)
            name = (query.get("name") or ["upload.bin"])[0]
            n = int(self.headers.get("Content-Length", "0") or 0)
            if n <= 0 or n > (64 << 20):
                return self._json({"error": "empty or too large upload (64 MB max)"}, 400)
            raw = self.rfile.read(n)
            return self._json(_collect_upload(CONSOLE, [(name, raw)]))
        except Exception as exc:
            return self._json({"error": str(exc), "trace": traceback.format_exc(limit=4)}, 500)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        c = CONSOLE
        try:
            if route in ("/", "/index.html"):
                return self._send(200, INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
            if route == "/favicon.ico":
                return self._send(204, b"", "image/x-icon")
            if route == "/api/status":
                return self._json(c.status())
            if route == "/api/browse":
                return self._json(api_browse(c, query))
            if route == "/api/templates":
                return self._json(api_templates(c))
            if route == "/api/job":
                job = c.job((query.get("id") or [""])[0])
                return self._json(job or {"error": "no such job"})
            if route == "/api/jobs":
                return self._json({"jobs": sorted(c.jobs.values(), key=lambda j: j["started"], reverse=True)[:20]})
            if route == "/api/registry":
                return self._json(api_registry(c, None))
            if route == "/api/validate":
                return self._json(api_validate(c))
            if route == "/api/fs":
                return self._json(api_fs(query))
            return self._json({"error": f"not found: {route}"}, 404)
        except Exception as exc:
            return self._json({"error": str(exc), "trace": traceback.format_exc(limit=4)}, 500)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        body = self._body()
        c = CONSOLE
        try:
            if route == "/api/config":
                return self._json(api_config(c, body))
            if route == "/api/export":
                return self._json(api_export(c, body))
            if route == "/api/import":
                return self._json(api_import(c, body))
            if route == "/api/import_batch":
                return self._json(api_import_batch(c, body))
            if route == "/api/registry":
                return self._json(api_registry(c, body))
            if route == "/api/prop":
                return self._json(api_prop(c, body))
            return self._json({"error": f"not found: {route}"}, 404)
        except Exception as exc:
            return self._json({"error": str(exc), "trace": traceback.format_exc(limit=4)}, 500)


# ── The page: one inline HTML file, gunmetal + orange ───────────────────────────
from ui import INDEX_HTML  # noqa: E402


def main(argv=None) -> int:
    global CONSOLE
    ap = argparse.ArgumentParser(description="Frontborne Dev Console (local web tool)")
    ap.add_argument("--data", default="", help="Soldier Front data folder (default: game\\bin\\data or ..\\play-soldier-front\\data)")
    ap.add_argument("--out", default="", help="default export folder")
    ap.add_argument("--registry", default="", help="registry JSON path (default: game\\bin\\dev_registry.json)")
    ap.add_argument("--layer", default="", help="dev layer folder (default: game\\bin\\devdata)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    console = Console(args.data, args.out, args.registry, args.layer, args.port)
    CONSOLE = console
    server = None
    last_exc = None
    for port in range(args.port, args.port + 12):
        try:
            console.port = port
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError as exc:
            last_exc = exc
    if server is None:
        print(f"Could not bind a local port: {last_exc}", file=sys.stderr)
        return 1
    url = "http://127.0.0.1/" if console.port == 80 else f"http://127.0.0.1:{console.port}/"
    print(f"Frontborne Dev Console {sx.VERSION}")
    print(f"  game root : {GAME_ROOT}")
    print(f"  data      : {console.data_dir}")
    print(f"  registry  : {console.registry_path}")
    print(f"  layer     : {console.layer_dir}")
    print(f"  open      : {url}")
    print("Ctrl+C stops the console.")
    sys.stdout.flush()
    # Serve in a thread so the browser is only opened after the port answers.
    serving = threading.Thread(target=server.serve_forever, name="devconsole-http", daemon=True)
    serving.start()
    ready = False
    for _ in range(100):
        try:
            with urllib.request.urlopen(url + "api/status", timeout=1.0) as r:
                if r.status == 200:
                    ready = True
                    break
        except Exception:
            time.sleep(0.05)
    if ready:
        print("Server is ready.", flush=True)
    else:
        print("Warning: the server did not answer its own health check.", file=sys.stderr, flush=True)
    if not args.no_browser and ready:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        while serving.is_alive():
            serving.join(timeout=0.5)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
