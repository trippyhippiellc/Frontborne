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
import logging
import os
import secrets
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account_api
import admin_handlers
import ed25519
import fairplay
import matchmaking
import progression
import ranked_handlers
import server_handlers
import service_ops
import social_handlers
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
        logger = getattr(self.server, "logger", None)
        if self.server.verbose:
            if logger is not None:
                logger.info(service_ops.redact(fmt % args), extra={"client": self.address_string()})
            else:
                sys.stderr.write("%s %s\n" % (self.address_string(), service_ops.redact(fmt % args)))

    def log_request(self, code="-", size="-"):
        if not self.server.verbose:
            return
        logger = getattr(self.server, "logger", None)
        if logger is None:
            return
        try:
            path = service_ops.redact(self.path.split("?", 1)[0])
        except Exception:
            path = ""
        status = int(code) if str(code).isdigit() else str(code)
        logger.info("request", extra={
            "client": self.address_string(), "method": getattr(self, "command", ""),
            "path": path, "status": status,
        })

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

    def client_ip(self):
        return self.client_address[0] if self.client_address else ""

    def require_account(self):
        acc = self.auth_account()
        if acc is None:
            self.fail(401, "Your sign-in has run out: sign in again.", "signed_out")
            return None
        if self.store.is_banned(acc):
            reason = str(acc.get("ban_reason", "") or "no reason given")
            self.fail(403, "This account is banned: " + reason, "banned")
            return None
        return acc

    def rate_guard(self, scope, key):
        limit, window = self.store.rate_limits.get(scope, (0, 0))
        if limit <= 0:
            return True
        if not self.store.rate_allowed(scope, key, limit, window):
            self.send_json(429, {"ok": False, "error": "Too many requests. Wait a moment and try again.", "code": "rate_limited"},
                           extra_headers={"Retry-After": str(max(1, int(window)))})
            return False
        return True

    # -- dispatch ----------------------------------------------------------
    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def dispatch(self, method):
        path = self.path.split("?", 1)[0]
        self.store.request_count = int(getattr(self.store, "request_count", 0)) + 1
        try:
            body = self.read_json() if method == "POST" else {}
        except ValueError as exc:
            self.fail(400, str(exc))
            return
        try:
            with self.store.lock:
                self.route(method, path, body)
        except Exception as exc:  # keep the service alive; log the cause
            self.store.error_count = int(getattr(self.store, "error_count", 0)) + 1
            logger = getattr(self.server, "logger", None)
            if logger is not None:
                logger.error("internal error on %s %s: %r" % (method, path, exc),
                             extra={"client": self.address_string(), "method": method, "path": path, "status": 500})
            else:
                sys.stderr.write("error on %s %s: %s\n" % (method, path, service_ops.redact(repr(exc))))
            try:
                self.fail(500, "The Frontborne service hit an internal error.")
            except Exception:
                pass

    def route(self, method, path, body):
        if path == "/" and method == "GET":
            self.send_json(200, {"service": "Frontborne online service", "version": 1, "status": "ok"})
            return
        if path in ("/v1/health", "/v1/ready", "/healthz") and method == "GET":
            self.handle_health()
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
            account_key = str(body.get("username", "")).strip().lower() or ip
            if not self.rate_guard("login_account", account_key):
                return
            self.handle_sign_in(body)
            return
        if path.startswith("/v1/admin/") and method in ("GET", "POST"):
            admin_handlers.handle_admin(self, method, path, body)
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
                if not self.rate_guard("leaderboard", acc["id"]) or not self.rate_guard("leaderboard_ip", ip):
                    return
                ranked_handlers.handle_ranked_leaderboard(self)
            elif path == "/v1/ranked/queue" and method == "POST":
                if not self.rate_guard("queue", acc["id"]) or not self.rate_guard("queue_ip", ip):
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
    def handle_health(self):
        s = self.store
        t = now()
        cutoff = t - HEARTBEAT_SECONDS
        try:
            sessions_active = sum(1 for sess in s.db["sessions"].values()
                                  if t - int(sess.get("last_seen", 0) or 0) <= SESSION_SECONDS)
        except Exception:
            sessions_active = 0
        servers_online = sum(1 for srv in s.db["servers"].values()
                             if int(srv.get("last_seen", 0) or 0) >= cutoff)
        try:
            db_bytes = s.db_file.stat().st_size if s.db_file.exists() else 0
        except OSError:
            db_bytes = 0
        self.send_json(200, {
            "ok": True,
            "status": "ok",
            "service": "Frontborne online service",
            "version": 2,
            "time": t,
            "uptime_seconds": int(max(0.0, time.time() - float(getattr(s, "started_at", time.time())))),
            "registration_open": bool(s.registration_open),
            "schema": int(s.db.get("schema", 1) or 1),
            "counts": {
                "accounts": len(s.db.get("accounts", {})),
                "sessions_active": sessions_active,
                "servers_online": servers_online,
                "ranked_queue": len(s.db.get("ranked_queue", [])),
                "quick_queue": len(s.db.get("quick_queue", [])),
                "match_reports": len(s.db.get("match_reports", {})),
            },
            "storage": {"db_bytes": int(db_bytes)},
            "metrics": {"requests": int(getattr(s, "request_count", 0)),
                        "errors": int(getattr(s, "error_count", 0))},
        })

    def handle_status(self):
        s = self.store
        self.send_json(200, {
            "service": "Frontborne online service",
            "version": 2,
            "schema": int(s.db.get("schema", 1) or 1),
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
        return account_api.handle_register(self, body)

    def new_session(self, acc, body=None):
        s = self.store
        t = now()
        # Drop sessions that already ran out so the table cannot grow without limit.
        expired = [tok for tok, ss in s.db["sessions"].items()
                   if t - int(ss.get("last_seen", 0) or 0) > SESSION_SECONDS]
        for tok in expired:
            s.db["sessions"].pop(tok, None)
        token = secrets.token_urlsafe(32)
        s.db["sessions"][token] = {"account": acc["id"], "last_seen": t, "platform": str((body or {}).get("platform", ""))[:32]}
        acc["last_seen"] = t
        # Drop old sessions of this account if many pile up.
        mine = [(tok, ss.get("last_seen", 0)) for tok, ss in s.db["sessions"].items() if int(ss["account"]) == acc["id"]]
        if len(mine) > 12:
            mine.sort(key=lambda x: x[1])
            for tok, _ in mine[:-12]:
                s.db["sessions"].pop(tok, None)
        s.notify_friends(acc["id"])
        return token

    def handle_sign_in(self, body):
        return account_api.handle_sign_in(self, body)

    def handle_session_end(self):
        return account_api.handle_session_end(self)
    def handle_account_path(self, method, path, body, acc):
        return account_api.handle_account_path(self, method, path, body, acc)


    def handle_poll(self, body, acc):
        return account_api.handle_poll(self, body, acc)
    def handle_friends(self, method, body, acc):
        return social_handlers.handle_friends(self, method, body, acc)
    def handle_whisper(self, body, acc):
        return social_handlers.handle_whisper(self, body, acc)
    def add_mail(self, target, sender, text, system=False):
        return social_handlers.add_mail(self, target, sender, text, system=False)
    def mailbox_for(self, acc):
        return social_handlers.mailbox_for(self, acc)
    def handle_mail(self, method, body, acc):
        return social_handlers.handle_mail(self, method, body, acc)
    def handle_mail_send(self, body, acc):
        return social_handlers.handle_mail_send(self, body, acc)
    def handle_invite(self, body, acc):
        return social_handlers.handle_invite(self, body, acc)
    def handle_join_friend(self, body, acc):
        return social_handlers.handle_join_friend(self, body, acc)
    def handle_clan(self, method, body, acc):
        return social_handlers.handle_clan(self, method, body, acc)

    def verify_server_request(self, path, body):
        return server_handlers.verify_server_request(self, path, body)
    def handle_server_redeem(self, body):
        return server_handlers.handle_server_redeem(self, body)
    def handle_server(self, path, body):
        return server_handlers.handle_server(self, path, body)
    def handle_thispc(self, acc, body):
        return server_handlers.handle_thispc(self, acc, body)
    def handle_ticket(self, acc, body):
        return server_handlers.handle_ticket(self, acc, body)

def install_server_list_response():
    original_route = Handler.route

    def route(self, method, path, body):
        if path == "/v1/servers" and method == "GET":
            acc = self.auth_account()
            if acc is None:
                self.fail(401, "Your sign-in has run out: sign in again.", "signed_out")
                return
            if self.store.is_banned(acc):
                self.fail(403, "This account is banned: " + str(acc.get("ban_reason", "") or "no reason given"), "banned")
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

    def __init__(self, address, store, verbose=False, logger=None):
        self.store = store
        self.verbose = verbose
        self.logger = logger or logging.getLogger("frontborne")
        super().__init__(address, Handler)


def make_service(host, port, data_dir, register_code="frontborne", registration_open=True, verbose=False, ranked_dev_bots=False, rate_limits=None, logger=None):
    store = Store(data_dir, register_code=register_code, registration_open=registration_open)
    store.ranked_dev_bots = bool(ranked_dev_bots)
    if rate_limits:
        store.rate_limits.update(rate_limits)
    return Service((host, port), store, verbose=verbose, logger=logger)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Frontborne online service")
    parser.add_argument("--host", default=os.environ.get("FRONTBORNE_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("FRONTBORNE_PORT", "8787") or "8787"))
    parser.add_argument("--data", default=os.environ.get("FRONTBORNE_DATA", str(Path(__file__).resolve().parent / "data")))
    parser.add_argument("--register-code", default=os.environ.get("FRONTBORNE_REGISTER_CODE", "frontborne"))
    parser.add_argument("--open-registration", action="store_true", default=True)
    parser.add_argument("--closed-registration", dest="open_registration", action="store_false")
    parser.add_argument("--ranked-dev-bots", action="store_true",
                        default=os.environ.get("FRONTBORNE_RANKED_DEV_BOTS", "").strip().lower() in ("1", "true", "yes", "on"),
                        help="Allow ranked solo queue to fill the opponent with a dev bot (testing only)")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--env", choices=("dev", "prod"), default=os.environ.get("FRONTBORNE_ENV", "dev").strip().lower() or "dev",
                        help="Deployment mode. prod refuses the default registration code (also env FRONTBORNE_ENV)")
    parser.add_argument("--allow-default-code", action="store_true",
                        help="Prod only: explicitly allow the default registration code (not recommended)")
    parser.add_argument("--log-file", default=os.environ.get("FRONTBORNE_LOG_FILE", ""),
                        help="Write rotating JSON logs (5 MB x 5) to this file (also env FRONTBORNE_LOG_FILE)")
    parser.add_argument("--backup", metavar="FILE", default="",
                        help="Zip the data folder into FILE and exit")
    parser.add_argument("--restore", metavar="FILE", default="",
                        help="Validate FILE (a --backup zip) and restore its database into --data, then exit")
    parser.add_argument("--reset-token", metavar="USERNAME", default="",
                        help="Print a signed 15-minute password-reset code for USERNAME, then exit")
    args = parser.parse_args(argv)
    if args.backup:
        ok, text = service_ops.backup_data(args.data, args.backup)
        print(text, flush=True)
        return 0 if ok else 1
    if args.restore:
        ok, text = service_ops.restore_data(args.data, args.restore)
        print(text, flush=True)
        return 0 if ok else 1
    default_code = args.register_code in ("", "frontborne")
    loopback = args.host in ("127.0.0.1", "localhost", "::1")
    if args.env == "prod" and default_code and not args.allow_default_code:
        print("ERROR: prod needs a custom --register-code / FRONTBORNE_REGISTER_CODE (or --allow-default-code).", file=sys.stderr)
        return 2
    logger = service_ops.setup_logging(args.log_file, verbose=not args.quiet)
    if not loopback and default_code:
        print("WARNING: listening on %s with the default server register code. Set --register-code for any real deployment." % args.host, flush=True)
    store = Store(args.data, register_code=args.register_code, registration_open=args.open_registration)
    store.ranked_dev_bots = bool(args.ranked_dev_bots)
    if args.reset_token:
        acc = store.find_account(args.reset_token)
        if not acc:
            print("No account has that username: %s" % args.reset_token, file=sys.stderr)
            return 1
        print(progression.make_reset_token(store, acc), flush=True)
        return 0
    httpd = Service((args.host, args.port), store, verbose=not args.quiet, logger=logger)
    print("Frontborne service on http://%s:%d/ (data: %s, env: %s)" % (args.host, httpd.server_address[1], store.dir, args.env), flush=True)
    print("Signing key id %d: %s" % (store.key_id, store.pub.hex()), flush=True)
    print("Dedicated server register code: %s" % ("off" if not args.register_code else ("default" if default_code else "set")), flush=True)
    print("Ranked dev bot fill: %s" % ("on" if store.ranked_dev_bots else "off"), flush=True)
    if args.log_file:
        print("Log file: %s" % args.log_file, flush=True)
    logger.info("service started", extra={"status": "startup"})

    def _stop(signum, frame):
        logger.info("shutdown requested (signal %d)" % int(signum))
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    for sig in (signal.SIGINT, getattr(signal, "SIGTERM", None)):
        if sig is None:
            continue
        try:
            signal.signal(sig, _stop)
        except (ValueError, OSError):
            pass
    try:
        httpd.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        try:
            store.save()
        except OSError as exc:
            logger.error("final save failed: %s" % service_ops.redact(repr(exc)))
        logger.info("service stopped")
        print("Stopping.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
