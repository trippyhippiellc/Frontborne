"""Storage, account helpers and Ed25519 signing for the Frontborne service."""

import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from pathlib import Path

import ed25519

NAME_RE = re.compile(r"^[A-Za-z0-9_]{2,16}$")
CLAN_RE = re.compile(r"^[A-Za-z0-9_ -]{2,12}$")
PBKDF2_ROUNDS = 200000
SESSION_SECONDS = 30 * 24 * 3600
ONLINE_SECONDS = 90
HEARTBEAT_SECONDS = 90
SCHEMA_VERSION = 2
NONCE_FILE = "server_nonces.json"


def atomic_write_bytes(path, data, mode=None):
    """Write bytes to a unique temp file in the same folder, fsync, then replace the target.

    A crash leaves either the old file or the new one, never a half-written file. When mode is
    given the temp file is created with that permission before any bytes are written.
    """
    path = Path(path)
    temp = path.with_name(".%s.%d.%s.tmp" % (path.name, os.getpid(), uuid.uuid4().hex[:8]))
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(str(temp), flags, mode if mode is not None else 0o644)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            try:
                os.chmod(temp, mode)
            except OSError:
                pass
        os.replace(temp, path)
    except Exception:
        try:
            temp.unlink()
        except OSError:
            pass
        raise
    # Best effort: flush the folder entry so the rename survives a power loss (POSIX only).
    try:
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def now():
    return int(time.time())


