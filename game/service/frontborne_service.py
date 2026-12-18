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
from account_handlers import AccountHandlers
from clan_handlers import ClanHandlers
from server_handlers import ServerHandlers
from social_handlers import SocialHandlers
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

class Handler(AccountHandlers, SocialHandlers, ClanHandlers, ServerHandlers, BaseHTTPRequestHandler):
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
