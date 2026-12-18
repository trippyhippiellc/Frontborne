from sfcore import *  # noqa: F401,F403

def find_data_dir(path) -> Path | None:
    """Accept a data folder, game/bin, the game root or play-soldier-front."""
    p = Path(path)
    candidates = [p, p / "data", p / "bin" / "data", p.parent / "data", p.parent.parent / "data", p.parent / "play-soldier-front" / "data"]
    for c in candidates:
        try:
            if (c / "area").is_dir() and (c / "lobby").is_dir():
                return c.resolve()
        except OSError:
            pass
    return None


class DataIndex:
    """Lazy index of every archive under a Soldier Front data folder."""

    def __init__(self, data_dir):
        found = find_data_dir(data_dir)
        if found is None:
            raise FormatError(f"{data_dir}: not a Soldier Front data folder (needs area/ and lobby/)")
        self.root: Path = found
        self.entries: list[dict] = []
        self.by_pack: dict[str, list[dict]] = {}
        self._payload_cache: dict[tuple[str, str], bytes] = {}
        self._scan()

    def _scan(self):
        order = {name: i for i, name in enumerate(PACK_FOLDERS)}
        for pack_dir in sorted((d for d in self.root.iterdir() if d.is_dir() and d.name.lower() in order), key=lambda d: order[d.name.lower()]):
            pack = pack_dir.name.lower()
            files = [f for f in pack_dir.iterdir() if f.is_file() and f.suffix.lower() in ARCHIVE_EXTS]
            files.sort(key=lambda f: (int(re.sub(r"\D", "", f.stem) or 0), f.suffix.lower(), f.name.lower()))
            best: dict[str, dict] = {}
            for f in files:
                try:
                    entries, _base, _xor, _data = read_archive_index(f)
                except (FormatError, OSError):
                    continue
                for e in entries:
                    if not e.key:
                        continue
                    best[e.key] = {"pack": pack, "key": e.key, "name": e.name, "archive": str(f), "offset": e.offset,
                                   "size": e.size, "_entry": e}
            rows = sorted(best.values(), key=lambda r: r["key"])
            self.by_pack[pack] = rows
            self.entries += rows
        self._map = {r["key"]: r for r in self.entries}

    def find(self, key: str):
        return self._map.get(norm_key(key))

    def read_key(self, key: str) -> bytes | None:
        row = self.find(key)
        if not row:
            return None
        cache_key = (row["archive"], row["key"], row["offset"], row["size"])
        if cache_key not in self._payload_cache:
            arch = Path(row["archive"])
            entry = ArchiveEntry(row["name"], row["offset"], row["size"])
            try:
                self._payload_cache[cache_key] = read_archive_entry(arch, entry)
            except (FormatError, OSError):
                return None
        return self._payload_cache[cache_key]

    @staticmethod
    def entry_kind(pack: str, key: str) -> str:
        ext = ext_of(key)
        if ext == ".map":
            return "map"
        if ext in IMAGE_EXTS:
            return "texture"
        if ext in SOUND_EXTS:
            return "sound"
        if ext in MODEL_EXTS:
            if pack == "weapon" or "/bhw/" in "/" + key:
                leaf = leaf_of(key)
                if leaf.startswith("sf_a_m_") or leaf.startswith("sf_m_") or ext == ".fxm":
                    return "animation"
                return "weapon_model"
            if leaf_of(key).endswith("_bone" + ext):
                return "animation"
            return "soldier_model"
        if ext in (".txt", ".sfc", ".sfm", ".kst", ".ini", ".xml"):
            return "data"
        return "other"

    def browse(self, kind: str = "all", text: str = "", limit: int = 4000) -> list[dict]:
        q = text.strip().lower()
        out = []
        for r in self.entries:
            k = self.entry_kind(r["pack"], r["key"])
            if kind not in ("all", "") and k != kind:
                continue
            if q and q not in r["key"] and q not in r["name"].lower():
                continue
            out.append({"key": r["key"], "name": r["name"], "pack": r["pack"], "kind": k, "size": r["size"],
                        "path": f"{r['pack']}/{r['key']}", "archive": Path(r["archive"]).name})
            if len(out) >= limit:
                break
        return out

    def resolve_texture(self, tex_name: str, model_key: str, pack: str) -> tuple[str, bytes] | None:
        """Find the image bytes for a material layer name, the way sf::Materials does."""
        if not tex_name:
            return None
        name = tex_name.replace("\\", "/")
        folder = folder_of(norm_key(model_key))
        cands = []
        if ext_of(name) in IMAGE_EXTS:
            cands += [folder + "/" + name, name]
        else:
            for base in (folder + "/" + name, "bhw/sf_a_texture/" + name, name):
                for ext in (".dds", ".tga", ".jpg", ".jpeg", ".png", ".bmp"):
                    cands.append(base + ext)
        # shared texture folders for characters
        leaf = name.rsplit("/", 1)[-1]
        for base in (f"weapon/sf_c_texture/{leaf}", f"force/sf_c_texture/{leaf}", f"weapon/{leaf}", f"force/{leaf}"):
            for ext in (".dds", ".tga", ".jpg", ".png", ".bmp"):
                cands.append(base + ext)
        for c in cands:
            blob = self.read_key(c)
            if blob is not None:
                return c, blob
        return None


# ── Export ----------------------------------------------------------------
