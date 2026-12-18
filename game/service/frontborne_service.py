#!/usr/bin/env python3
"""Frontborne online service.

A small self-hosted account, server-list, ticket and social service for
Frontborne. It uses only the Python 3 standard library, stores all state in a
JSON file in its data folder, hashes passwords with PBKDF2-SHA256, and signs
tickets and server lists with Ed25519 (the format the game already checks).

Run:
    python3 frontborne_service.py --host 0.0.0.0 --port 8787 --data ./data

See service/README.md for options, launcher and dedicated server setup.
"""

import argparse
import base64
import datetime
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ed25519
import progression
import ranked_handlers
  # noqa: E402
from store import (  # noqa: E402
    CLAN_RE,
    HEARTBEAT_SECONDS,
    NAME_RE,
    PBKDF2_ROUNDS,
    SESSION_SECONDS,
    Store,
    b64s,
    clean_mark,
    compact,
    default_record,
    default_stats,
    now,
)

class Handler(BaseHTTPRequestHandler):
    server_version = "FrontborneService/1.0"
    protocol_version = "HTTP/1.1"

    @property
    def store(self):
        return self.server.store

    def log_message(self, fmt, *args):
        if self.server.verbose:
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # -- output ------------------------------------------------------------
    def send_json(self, status, obj, signed=False, extra_headers=None):
        body = compact(obj)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        if signed:
            sig = self.store.sign_bytes(body)
            self.send_header("X-TVAS-Sig", str(self.store.key_id) + "." + b64s(sig))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status, message, code=""):
        obj = {"ok": False, "error": message}
        if code:
            obj["code"] = code
        self.send_json(status, obj)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("request too large")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            val = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("request is not JSON")
        if not isinstance(val, dict):
            raise ValueError("request is not a JSON object")
        return val

    def raw_body(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        if length <= 0:
            return b""
        if length > 2 * 1024 * 1024:
            return b""
        return self.rfile.read(length)

    # -- auth --------------------------------------------------------------
    def auth_account(self):
        header = self.headers.get("Authorization", "")
        token = ""
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
        with self.store.lock:
            sess = self.store.db["sessions"].get(token)
            if not sess:
                return None
            if now() - int(sess.get("last_seen", 0)) > SESSION_SECONDS:
                del self.store.db["sessions"][token]
                self.store.save()
                return None
            sess["last_seen"] = now()
            acc = self.store.db["accounts"].get(str(sess["account"]))
            if not acc:
                return None
            return acc

    def require_account(self):
        acc = self.auth_account()
        if acc is None:
            self.fail(401, "Your sign-in has run out: sign in again.", "signed_out")
        return acc

    def rate_guard(self, scope, key):
        limit, window = self.store.rate_limits.get(scope, (0, 0))
        if limit <= 0:
            return True
        if not self.store.rate_allowed(scope, key, limit, window):
            self.fail(429, "Too many requests. Wait a moment and try again.")
            return False
        return True

    # -- dispatch ----------------------------------------------------------
    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def dispatch(self, method):
        path = self.path.split("?", 1)[0]
        try:
            body = self.read_json() if method == "POST" else {}
        except ValueError as exc:
            self.fail(400, str(exc))
            return
        try:
            with self.store.lock:
                self.route(method, path, body)
        except Exception as exc:  # keep the service alive; log the cause
            sys.stderr.write("error on %s %s: %r\n" % (method, path, exc))
            try:
                self.fail(500, "The Frontborne service hit an internal error.")
            except Exception:
                pass

    def route(self, method, path, body):
        if path == "/" and method == "GET":
            self.send_json(200, {"service": "Frontborne online service", "version": 1, "status": "ok"})
            return
        if path == "/v1/status" and method == "GET":
            self.handle_status()
            return
        ip = self.client_address[0] if self.client_address else ""
        if path == "/v1/account/create" and method == "POST":
            if not self.rate_guard("register", ip):
                return
            self.handle_register(body)
            return
        if path == "/v1/session" and method == "POST":
            if not self.rate_guard("login", ip):
                return
            self.handle_sign_in(body)
            return
        if path == "/v1/account/reset/confirm" and method == "POST":
            if not self.rate_guard("reset", ip):
                return
            ok, text = progression.reset_password(self.store, body.get("username", ""), body.get("token", ""), str(body.get("new_password", "")))
            if ok:
                self.send_json(200, {"ok": True, "text": text})
            else:
                self.fail(400, text)
            return
        if path == "/v1/server/redeem" and method == "POST":
            if not self.rate_guard("redeem", ip):
                return
            self.handle_server_redeem(body)
            return
        if path.startswith("/v1/server/") and method in ("POST", "GET"):
            if not self.verify_server_request(path, body):
                return
            self.handle_server(path, body)
            return
        if path.startswith("/v1/ranked/") and method in ("GET", "POST"):
            acc = self.require_account()
            if acc is None:
                return
            if path == "/v1/ranked/profile" and method == "GET":
                ranked_handlers.handle_ranked_profile(self, acc)
            elif path == "/v1/ranked/leaderboard" and method == "GET":
                ranked_handlers.handle_ranked_leaderboard(self)
            elif path == "/v1/ranked/queue" and method == "POST":
                if not self.rate_guard("queue", acc["id"]):
                    return
                ranked_handlers.handle_ranked_queue(self, acc, body)
            else:
                self.fail(404, "That ranked action is not known.")
            return
        if path in ("/v1/thispc", "/v1/ticket") and method == "POST":
            acc = self.require_account()
            if acc is None:
                return
            if path == "/v1/thispc":
                self.handle_thispc(acc, body)
            else:
                self.handle_ticket(acc, body)
            return
        if path == "/v1/me" and method == "GET":
            acc = self.require_account()
            if acc is None:
                return
            self.send_json(200, self.store.me(acc))
            return
        if path == "/v1/session/end" and method == "POST":
            self.handle_session_end()
            return
        if path.startswith("/v1/"):
            acc = self.require_account()
            if acc is None:
                return
            if self.handle_account_path(method, path, body, acc):
                return
            if path.startswith("/v1/staff/"):
                self.fail(403, "Staff tools are not enabled on this Frontborne service.")
                return
            if method == "POST":
                self.send_json(200, {"ok": False, "text": "That feature is not enabled on this Frontborne service yet.", "me": self.store.me(acc)})
                return
            self.fail(404, "That endpoint is not part of the Frontborne service.")
            return
        self.fail(404, "Not found.")

    # -- basic endpoints ---------------------------------------------------
    def handle_status(self):
        s = self.store
        self.send_json(200, {
            "registration_open": s.registration_open,
            "min_build": 0,
            "forgot_password": "Ask the host for a reset code: run frontborne_service.py --reset-token NAME.",
            "news": "Frontborne online service is running.",
            "time": now(),
            "poll_intervals": {"chat": 2, "menu": 4, "match": 10},
            "ranked_dev_bots": bool(getattr(s, "ranked_dev_bots", False)),
            "keys": {str(s.key_id): s.pub.hex()},
        })

    def handle_register(self, body):
        s = self.store
        if not s.registration_open:
            self.fail(403, "Registration is closed on this Frontborne service.")
            return
        username = str(body.get("username", "")).strip()
        password = str(body.get("password", ""))
        if not NAME_RE.match(username):
            self.fail(400, "Username must be 2 to 16 letters, digits or underscore.")
            return
        if len(password) < 6 or len(password) > 128:
            self.fail(400, "Password must be at least 6 characters.")
            return
        if s.find_account(username):
            self.fail(409, "That username is already taken.")
            return
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
        aid = s.db["next_account"]
        s.db["next_account"] = aid + 1
        acc = {
            "id": aid,
            "username": username,
            "code_name": username,
            "salt": salt.hex(),
            "hash": digest.hex(),
            "created": now(),
            "last_seen": now(),
            "xp": 0,
            "sp": 0,
            "coins": 0,
            "global_role": 0,
            "rev": 1,
            "muted_until": 0,
            "presence": 0,
            "messages_from": 0,
            "invites": True,
            "stats": default_stats(),
            "record": default_record(),
            "blocks": [],
        }
        s.db["accounts"][str(aid)] = acc
        token = self.new_session(acc, body)
        s.save()
        self.send_json(200, {"token": token, "username": acc["username"], "must_change": False, "me": s.me(acc)})

    def new_session(self, acc, body=None):
        s = self.store
        token = secrets.token_urlsafe(32)
        s.db["sessions"][token] = {"account": acc["id"], "last_seen": now(), "platform": str((body or {}).get("platform", ""))[:32]}
        acc["last_seen"] = now()
        # Drop old sessions of this account if many pile up.
        mine = [(tok, ss.get("last_seen", 0)) for tok, ss in s.db["sessions"].items() if int(ss["account"]) == acc["id"]]
        if len(mine) > 12:
            mine.sort(key=lambda x: x[1])
            for tok, _ in mine[:-12]:
                s.db["sessions"].pop(tok, None)
        s.notify_friends(acc["id"])
        return token

    def handle_sign_in(self, body):
        s = self.store
        username = str(body.get("username", "")).strip()
        password = str(body.get("password", ""))
        acc = s.find_account(username)
        if not acc or not NAME_RE.match(username):
            self.fail(401, "Wrong username or password.")
            return
        salt = bytes.fromhex(acc["salt"])
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
        expected = bytes.fromhex(acc["hash"])
        if not hmac.compare_digest(actual, expected):
            self.fail(401, "Wrong username or password.")
            return
        token = self.new_session(acc, body)
        s.save()
        self.send_json(200, {"token": token, "username": acc["username"], "must_change": False, "me": s.me(acc)})

    def handle_session_end(self):
        header = self.headers.get("Authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        s = self.store
        sess = s.db["sessions"].pop(token, None)
        if sess:
            s.db["presence"].pop(str(sess["account"]), None)
            s.notify_friends(sess["account"])
            s.save()
        self.send_json(200, {"ok": True})

    # -- account paths -----------------------------------------------------
    def handle_account_path(self, method, path, body, acc):
        s = self.store
        if path == "/v1/poll" and method == "POST":
            self.handle_poll(body, acc)
            return True
        if path == "/v1/account/codename" and method == "POST":
            name = str(body.get("name", "")).strip()
            if not NAME_RE.match(name):
                self.fail(400, "Code name must be 2 to 16 letters, digits or underscore.")
                return True
            other = s.find_account(name)
            if other and other["id"] != acc["id"]:
                self.fail(409, "That code name is already in use.")
                return True
            acc["code_name"] = name
            acc["rev"] = acc.get("rev", 1) + 1
            s.save()
            self.send_json(200, s.me(acc))
            return True
        if path == "/v1/account/password" and method == "POST":
            old = str(body.get("old", ""))
            new = str(body.get("new", ""))
            salt = bytes.fromhex(acc["salt"])
            actual = hashlib.pbkdf2_hmac("sha256", old.encode("utf-8"), salt, PBKDF2_ROUNDS)
            if not hmac.compare_digest(actual, bytes.fromhex(acc["hash"])):
                self.fail(403, "The current password is not right.")
                return True
            if len(new) < 6 or len(new) > 128:
                self.fail(400, "Password must be at least 6 characters.")
                return True
            salt = secrets.token_bytes(16)
            acc["salt"] = salt.hex()
            acc["hash"] = hashlib.pbkdf2_hmac("sha256", new.encode("utf-8"), salt, PBKDF2_ROUNDS).hex()
            s.save()
            self.send_json(200, {"ok": True, "me": s.me(acc)})
            return True
        if path == "/v1/social/settings" and method == "POST":
            for key in ("presence", "messages_from"):
                if key in body:
                    try:
                        acc[key] = max(0, min(int(body[key]), 255))
                    except (TypeError, ValueError):
                        pass
            if "invites" in body:
                acc["invites"] = bool(body["invites"])
            s.save()
            self.send_json(200, {"ok": True, "me": s.me(acc)})
            return True
        if path == "/v1/friends":
            self.handle_friends(method, body, acc)
            return True
        if path == "/v1/whisper" and method == "POST":
            self.handle_whisper(body, acc)
            return True
        if path == "/v1/mail":
            self.handle_mail(method, body, acc)
            return True
        if path == "/v1/mail/send" and method == "POST":
            self.handle_mail_send(body, acc)
            return True
        if path == "/v1/clan":
            self.handle_clan(method, body, acc)
            return True
        if path == "/v1/clans" and method == "GET":
            clans = []
            for clan in s.db["clans"].values():
                master = s.db["accounts"].get(str(clan["master"]))
                online = sum(1 for uid in clan["members"] if s.online(int(uid)))
                clans.append({
                    "name": clan["name"],
                    "owner": master["code_name"] if master else "",
                    "founded": clan.get("founded", ""),
                    "notice": clan.get("notice", ""),
                    "members": len(clan["members"]),
                    "online": online,
                    "open": bool(clan.get("open", True)),
                    "mark": clan["mark"],
                    "wins": clan.get("wins", 0),
                    "losses": clan.get("losses", 0),
                    "draws": clan.get("draws", 0),
                    "points": clan.get("points", 0),
                    "rank": clan.get("rank", 0),
                })
            clans.sort(key=lambda c: (-c["members"], c["name"].lower()))
            self.send_json(200, {"clans": clans})
            return True
        if path == "/v1/idcard" and method == "POST":
            name = str(body.get("name", "")).strip()
            target = s.find_account(name)
            if not target:
                self.send_json(200, {"found": False, "code_name": name})
                return True
            _, clan = s.account_clan(target["id"])
            pres = s.account_presence(target["id"])
            rec = target.get("record", default_record())
            self.send_json(200, {
                "found": True,
                "code_name": target["code_name"],
                "clan": clan["name"] if clan else "",
                "clan_mark": clan["mark"] if clan else clean_mark({}),
                "message": rec.get("card", ""),
                "xp": target.get("xp", 0),
                "name_colour": rec.get("name_colour", 0),
                "clan_colour": rec.get("clan_colour", 0),
                "online": s.online(target["id"]),
                "room": int(pres.get("room", 0) or 0),
                "where": pres.get("where", ""),
                "stats": target.get("stats", default_stats()),
                "force": rec.get("force", 0),
                "loadout": rec.get("loadout", ["", "", "", "", "", ""]),
                "parts": [],
            })
            return True
        if path == "/v1/card" and method == "POST":
            text = str(body.get("text", ""))[:160]
            acc.setdefault("record", default_record())["card"] = text
            acc["rev"] = acc.get("rev", 1) + 1
            s.save()
            self.send_json(200, {"ok": True, "text": "Saved.", "me": s.me(acc)})
            return True
        if path == "/v1/invite" and method == "POST":
            self.handle_invite(body, acc)
            return True
        if path == "/v1/join-friend" and method == "POST":
            self.handle_join_friend(body, acc)
            return True
        if path == "/v1/rewards" and method == "GET":
            self.send_json(200, progression.rewards_payload(acc))
            return True
        if path == "/v1/rewards/claim" and method == "POST":
            if not self.rate_guard("reward", acc["id"]):
                return True
            kind = str(body.get("kind", "daily")).strip().lower()
            if kind not in ("daily", "signin", "day", "checkin"):
                self.fail(400, "That reward is not available on this Frontborne service.")
                return True
            ok, text = progression.claim_daily(s, acc)
            if ok:
                self.send_json(200, {"ok": True, "text": text, "me": s.me(acc), "daily": progression.daily_payload(acc)})
            else:
                self.fail(409, text)
            return True
        if path == "/v1/rewards/box" and method == "POST":
            self.send_json(200, {"ok": False, "text": "Reward boxes are not enabled on this Frontborne service yet.", "me": s.me(acc)})
            return True
        if path == "/v1/shop" and method == "GET":
            self.send_json(200, progression.shop_payload(s, acc))
            return True
        if path == "/v1/shop/buy" and method == "POST":
            if not self.rate_guard("shop", acc["id"]):
                return True
            status, text = progression.buy(s, acc, body.get("item", body.get("code", body.get("id", ""))))
            if status == 200:
                self.send_json(200, {"ok": True, "text": text, "me": s.me(acc), "shop": progression.shop_payload(s, acc)})
            else:
                self.fail(status, text)
            return True
        if path == "/v1/loadout" and method == "GET":
            progression.ensure_account(acc)
            self.send_json(200, {"ok": True, "loadout": list(acc["loadout"]), "owned": list(acc["owned"]),
                                 "owned_forces": list(acc.get("owned_forces", [])), "owned_items": list(acc.get("owned_items", [])),
                                 "force": int(acc.get("force", 0)), "equipped_items": list(acc.get("equipped_items", [])),
                                 "me": progression._account_me(s, acc)})
            return True
        if path == "/v1/loadout" and method == "POST":
            if not self.rate_guard("loadout", acc["id"]):
                return True
            weapons = body.get("weapons", body.get("loadout", body.get("slots")))
            ok, text = progression.save_loadout(s, acc, weapons, body.get("force"), body.get("equipped"))
            if ok:
                self.send_json(200, {"ok": True, "text": text, "loadout": list(acc["loadout"]), "me": progression._account_me(s, acc)})
            else:
                self.fail(400, text)
            return True
        if path == "/v1/account/delete" and method == "POST":
            if not self.rate_guard("reset", acc["id"]):
                return True
            ok, text = progression.delete_account(s, acc, body.get("password", ""))
            if ok:
                self.send_json(200, {"ok": True, "text": text})
            else:
                self.fail(403, text)
            return True
        return False


    def handle_poll(self, body, acc):
        s = self.store
        sess_last = now()
        header = self.headers.get("Authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        if token in s.db["sessions"]:
            s.db["sessions"][token]["last_seen"] = sess_last
        acc["last_seen"] = sess_last
        if body.get("away"):
            s.db["presence"].pop(str(acc["id"]), None)
        cursor = int(body.get("cursor", 0) or 0)
        all_events = s.db["events"]
        max_id = all_events[-1]["id"] if all_events else 0
        if body.get("first") and cursor == 0:
            events = []
            new_cursor = max_id
        else:
            events = [
                {"kind": e["kind"], "data": e["data"]}
                for e in all_events if e["id"] > cursor and int(e["to"]) == acc["id"]
            ]
            new_cursor = max(max_id, cursor)
        self.send_json(200, {
            "cursor": new_cursor,
            "events": events,
            "now": now(),
            "intervals": {"chat": 2, "menu": 4, "match": 10},
            "rev": acc.get("rev", 1),
        })

    # -- social: friends, whisper, mail ------------------------------------
    def handle_friends(self, method, body, acc):
        s = self.store
        aid = acc["id"]
        rels = s.db["relations"].setdefault(str(aid), {})
        if method == "GET":
            self.send_json(200, s.friend_entries(acc))
            return
        op = str(body.get("op", "")).strip().lower()
        name = str(body.get("code_name", "")).strip()
        target = s.find_account(name)
        reply_text = ""

        def other_rels(tid):
            return s.db["relations"].setdefault(str(tid), {})

        def set_rel(other_id, rel):
            if rel is None:
                rels.pop(str(other_id), None)
            else:
                rels[str(other_id)] = rel

        if op == "add":
            if not target or target["id"] == aid:
                self.send_json(200, {**s.friend_entries(acc), "ok": False, "text": "No soldier has that code name."})
                return
            tid = target["id"]
            orel = other_rels(tid)
            if rels.get(str(tid)) == "blocked" or orel.get(str(aid)) == "blocked":
                self.send_json(200, {**s.friend_entries(acc), "ok": False, "text": "That soldier cannot be added."})
                return
            if rels.get(str(tid)) == "friend":
                reply_text = "Already friends."
            elif orel.get(str(aid)) == "outgoing":
                set_rel(tid, "friend")
                orel[str(aid)] = "friend"
                reply_text = "You are now friends."
                s.add_event(tid, "friends", {})
                s.notify_friends(aid)
            else:
                set_rel(tid, "outgoing")
                orel[str(aid)] = "incoming"
                reply_text = "Friend request sent to " + target["code_name"] + "."
                s.add_event(tid, "friends", {})
            ok = True
        elif op == "accept":
            if not target or rels.get(str(target["id"])) != "incoming":
                ok, reply_text = False, "No friend request from that soldier."
            else:
                tid = target["id"]
                set_rel(tid, "friend")
                other_rels(tid)[str(aid)] = "friend"
                ok, reply_text = True, "Friend request accepted."
                s.add_event(tid, "friends", {})
                s.notify_friends(aid)
        elif op == "decline":
            if not target or rels.get(str(target["id"])) != "incoming":
                ok, reply_text = False, "No friend request from that soldier."
            else:
                tid = target["id"]
                set_rel(tid, None)
                other_rels(tid).pop(str(aid), None)
                ok, reply_text = True, "Friend request declined."
                s.add_event(tid, "friends", {})
        elif op == "cancel":
            if not target or rels.get(str(target["id"])) != "outgoing":
                ok, reply_text = False, "No waiting friend request to that soldier."
            else:
                tid = target["id"]
                set_rel(tid, None)
                other_rels(tid).pop(str(aid), None)
                ok, reply_text = True, "Friend request taken back."
                s.add_event(tid, "friends", {})
        elif op == "remove":
            if not target or rels.get(str(target["id"])) != "friend":
                ok, reply_text = False, "That soldier is not on your friends list."
            else:
                tid = target["id"]
                set_rel(tid, None)
                other_rels(tid).pop(str(aid), None)
                ok, reply_text = True, "Friend removed."
                s.add_event(tid, "friends", {})
        elif op == "block":
            if not target or target["id"] == aid:
                ok, reply_text = False, "No soldier has that code name."
            else:
                tid = target["id"]
                set_rel(tid, "blocked")
                other_rels(tid).pop(str(aid), None)
                ok, reply_text = True, "Soldier blocked."
                s.add_event(tid, "friends", {})
        elif op == "unblock":
            if not target or rels.get(str(target["id"])) != "blocked":
                ok, reply_text = False, "That soldier is not blocked."
            else:
                set_rel(target["id"], None)
                ok, reply_text = True, "Soldier unblocked."
        else:
            ok, reply_text = False, "That friend action is not known."
        s.save()
        out = s.friend_entries(acc)
        out["ok"] = ok
        out["text"] = reply_text
        self.send_json(200, out)

    def handle_whisper(self, body, acc):
        s = self.store
        target = s.find_account(str(body.get("to", "")).strip())
        text = str(body.get("text", "")).strip()[:240]
        if not target or target["id"] == acc["id"]:
            self.send_json(200, {"ok": False, "text": "No soldier has that code name."})
            return
        if not text:
            self.send_json(200, {"ok": False, "text": "Write a message first."})
            return
        if s.online(target["id"]):
            s.add_event(target["id"], "whisper", {"from": acc["code_name"], "text": text, "role": 0})
            s.save()
            self.send_json(200, {"ok": True, "to": target["code_name"], "text": "Whisper sent to " + target["code_name"] + "."})
        else:
            self.add_mail(target, acc, text, system=False)
            s.save()
            self.send_json(200, {"ok": True, "to": target["code_name"], "text": target["code_name"] + " is away: left in their inbox."})

    def add_mail(self, target, sender, text, system=False):
        s = self.store
        mid = s.db["next_mail"]
        s.db["next_mail"] = mid + 1
        item = {
            "id": mid,
            "to": target["id"],
            "from": "Frontborne" if system else sender["code_name"],
            "time": now(),
            "text": str(text)[:500],
            "read": False,
            "saved": False,
            "system": bool(system),
            "expires": now() + 7 * 24 * 3600,
        }
        s.db["mail"].append(item)
        s.add_event(target["id"], "mail", {"from": item["from"], "system": bool(system)})
        return item

    def mailbox_for(self, acc):
        s = self.store
        now_t = now()
        items = []
        for m in s.db["mail"]:
            if int(m["to"]) != acc["id"]:
                continue
            if m["expires"] and m["expires"] < now_t and not m["saved"]:
                continue
            items.append({
                "id": m["id"], "from": m["from"], "time": m["time"], "text": m["text"],
                "read": m["read"], "saved": m["saved"], "system": m["system"], "expires": m["expires"],
            })
        items.sort(key=lambda m: -m["time"])
        return {"items": items, "now": now_t, "saved_max": 50, "unsaved_max": 30}

    def handle_mail(self, method, body, acc):
        s = self.store
        if method == "GET":
            self.send_json(200, self.mailbox_for(acc))
            return
        op = str(body.get("op", "")).strip().lower()
        mid = int(body.get("id", 0) or 0)
        mine = [m for m in s.db["mail"] if int(m["to"]) == acc["id"]]
        for m in mine:
            if op == "read" and m["id"] == mid:
                m["read"] = True
            elif op == "save" and m["id"] == mid:
                m["read"] = True
                m["saved"] = True
            elif op == "unsave" and m["id"] == mid:
                m["saved"] = False
                m["expires"] = now() + 7 * 24 * 3600
            elif op == "delete" and m["id"] == mid:
                s.db["mail"].remove(m)
                break
        if op == "read_all":
            for m in mine:
                m["read"] = True
        elif op == "delete_read":
            s.db["mail"] = [m for m in s.db["mail"] if not (int(m["to"]) == acc["id"] and m["read"] and not m["saved"])]
        elif op in ("read", "delete", "save", "unsave", "read_all", "delete_read", "report"):
            pass
        else:
            out = self.mailbox_for(acc)
            out.update({"ok": False, "text": "That inbox action is not known."})
            self.send_json(200, out)
            return
        s.save()
        out = self.mailbox_for(acc)
        out.update({"ok": True, "text": "", "me": s.me(acc)})
        self.send_json(200, out)

    def handle_mail_send(self, body, acc):
        s = self.store
        target = s.find_account(str(body.get("to", "")).strip())
        text = str(body.get("text", "")).strip()[:500]
        if not target:
            self.send_json(200, {"ok": False, "text": "No soldier has that code name."})
            return
        if target["id"] == acc["id"]:
            self.send_json(200, {"ok": False, "text": "You cannot send a message to yourself."})
            return
        if not text:
            self.send_json(200, {"ok": False, "text": "Write a message first."})
            return
        self.add_mail(target, acc, text)
        s.save()
        self.send_json(200, {"ok": True, "text": "Message sent to " + target["code_name"] + "."})

    # -- social: invites ---------------------------------------------------
    def handle_invite(self, body, acc):
        s = self.store
        target = s.find_account(str(body.get("code_name", "")).strip())
        if not target or target["id"] == acc["id"]:
            self.send_json(200, {"ok": False, "text": "No soldier has that code name."})
            return
        if not s.online(target["id"]):
            self.send_json(200, {"ok": False, "text": target["code_name"] + " is not online."})
            return
        sid = int(body.get("server", 0) or 0)
        server = s.db["servers"].get(str(sid))
        if not server:
            self.send_json(200, {"ok": False, "text": "That server is not registered."})
            return
        s.add_event(target["id"], "room_invite", {
            "from": acc["code_name"],
            "server": s.listed_server(server),
            "until": now() + 45,
            "channel": int(body.get("channel", 0) or 0),
            "room": int(body.get("room", 0) or 0),
            "title": str(body.get("title", ""))[:48],
            "mode": int(body.get("mode", 0) or 0),
            "map": str(body.get("map", ""))[:32],
            "players": int(body.get("players", 0) or 0),
            "max_players": int(body.get("max_players", 0) or 0),
        })
        s.save()
        self.send_json(200, {"ok": True, "text": "Invitation sent to " + target["code_name"] + "."})

    def handle_join_friend(self, body, acc):
        s = self.store
        target = s.find_account(str(body.get("code_name", "")).strip())
        if not target or not s.online(target["id"]):
            self.send_json(200, {"ok": False, "text": "That friend is not online."})
            return
        pres = s.account_presence(target["id"])
        sid = int(pres.get("server", 0) or 0)
        server = s.db["servers"].get(str(sid))
        if not server or not int(pres.get("room", 0) or 0):
            self.send_json(200, {"ok": False, "text": "That friend is not in a room now."})
            return
        self.send_json(200, {
            "ok": True,
            "friend": target["code_name"],
            "server": s.listed_server(server),
            "channel": int(pres.get("channel", 0) or 0),
            "room": int(pres.get("room", 0) or 0),
        })

    # -- social: clans -----------------------------------------------------
    def handle_clan(self, method, body, acc):
        s = self.store
        aid = acc["id"]
        if method == "GET":
            self.send_json(200, s.clan_state(acc))
            return
        op = str(body.get("op", "")).strip().lower()
        cid, clan = s.account_clan(aid)
        ok, text = True, ""

        def reply():
            s.save()
            self.send_json(200, {"ok": ok, "text": text, "state": s.clan_state(acc), "me": s.me(acc)})

        def my_rank():
            if clan is None:
                return 0
            m = clan["members"].get(str(aid), {"rank": 0})
            return int(m["rank"] if isinstance(m, dict) else m)

        def target_account():
            return s.find_account(str(body.get("code_name", "")).strip())

        if op == "create":
            if clan is not None:
                self.fail(400, "You are already in a clan.")
                return
            name = str(body.get("name", "")).strip()
            if not CLAN_RE.match(name):
                self.fail(400, "Clan name must be 2 to 12 letters, digits, spaces, '_' or '-'.")
                return
            if any(c["name"].lower() == name.lower() for c in s.db["clans"].values()):
                self.fail(409, "A clan with that name already exists.")
                return
            new_id = s.db["next_clan"]
            s.db["next_clan"] = new_id + 1
            clan = {
                "id": new_id,
                "name": name,
                "master": aid,
                "notice": str(body.get("text", ""))[:80],
                "mark": clean_mark(body.get("mark")),
                "founded": datetime.date.today().isoformat(),
                "open": True,
                "wins": 0, "losses": 0, "draws": 0, "points": 0, "rank": 0,
                "members": {str(aid): {"rank": 4, "joined": now()}},
                "applicants": {},
                "invites": {},
                "log": [],
                "created": now(),
            }
            s.db["clans"][str(new_id)] = clan
            s.clan_log(clan, acc["code_name"] + " founded the clan.")
            acc["rev"] = acc.get("rev", 1) + 1
            ok, text = True, "Clan created."
            reply()
            return
        if op == "chat":
            if clan is None:
                ok, text = False, "You are not in a clan."
            else:
                line = str(body.get("text", "")).strip()[:240]
                if not line:
                    ok, text = False, "Write a message first."
                else:
                    s.clan_event(clan, "clan_chat", {"from": acc["code_name"], "text": line, "role": 0}, skip=aid)
            reply()
            return
        if op == "answer":
            cname = str(body.get("clan", "")).strip().lower()
            accept = bool(body.get("accept", False))
            found = next((c for c in s.db["clans"].values() if c["name"].lower() == cname), None)
            if not found or str(aid) not in found.get("invites", {}):
                ok, text = False, "No invitation from that clan."
            elif clan is not None:
                ok, text = False, "You are already in a clan."
            else:
                found["invites"].pop(str(aid), None)
                if accept:
                    found["members"][str(aid)] = {"rank": 1, "joined": now()}
                    s.clan_log(found, acc["code_name"] + " joined the clan.")
                    s.clan_event(found, "clan", {})
                    acc["rev"] = acc.get("rev", 1) + 1
                    ok, text = True, "You joined " + found["name"] + "."
                else:
                    ok, text = True, "Invitation refused."
            reply()
            return
        if op == "apply":
            cname = str(body.get("clan", "") or body.get("name", "")).strip().lower()
            found = next((c for c in s.db["clans"].values() if c["name"].lower() == cname), None)
            if clan is not None:
                ok, text = False, "You are already in a clan."
            elif not found:
                ok, text = False, "No clan has that name."
            elif not found.get("open", True):
                ok, text = False, "That clan is not taking applications."
            elif len(found["members"]) + len(found["applicants"]) >= 60:
                ok, text = False, "That clan is full."
            else:
                found["applicants"][str(aid)] = now()
                ok, text = True, "Application sent to " + found["name"] + "."
            reply()
            return
        if clan is None:
            reply_fail = {"ok": False, "text": "You are not in a clan.", "state": s.clan_state(acc), "me": s.me(acc)}
            self.send_json(200, reply_fail)
            return
        rank = my_rank()
        if op == "cancel_apply":
            for c in s.db["clans"].values():
                if str(aid) in c.get("applicants", {}):
                    c["applicants"].pop(str(aid), None)
            ok, text = True, "Application taken back."
        elif op == "invite":
            if rank < 2:
                ok, text = False, "Only officers can invite."
            else:
                target = target_account()
                if not target:
                    ok, text = False, "No soldier has that code name."
                elif s.account_clan(target["id"])[1] is not None:
                    ok, text = False, "That soldier is already in a clan."
                elif len(clan["members"]) >= 60:
                    ok, text = False, "The clan is full."
                elif str(target["id"]) in clan["members"]:
                    ok, text = False, "That soldier is already in your clan."
                else:
                    clan.setdefault("invites", {})[str(target["id"])] = aid
                    s.add_event(target["id"], "clan_invite", {
                        "clan": clan["name"], "from": acc["code_name"],
                        "mark": clan["mark"], "members": len(clan["members"]),
                    })
                    ok, text = True, "Invitation sent to " + target["code_name"] + "."
        elif op in ("accept", "decline"):
            target = target_account()
            key = str(target["id"]) if target else ""
            if not target or key not in clan.get("applicants", {}):
                ok, text = False, "No application from that soldier."
            elif rank < 2:
                ok, text = False, "Only officers can answer applications."
            else:
                clan["applicants"].pop(key, None)
                if op == "accept":
                    if len(clan["members"]) >= 60:
                        ok, text = False, "The clan is full."
                    else:
                        clan["members"][key] = {"rank": 1, "joined": now()}
                        s.clan_log(clan, target["code_name"] + " joined the clan.")
                        target["rev"] = target.get("rev", 1) + 1
                        s.add_event(target["id"], "clan", {})
                        s.clan_event(clan, "clan", {})
                        ok, text = True, target["code_name"] + " joined the clan."
                else:
                    ok, text = True, "Application declined."
        elif op == "leave":
            if rank >= 4:
                ok, text = False, "The clan owner cannot leave: disband the clan or hand it over."
            else:
                clan["members"].pop(str(aid), None)
                s.clan_log(clan, acc["code_name"] + " left the clan.")
                s.clan_event(clan, "clan", {})
                acc["rev"] = acc.get("rev", 1) + 1
                ok, text = True, "You left the clan."
        elif op == "kick":
            target = target_account()
            key = str(target["id"]) if target else ""
            if not target or key not in clan["members"]:
                ok, text = False, "That soldier is not in your clan."
            elif rank < 2 or int(clan["members"][key]["rank"] if isinstance(clan["members"][key], dict) else clan["members"][key]) >= rank:
                ok, text = False, "You cannot remove that member."
            else:
                clan["members"].pop(key, None)
                s.clan_log(clan, target["code_name"] + " was removed.")
                s.add_event(target["id"], "clan", {})
                target["rev"] = target.get("rev", 1) + 1
                s.clan_event(clan, "clan", {})
                ok, text = True, target["code_name"] + " was removed from the clan."
        elif op in ("promote", "demote"):
            target = target_account()
            key = str(target["id"]) if target else ""
            if not target or key not in clan["members"]:
                ok, text = False, "That soldier is not in your clan."
            else:
                cur = int(clan["members"][key]["rank"] if isinstance(clan["members"][key], dict) else clan["members"][key])
                if rank < 3 or cur >= rank:
                    ok, text = False, "You cannot change that member's rank."
                elif op == "promote" and cur < 3:
                    clan["members"][key]["rank"] = min(3, cur + 1)
                    ok, text = True, target["code_name"] + " was promoted."
                elif op == "demote" and cur > 1:
                    clan["members"][key]["rank"] = max(1, cur - 1)
                    ok, text = True, target["code_name"] + " was demoted."
                else:
                    ok, text = False, "That rank cannot be changed."
                if ok:
                    s.add_event(target["id"], "clan", {})
                    s.clan_event(clan, "clan", {})
        elif op == "transfer":
            target = target_account()
            key = str(target["id"]) if target else ""
            if rank < 4:
                ok, text = False, "Only the clan owner can hand the clan over."
            elif not target or key not in clan["members"]:
                ok, text = False, "That soldier is not in your clan."
            else:
                cur = int(clan["members"][key]["rank"] if isinstance(clan["members"][key], dict) else clan["members"][key])
                clan["members"][str(aid)]["rank"] = 3
                clan["members"][key]["rank"] = 4
                clan["master"] = target["id"]
                s.clan_log(clan, acc["code_name"] + " handed the clan to " + target["code_name"] + ".")
                s.add_event(target["id"], "clan", {})
                s.clan_event(clan, "clan", {})
                ok, text = True, "Clan handed over to " + target["code_name"] + "."
        elif op == "notice":
            if rank < 2:
                ok, text = False, "Only officers can set the clan notice."
            else:
                clan["notice"] = str(body.get("text", "")).strip()[:80]
                s.clan_event(clan, "clan", {})
                ok, text = True, "Clan notice saved."
        elif op == "set_open":
            if rank < 2:
                ok, text = False, "Only officers can change the clan's open setting."
            else:
                clan["open"] = bool(body.get("open", body.get("value", True)))
                ok, text = True, "Clan is now " + ("open." if clan["open"] else "closed to applications.")
        elif op == "mark":
            if rank < 3:
                ok, text = False, "Only the owner or a co-owner can change the clan mark."
            else:
                clan["mark"] = clean_mark(body.get("mark"))
                s.clan_event(clan, "clan", {})
                ok, text = True, "Clan mark saved."
        elif op == "disband":
            if rank < 4:
                ok, text = False, "Only the clan owner can disband the clan."
            else:
                for uid in list(clan["members"].keys()):
                    other = s.db["accounts"].get(uid)
                    if other:
                        other["rev"] = other.get("rev", 1) + 1
                    if int(uid) != aid:
                        s.add_event(int(uid), "clan", {})
                s.db["clans"].pop(str(clan["id"]), None)
                acc["rev"] = acc.get("rev", 1) + 1
                ok, text = True, "Clan disbanded."
        else:
            ok, text = False, "That clan action is not known."
        reply()

    # -- server endpoints --------------------------------------------------
    def verify_server_request(self, path, body):
        s = self.store
        sid_s = self.headers.get("X-TVAS-Server", "")
        try:
            sid = int(sid_s)
        except ValueError:
            self.fail(401, "Missing server id.")
            return False
        server = s.db["servers"].get(str(sid))
        if not server:
            self.fail(401, "This server is not registered.")
            return False
        pubhex = server.get("pubkey", "")
        sig_text = self.headers.get("X-TVAS-Sig", "")
        t_text = self.headers.get("X-TVAS-Time", "")
        nonce = self.headers.get("X-TVAS-Nonce", "")
        try:
            pub = bytes.fromhex(pubhex)
            sig = base64.b64decode(sig_text)
            t_num = int(t_text)
        except Exception:
            self.fail(401, "Bad server signature headers.")
            return False
        if abs(now() - t_num) > 600 or len(nonce) < 8:
            self.fail(401, "Server request time or nonce is not valid.")
            return False
        # The service handler has already consumed the body stream; use a copy from the raw path.
        raw = self.server_body_cache
        sha = hashlib.sha256(raw).hexdigest()
        message = ("\n".join([self.command, path, t_text, nonce, sha])).encode("utf-8")
        if not ed25519.verify(message, sig, pub):
            self.fail(403, "Server request signature did not check out.")
            return False
        # A signed request is good once: the same nonce again is a replay.
        if s.nonce_used(sid, nonce):
            self.fail(401, "Server request nonce was already used.")
            return False
        self.server_id_authed = sid
        return True

    def handle_server_redeem(self, body):
        s = self.store
        code = str(body.get("code", "")).strip()
        pubkey = str(body.get("pubkey", "")).strip().lower()
        if not s.register_code or code != s.register_code:
            self.fail(403, "That registration code is not right.")
            return
        try:
            if len(bytes.fromhex(pubkey)) != 32:
                raise ValueError
        except ValueError:
            self.fail(400, "The server public key is not valid.")
            return
        # Reuse the registration when the same key asks again.
        for server in s.db["servers"].values():
            if server.get("pubkey") == pubkey and server.get("code_registered"):
                self.send_json(200, {
                    "server_id": server["id"], "name": server["name"],
                    "owner": server.get("owner_name", "Frontborne"),
                })
                return
        sid = s.db["next_server"]
        s.db["next_server"] = sid + 1
        server = {
            "id": sid, "name": "Frontborne Server", "owner": 0, "owner_name": "Frontborne",
            "pubkey": pubkey, "code_registered": True, "created": now(), "last_seen": 0,
            "address": "", "port": 27240, "listed": False,
        }
        s.db["servers"][str(sid)] = server
        s.save()
        self.send_json(200, {"server_id": sid, "name": server["name"], "owner": server["owner_name"]})

    def handle_server(self, path, body):
        s = self.store
        sid = self.server_id_authed
        server = s.db["servers"].get(str(sid))
        if not server:
            self.fail(401, "This server is not registered.")
            return
        if not self.rate_guard("server", sid):
            return
        if path == "/v1/server/report" and not self.rate_guard("report", sid):
            return
        ip = self.client_address[0] if self.client_address else ""
        if path == "/v1/server/heartbeat":
            server["last_seen"] = now()
            server["name"] = str(body.get("name", server.get("name", "Frontborne Server")))[:48]
            server["motd"] = str(body.get("motd", ""))[:200]
            server["region"] = str(body.get("region", ""))[:24]
            server["description"] = str(body.get("description", server.get("description", "")))[:200]
            server["port"] = int(body.get("port", server.get("port", 27240)) or 27240)
            addr = str(body.get("public_address", "") or "").strip()
            server["address"] = addr or ip or "127.0.0.1"
            server["players"] = int(body.get("players", 0) or 0)
            server["slots"] = int(body.get("slots", 0) or 0)
            server["locked"] = bool(body.get("locked", False))
            server["listed"] = bool(body.get("listed", True))
            server["min_rank"] = int(body.get("min_rank", 0) or 0)
            server["manifest"] = str(body.get("manifest", ""))[:80]
            server["pack_bytes"] = int(body.get("pack_bytes", 0) or 0)
            server["build"] = int(body.get("build", 0) or 0)
            listed = bool(server["listed"])
            why = "" if listed else "listed is off"
            s.save()
            self.send_json(200, {
                "tier": 0, "listed": listed, "not_listed_why": why,
                "address": server["address"], "port": server["port"],
                "owner": int(server.get("owner", 0) or 0),
                "events": {"sp_pct": 100, "xp_pct": 100},
                "commands": [], "tv_shop_rev": 1,
            })
            return
        if path == "/v1/server/presence":
            changed = False
            for p in body.get("players", []) or []:
                try:
                    aid = int(p.get("account", 0) or 0)
                except (TypeError, ValueError):
                    continue
                if not aid:
                    continue
                key = str(aid)
                old = s.db["presence"].get(key, {})
                new = {
                    "where": str(p.get("where", ""))[:96],
                    "channel": int(p.get("channel", 0) or 0),
                    "room": int(p.get("room", 0) or 0),
                    "joinable": bool(p.get("joinable", False)),
                    "server": sid,
                    "at": now(),
                }
                if old.get("where") != new["where"] or old.get("server") != sid or old.get("room") != new["room"] or old.get("channel") != new["channel"]:
                    s.db["presence"][key] = new
                    changed = True
                    s.notify_friends(aid)
            if changed:
                s.save()
            self.send_json(200, {"ok": True})
            return
        if path == "/v1/server/profile":
            try:
                aid = int(body.get("account", 0) or 0)
            except (TypeError, ValueError):
                aid = 0
            acc = s.db["accounts"].get(str(aid))
            if not acc:
                self.fail(404, "That account does not exist on this Frontborne service.")
                return
            self.send_json(200, progression.me_for_server(s, acc))
            return
        if path == "/v1/server/report":
            ranked_handlers.handle_ranked_report(self, body, sid)
            return
        if path == "/v1/server/tvshop":
            self.send_json(404, {"error": "The Frontborne service has no shop configuration."})
            return
        if path == "/v1/server/reach-jobs":
            self.send_json(200, {"jobs": []})
            return
        if path in ("/v1/server/reach-results", "/v1/server/report-player", "/v1/server/sale", "/v1/server/sellback"):
            self.send_json(200, {"ok": True})
            return
        self.send_json(200, {"ok": True})

    # -- client extras -----------------------------------------------------
    def handle_thispc(self, acc, body):
        s = self.store
        pubkey = str(body.get("pubkey", "")).strip().lower()
        try:
            if len(bytes.fromhex(pubkey)) != 32:
                raise ValueError
        except ValueError:
            self.fail(400, "The local server public key is not valid.")
            return
        sid = s.db["next_server"]
        s.db["next_server"] = sid + 1
        s.db["servers"][str(sid)] = {
            "id": sid, "name": acc["code_name"] + "'s server", "owner": acc["id"],
            "owner_name": acc["code_name"], "pubkey": pubkey, "code_registered": False,
            "created": now(), "last_seen": 0, "address": "127.0.0.1", "port": 27240,
            "listed": False, "this_pc": True,
        }
        s.save()
        self.send_json(200, {"server_id": sid, "ok": True})

    def handle_ticket(self, acc, body):
        s = self.store
        try:
            sid = int(body.get("server", 0) or 0)
        except (TypeError, ValueError):
            sid = 0
        server = s.db["servers"].get(str(sid))
        if not server:
            self.fail(404, "That server is not registered with this Frontborne service.")
            return
        self.send_json(200, {"ticket": s.ticket(acc, sid), "blocked_packs": []})


# -- server-list override (signed) ------------------------------------------------
def install_server_list_response():
    original_route = Handler.route

    def route(self, method, path, body):
        if path == "/v1/servers" and method == "GET":
            acc = self.auth_account()
            if acc is None:
                self.fail(401, "Your sign-in has run out: sign in again.", "signed_out")
                return
            s = self.store
            cutoff = now() - HEARTBEAT_SECONDS
            out = []
            for server in s.db["servers"].values():
                if not server.get("listed", False):
                    continue
                if int(server.get("last_seen", 0) or 0) < cutoff:
                    continue
                if not server.get("address"):
                    continue
                out.append(s.listed_server(server))
            out.sort(key=lambda x: (-x["players"], x["name"].lower()))
            self.send_json(200, {"servers": out, "time": now()}, signed=True)
            return
        original_route(self, method, path, body)

    Handler.route = route


# Patch raw body capture so server signature checks see the exact bytes.
_original_dispatch = Handler.dispatch


def dispatch_with_cache(self, method):
    self.server_body_cache = b""

    def read_json_capture():
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        if length <= 0:
            self.server_body_cache = b""
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("request too large")
        raw = self.rfile.read(length)
        self.server_body_cache = raw
        if not raw:
            return {}
        try:
            val = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("request is not JSON")
        if not isinstance(val, dict):
            raise ValueError("request is not a JSON object")
        return val

    self.read_json = read_json_capture
    try:
        _original_dispatch(self, method)
    finally:
        try:
            del self.read_json
        except AttributeError:
            pass


Handler.dispatch = dispatch_with_cache
install_server_list_response()


class Service(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, store, verbose=False):
        self.store = store
        self.verbose = verbose
        super().__init__(address, Handler)


def make_service(host, port, data_dir, register_code="frontborne", registration_open=True, verbose=False, ranked_dev_bots=False, rate_limits=None):
    store = Store(data_dir, register_code=register_code, registration_open=registration_open)
    store.ranked_dev_bots = bool(ranked_dev_bots)
    if rate_limits:
        store.rate_limits.update(rate_limits)
    return Service((host, port), store, verbose=verbose)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Frontborne online service")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--data", default=str(Path(__file__).resolve().parent / "data"))
    parser.add_argument("--register-code", default=os.environ.get("FRONTBORNE_REGISTER_CODE", "frontborne"))
    parser.add_argument("--open-registration", action="store_true", default=True)
    parser.add_argument("--closed-registration", dest="open_registration", action="store_false")
    parser.add_argument("--ranked-dev-bots", action="store_true",
                        default=os.environ.get("FRONTBORNE_RANKED_DEV_BOTS", "").strip().lower() in ("1", "true", "yes", "on"),
                        help="Allow ranked solo queue to fill the opponent with a dev bot (testing only)")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--reset-token", metavar="USERNAME", default="",
                        help="Print a signed 15-minute password-reset code for USERNAME, then exit")
    args = parser.parse_args(argv)
    store = Store(args.data, register_code=args.register_code, registration_open=args.open_registration)
    store.ranked_dev_bots = bool(args.ranked_dev_bots)
    if args.reset_token:
        acc = store.find_account(args.reset_token)
        if not acc:
            print("No account has that username: %s" % args.reset_token, file=sys.stderr)
            return 1
        print(progression.make_reset_token(store, acc), flush=True)
        return 0
    httpd = Service((args.host, args.port), store, verbose=not args.quiet)
    print("Frontborne service on http://%s:%d/ (data: %s)" % (args.host, httpd.server_address[1], store.dir), flush=True)
    print("Signing key id %d: %s" % (store.key_id, store.pub.hex()), flush=True)
    print("Dedicated server register code: %s" % (args.register_code or "(off)"), flush=True)
    print("Ranked dev bot fill: %s" % ("on" if store.ranked_dev_bots else "off"), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopping.", flush=True)
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