def b64u(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64s(data):
    return base64.b64encode(data).decode("ascii")


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def default_relation_db():
    return {}


def default_record():
    return {
        "weapons": {},
        "forces": {},
        "force": 0,
        "loadout": ["", "", "", "", "", ""],
        "attachments": {},
        "owned_attachments": [],
        "camos": {},
        "look": "LOOK01",
        "items": [],
        "equipped": [],
        "sprays": [],
        "spray": 0,
        "horror": [],
        "boxes": [],
        "bags": {},
        "gifts": [],
        "name_colour": 0,
        "clan_colour": 0,
        "fake_rank": 255,
        "card": "",
    }


def default_stats():
    return {
        "kills": 0, "deaths": 0, "wins": 0, "losses": 0, "draws": 0,
        "headshots": 0, "matches": 0, "forfeits": 0, "team_kills": 0,
        "missions": 0, "attended": 0, "rounds": 0, "survived": 0,
        "shots": 0, "hits": 0, "play_seconds": 0, "assists": 0,
    }


def clean_mark(value):
    source = value if isinstance(value, dict) else {}
    def small(key, fallback):
        try:
            n = int(source.get(key, fallback))
        except (TypeError, ValueError):
            n = fallback
        return max(0, min(n, 255))
    return {
        "background": max(1, min(small("background", 1), 16)),
        "frame": max(0, min(small("frame", 0), 16)),
        "symbol": max(1, min(small("symbol", 1), 64)),
        "emblem": str(source.get("emblem", ""))[:24],
    }


class Store:
    def __init__(self, data_dir, register_code="frontborne", registration_open=True):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db_file = self.dir / "frontborne.json"
        self.key_file = self.dir / "signing_key.json"
        self.lock = threading.RLock()
        self.register_code = register_code
        self.registration_open = registration_open
        self.ranked_dev_bots = False
        self.started_at = time.time()
        self.request_count = 0
        self.error_count = 0
        # In-memory abuse guards (not persisted): per-window request limits and used server nonces.
        self.rate_limits = {
            "register": (20, 60),
            "login": (20, 60),
            "login_account": (10, 60),
            "queue": (30, 60),
            "queue_ip": (60, 60),
            "report": (120, 60),
            "report_ip": (300, 60),
            "server": (600, 60),
            "redeem": (20, 60),
            "reset": (10, 60),
            "shop": (60, 60),
            "shop_ip": (120, 60),
            "loadout": (60, 60),
            "reward": (60, 60),
            "challenge": (30, 60),
            "challenge_ip": (60, 60),
            "leaderboard": (120, 60),
            "leaderboard_ip": (240, 60),
            "admin_ip": (120, 60),
            "joincode": (60, 60),
            "social": (120, 60),
            "social_ip": (240, 60),
            "report_user": (20, 60),
        }
        self._rate_buckets = {}
        self._nonces = self._load_nonces()
        # Simple login backoff: failed attempts per account name, until blocked.
        self._login_fails = {}
        self._login_blocks = {}
        self.db = self._load_db()
        self.key_id = 1
        self.seed, self.pub = self._load_key()
        self.admin_token = self._load_admin_token()
        # Round 14: join code routes and handler methods are added to the service Handler here,
        # after frontborne_service.py has defined it (no edit to the service's route table).
        try:
            import join_handlers
            join_handlers.install_joincode_routes()
        except Exception:
            pass

    def _load_admin_token(self):
        path = self.dir / "admin_token.txt"
        if path.exists():
            try:
                token = path.read_text(encoding="utf-8").strip()
                if len(token) >= 32:
                    return token
            except OSError:
                pass
        token = secrets.token_hex(32)
        atomic_write_bytes(path, (token + "\n").encode("utf-8"), 0o600)
        return token

    def check_admin_token(self, token):
        if not token or not isinstance(token, str):
            return False
        return hmac.compare_digest(token.strip(), self.admin_token)

    def _load_key(self):
        if self.key_file.exists():
            try:
                data = json.loads(self.key_file.read_text(encoding="utf-8"))
                seed = bytes.fromhex(data["seed"])
                if len(seed) == 32:
                    return seed, ed25519.public_key(seed)
            except Exception:
                pass
        seed = secrets.token_bytes(32)
        pub = ed25519.public_key(seed)
        atomic_write_bytes(self.key_file, json.dumps({"seed": seed.hex(), "public": pub.hex()}, indent=2).encode("utf-8"), 0o600)
        return seed, pub

    def _load_db(self):
        if self.db_file.exists():
            try:
                db = json.loads(self.db_file.read_text(encoding="utf-8"))
                if isinstance(db, dict):
                    return self._normalise(db)
            except Exception:
                # Keep the damaged file for inspection instead of overwriting it.
                stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
                backup_name = self.db_file.with_name("%s.broken-%s.json" % (self.db_file.stem, stamp))
                try:
                    shutil.copy2(self.db_file, backup_name)
                except OSError:
                    pass
        # Try the last good backup before falling back to an empty database.
        backup_file = self.db_file.with_name(self.db_file.name + ".bak")
        if backup_file.exists():
            try:
                backup = json.loads(backup_file.read_text(encoding="utf-8"))
                if isinstance(backup, dict):
                    normalised = self._normalise(backup)
                    try:
                        atomic_write_bytes(self.db_file, json.dumps(normalised, indent=1, sort_keys=True).encode("utf-8"))
                    except OSError:
                        pass
                    return normalised
            except Exception:
                pass
        return self._normalise({})

    @staticmethod
    def _normalise(db):
        previous = int(db.get("schema", 1) or 1)
        db["schema"] = SCHEMA_VERSION
        db.setdefault("accounts", {})
        db.setdefault("next_account", 1)
        db.setdefault("sessions", {})
        db.setdefault("servers", {})
        db.setdefault("next_server", 1)
        db.setdefault("relations", {})
        db.setdefault("events", [])
        db.setdefault("next_event", 1)
        db.setdefault("mail", [])
        db.setdefault("next_mail", 1)
        db.setdefault("clans", {})
        db.setdefault("next_clan", 1)
        db.setdefault("presence", {})
        db.setdefault("ranked_records", {})
        db.setdefault("ranked_queue", [])
        db.setdefault("ranked_matches", {})
        db.setdefault("ranked_next_match", 1)
        db.setdefault("match_reports", {})
        db.setdefault("quick_queue", [])
        db.setdefault("quick_matches", {})
        db.setdefault("quick_next_match", 1)
        db.setdefault("joincodes", {})
        db.setdefault("reconnects", {})
        db.setdefault("reports", [])
        db.setdefault("next_report", 1)
        db.setdefault("migrations", [])
        if previous < SCHEMA_VERSION:
            log = db.setdefault("migrations", [])
            log.append({"from": previous, "to": SCHEMA_VERSION, "at": now()})
            db["migrations"] = log[-20:]
        return db

    def save(self):
        """Write the database atomically and keep the previous good file as a .bak copy."""
        with self.lock:
            data = json.dumps(self.db, indent=1, sort_keys=True).encode("utf-8")
            backup_file = self.db_file.with_name(self.db_file.name + ".bak")
            if self.db_file.exists():
                try:
                    atomic_write_bytes(backup_file, self.db_file.read_bytes())
                except OSError:
                    pass
            atomic_write_bytes(self.db_file, data)

    def _load_nonces(self):
        path = self.dir / NONCE_FILE
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(raw, dict):
            return {}
        t = time.time()
        out = {}
        for key, expiry in raw.items():
            try:
                value = float(expiry)
            except (TypeError, ValueError):
                continue
            if value > t:
                out[str(key)] = value
        return out

    def _save_nonces(self):
        path = self.dir / NONCE_FILE
        try:
            atomic_write_bytes(path, json.dumps(self._nonces, separators=(",", ":")).encode("utf-8"))
        except OSError:
            pass
    # -- abuse guards ------------------------------------------------------
    def rate_allowed(self, scope, key, limit, window):
        t = time.time()
        cutoff = t - float(window)
        if len(self._rate_buckets) > 2048:
            max_age = max(float(window), 3600.0)
            self._rate_buckets = {k: v for k, v in self._rate_buckets.items() if v and v[-1] > t - max_age}
        bucket_key = (scope, str(key))
        if bucket_key not in self._rate_buckets and len(self._rate_buckets) >= 4096:
            items = sorted(self._rate_buckets.items(), key=lambda kv: kv[1][-1] if kv[1] else 0.0)
            for old_key, _ in items[:len(self._rate_buckets) - 4095]:
                self._rate_buckets.pop(old_key, None)
        bucket = self._rate_buckets.setdefault((scope, str(key)), [])
        bucket[:] = [x for x in bucket if x > cutoff]
        if len(bucket) >= int(limit):
            return False
        bucket.append(t)
        return True

    # -- login backoff ------------------------------------------------------
    def login_backoff(self, key):
        key = str(key or "").strip().lower()
        t = time.time()
        if len(self._login_blocks) > 1024:
            self._login_blocks = {k: v for k, v in self._login_blocks.items() if v > t}
        if len(self._login_blocks) >= 2048:
            items = sorted(self._login_blocks.items(), key=lambda kv: kv[1])
            for old_key, _ in items[:len(self._login_blocks) - 2047]:
                self._login_blocks.pop(old_key, None)
        try:
            return max(0.0, float(self._login_blocks.get(key, 0.0)) - t)
        except (TypeError, ValueError):
            return 0.0

    def login_failed(self, key):
        """Record a bad password. After 5 failures the account waits 30 s, doubling to 15 min."""
        key = str(key or "").strip().lower()
        t = time.time()
        if len(self._login_fails) > 1024:
            self._login_fails = {k: v for k, v in self._login_fails.items() if t - float(v.get("t", 0) or 0) < 3600.0}
        if len(self._login_fails) >= 2048:
            items = sorted(self._login_fails.items(), key=lambda kv: float(kv[1].get("t", 0) or 0))
            for old_key, _ in items[:len(self._login_fails) - 2047]:
                self._login_fails.pop(old_key, None)
        rec = self._login_fails.get(key) or {"n": 0, "t": t}
        if t - float(rec.get("t", 0) or 0) > 3600.0:
            rec = {"n": 0, "t": t}
        rec["n"] = int(rec.get("n", 0)) + 1
        rec["t"] = t
        self._login_fails[key] = rec
        if rec["n"] >= 5:
            shift = min(rec["n"] - 5, 5)
            delay = min(900.0, 30.0 * (2 ** shift))
            self._login_blocks[key] = t + delay
            return delay
        return 0.0

    def login_succeeded(self, key):
        key = str(key or "").strip().lower()
        self._login_fails.pop(key, None)
        self._login_blocks.pop(key, None)

    def nonce_used(self, server_id, nonce):
        t = time.time()
        if len(self._nonces) > 4096:
            self._nonces = {k: v for k, v in self._nonces.items() if v > t}
        if len(self._nonces) >= 8192:
            items = sorted(self._nonces.items(), key=lambda kv: kv[1])
            for old_key, _ in items[:len(self._nonces) - 8191]:
                self._nonces.pop(old_key, None)
        key = "%d:%s" % (int(server_id), str(nonce))
        if self._nonces.get(key, 0) > t:
            return True
        # Remember it for the whole accepted clock window (600 s) plus a little slack.
        # The nonce list is saved to server_nonces.json so a restart cannot reopen the replay window.
        self._nonces[key] = t + 620.0
        self._save_nonces()
        return False

    # -- signing -----------------------------------------------------------
    def sign_bytes(self, data):
        return ed25519.sign(data, self.seed, self.pub)

    def ticket(self, account, server_id):
        iat = now()
        payload = {
            "v": 1,
            "aid": account["id"],
            "cn": account["code_name"],
            "xp": account["xp"],
            "rank": 0,
            "grole": account.get("global_role", 0),
            "sid": server_id,
            "iat": iat,
            "exp": iat + 120,
            "nonce": secrets.token_hex(16),
            "rev": account.get("rev", 1),
            "gmute": account.get("muted_until", 0),
        }
        body = compact(payload)
        sig = self.sign_bytes(body)
        return b64u(body) + "." + str(self.key_id) + "." + b64u(sig)

    # -- small helpers -----------------------------------------------------
    def find_account(self, name):
        wanted = str(name or "").strip().lower()
        for acc in self.db["accounts"].values():
            if acc["username"].lower() == wanted or acc["code_name"].lower() == wanted:
                return acc
        return None

    def find_account_ref(self, ref):
        """Find an account by numeric id or by username/code name."""
        text = str(ref if ref is not None else "").strip()
        if not text:
            return None
        if text.isdigit():
            acc = self.db["accounts"].get(str(int(text)))
            if acc:
                return acc
        return self.find_account(text)

    def is_banned(self, account):
        return bool(isinstance(account, dict) and account.get("banned"))

    def set_ban(self, account, banned, reason=""):
        aid = int(account["id"])
        account["banned"] = bool(banned)
        if banned:
            account["ban_reason"] = str(reason or "")[:200]
            account["banned_at"] = now()
            self.db["presence"].pop(str(aid), None)
            self.db["ranked_queue"] = [e for e in self.db.get("ranked_queue", []) if int(e.get("account", 0)) != aid]
            self.db["quick_queue"] = [e for e in self.db.get("quick_queue", []) if int(e.get("account", 0)) != aid]
        else:
            account["ban_reason"] = ""
            account["banned_at"] = 0
        account["rev"] = int(account.get("rev", 1)) + 1
        return account

    def kick_account(self, account):
        aid = int(account["id"])
        tokens = [t for t, s in self.db["sessions"].items() if int(s.get("account", 0)) == aid]
        for tok in tokens:
            self.db["sessions"].pop(tok, None)
        self.db["presence"].pop(str(aid), None)
        self.db["ranked_queue"] = [e for e in self.db.get("ranked_queue", []) if int(e.get("account", 0)) != aid]
        self.db["quick_queue"] = [e for e in self.db.get("quick_queue", []) if int(e.get("account", 0)) != aid]
        self.notify_friends(aid)
        return len(tokens)

    def banned_accounts(self):
        out = []
        for acc in self.db["accounts"].values():
            if acc.get("banned"):
                out.append({
                    "account": int(acc["id"]),
                    "name": acc.get("code_name", ""),
                    "username": acc.get("username", ""),
                    "reason": acc.get("ban_reason", ""),
                    "banned_at": int(acc.get("banned_at", 0) or 0),
                })
        out.sort(key=lambda r: (r["banned_at"], r["account"]))
        return out

    def online(self, account_id):
        aid = int(account_id)
        cutoff = now() - ONLINE_SECONDS
        for sess in self.db["sessions"].values():
            if int(sess["account"]) == aid and int(sess.get("last_seen", 0)) >= cutoff:
                return True
        return False

    def account_presence(self, aid):
        return self.db["presence"].get(str(aid), {})

    def account_clan(self, aid):
        for cid, clan in self.db["clans"].items():
            if str(aid) in clan["members"]:
                return cid, clan
        return None, None

    def add_event(self, to_aid, kind, data):
        eid = self.db["next_event"]
        self.db["next_event"] = eid + 1
        self.db["events"].append({"id": eid, "to": int(to_aid), "kind": kind, "data": data, "time": now()})
        # Keep the event log bounded.
        if len(self.db["events"]) > 4000:
            self.db["events"] = self.db["events"][-3000:]
        return eid

    def notify_friends(self, aid):
        relations = self.db["relations"].get(str(aid), {})
        for other, rel in relations.items():
            if rel == "friend":
                self.add_event(int(other), "friends", {})

    def me(self, account):
        import progression
        progression.ensure_account(account)
        aid = account["id"]
        clan_obj = None
        cid, clan = self.account_clan(aid)
        if clan is not None:
            member = clan["members"][str(aid)]
            clan_obj = {
                "id": int(cid),
                "name": clan["name"],
                "mark": clan["mark"],
                "rank": int(member["rank"] if isinstance(member, dict) else member),
            }
        return {
            "id": aid,
            "code_name": account["code_name"],
            "username": account["username"],
            "free_rename": False,
            "global_role": account.get("global_role", 0),
            "xp": account.get("xp", 0),
            "sp": account.get("sp", 0),
            "coins": account.get("coins", 0),
            "crates": account.get("crates", 0),
            "level": progression.xp_level(account.get("xp", 0)),
            "rank": progression.XP_RANK_SHORT[progression.xp_level(account.get("xp", 0))],
            "rank_name": progression.XP_RANK_NAME[progression.xp_level(account.get("xp", 0))],
            "xp_next": progression.xp_level_ceiling(progression.xp_level(account.get("xp", 0))),
            "sp_charge": 100,
            "muted_until": account.get("muted_until", 0),
            "must_change": False,
            "presence": account.get("presence", 0),
            "messages_from": account.get("messages_from", 0),
            "invites": account.get("invites", True),
            "xp_limit": {"levels_left": 25, "reached": False, "resets": 0},
            "now": now(),
            "rev": account.get("rev", 1),
            "stats": account.get("stats", default_stats()),
            "owned": list(account.get("owned", [])),
            "loadout": list(account.get("loadout", ["", "", "", "", "", ""])),
            "owned_forces": list(account.get("owned_forces", [])),
            "owned_items": list(account.get("owned_items", [])),
            "force": int(account.get("force", 0)),
            "equipped_items": list(account.get("equipped_items", [])),
            "owned_attachments": list(account.get("owned_attachments", [])),
            "attachments": account.get("record", default_record()).get("attachments", {}),
            "owned_camos": list(account.get("owned_camos", [])),
            "camos": dict(account.get("camos", {})),
            "owned_looks": list(account.get("owned_looks", [])),
            "look": str(account.get("look", "LOOK01") or "LOOK01"),
            "daily": progression.daily_payload(account),
            "challenges": progression.challenges_payload(account),
            "clan": clan_obj,
            "blocks": account.get("blocks", []),
            "record": account.get("record", default_record()),
            "banned": bool(account.get("banned", False)),
            "ban_reason": account.get("ban_reason", ""),
        }

    def friend_entries(self, account):
        aid = account["id"]
        relations = self.db["relations"].get(str(aid), {})
        state_map = {"friend": 0, "incoming": 1, "outgoing": 2, "blocked": 3}
        entries = []
        for other_s, rel in relations.items():
            if rel not in state_map:
                continue
            other = self.db["accounts"].get(str(other_s))
            if not other:
                continue
            other_id = other["id"]
            on = self.online(other_id)
            pres = self.account_presence(other_id)
            server_id = int(pres.get("server", 0) or 0)
            server = self.db["servers"].get(str(server_id)) if server_id else None
            where = pres.get("where", "")
            if not where:
                where = "Online" if on else "Offline"
            _, other_clan = self.account_clan(other_id)
            entries.append({
                "name": other["code_name"],
                "state": state_map[rel],
                "online": on,
                "xp": other.get("xp", 0),
                "clan": other_clan["name"] if other_clan else "",
                "where": where,
                "channel": int(pres.get("channel", 0) or 0),
                "room": int(pres.get("room", 0) or 0),
                "joinable": bool(pres.get("joinable", False)) and on,
                "last_seen": other.get("last_seen", other.get("created", 0)),
                "server": server_id,
                "server_name": server["name"] if server else "",
            })
        entries.sort(key=lambda e: (e["state"] != 0, not e["online"], e["name"].lower()))
        return {"entries": entries}

    def listed_server(self, server):
        owner = self.db["accounts"].get(str(server.get("owner", 0)))
        return {
            "id": int(server["id"]),
            "name": server.get("name", "Frontborne Server"),
            "region": server.get("region", ""),
            "description": server.get("description", ""),
            "owner": owner["code_name"] if owner else server.get("owner_name", "Frontborne"),
            "motd": server.get("motd", ""),
            "address": server.get("address", ""),
            "port": int(server.get("port", 27240) or 27240),
            "tier": 0,
            "official": False,
            "locked": bool(server.get("locked", False)),
            "players": int(server.get("players", 0) or 0),
            "slots": int(server.get("slots", 0) or 0),
            "min_rank": int(server.get("min_rank", 0) or 0),
            "manifest": server.get("manifest", ""),
            "pack_bytes": int(server.get("pack_bytes", 0) or 0),
            "build": int(server.get("build", 0) or 0),
            "map": server.get("map", ""),
            "mode": server.get("mode", ""),
            "state": server.get("state", ""),
            "join_code": server.get("join_code", ""),
        }

    def clan_state(self, account):
        aid = account["id"]
        cid, clan = self.account_clan(aid)
        if clan is None:
            out = {"member": False, "applied": ""}
            for app_clan in self.db["clans"].values():
                if str(aid) in app_clan.get("applicants", {}):
                    out["applied"] = app_clan["name"]
                    break
            for inv_clan in self.db["clans"].values():
                inv = inv_clan.get("invites", {}).get(str(aid))
                if inv is not None:
                    inviter = self.db["accounts"].get(str(inv))
                    out["invite"] = {
                        "clan": inv_clan["name"],
                        "from": inviter["code_name"] if inviter else "",
                        "mark": inv_clan["mark"],
                        "members": len(inv_clan["members"]),
                    }
                    break
            return out
        master = self.db["accounts"].get(str(clan["master"]))
        members = []
        for uid, m in clan["members"].items():
            acc = self.db["accounts"].get(str(uid))
            if not acc:
                continue
            rank = int(m["rank"] if isinstance(m, dict) else m)
            joined = int(m.get("joined", clan.get("created", 0))) if isinstance(m, dict) else clan.get("created", 0)
            members.append({"name": acc["code_name"], "xp": acc.get("xp", 0), "online": self.online(acc["id"]), "rank": rank, "joined": joined})
        members.sort(key=lambda m: (-m["rank"], m["name"].lower()))
        applicants = []
        for uid in clan.get("applicants", {}):
            acc = self.db["accounts"].get(str(uid))
            if acc:
                applicants.append({"name": acc["code_name"], "xp": acc.get("xp", 0), "time": clan["applicants"][uid], "online": self.online(acc["id"])})
        my = clan["members"].get(str(aid), 0)
        return {
            "member": True,
            "name": clan["name"],
            "master": master["code_name"] if master else "",
            "notice": clan.get("notice", ""),
            "founded": clan.get("founded", ""),
            "mark": clan["mark"],
            "members": members,
            "my_rank": int(my["rank"] if isinstance(my, dict) else my),
            "applicants": applicants,
            "log": clan.get("log", []),
            "open": bool(clan.get("open", True)),
            "wins": clan.get("wins", 0),
            "losses": clan.get("losses", 0),
            "draws": clan.get("draws", 0),
            "points": clan.get("points", 0),
            "rank": clan.get("rank", 0),
        }

    def clan_log(self, clan, text):
        clan.setdefault("log", []).append({"time": now(), "text": str(text)[:96]})
        clan["log"] = clan["log"][-40:]

    def clan_event(self, clan, kind, data, skip=None):
        for uid in clan["members"]:
            if skip is not None and int(uid) == int(skip):
                continue
            self.add_event(int(uid), kind, data)
