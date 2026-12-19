"""Friends-only join codes and reconnect grace (Round 14).

A host's game asks for a short join code for its hosted match (POST /v1/joincode). Friends type
the code on the Servers screen; the service turns it into the match's address, port, name, map,
mode and state, and a fresh join ticket (POST /v1/joincode/redeem). A redeem also opens a short
reconnect window: the same account can ask again for a new ticket and the match details while
the server is still heartbeating (POST /v1/joincode/reconnect). When the host stops, its game
closes the code (POST /v1/joincode/close); a code that runs out or whose server stops
heartbeating answers with a clear reason.

Only the Python 3 standard library is used.
"""
import secrets
from store import HEARTBEAT_SECONDS, now

JOINCODE_SECONDS = 12 * 3600
RECONNECT_GRACE = 45
CODE_LENGTH = 5
# Letters and digits that are hard to mix up when read out loud (no 0/O, 1/I/L).
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def normalize_code(value):
    text = "".join(ch for ch in str(value or "").strip().upper() if ch.isalnum())
    return text[:8]


def new_code(store):
    for _ in range(64):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if code not in store.db["joincodes"]:
            return code
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


def _reconnect_key(account_id, server_id):
    return "%d:%d" % (int(account_id), int(server_id))


def server_payload(store, server):
    entry = store.listed_server(server)
    entry["state"] = str(server.get("state", "") or "")
    entry["join_code"] = str(server.get("join_code", "") or "")
    return entry


def live_server(store, server_id):
    server = store.db["servers"].get(str(server_id))
    if not server or not server.get("address"):
        return None
    if int(server.get("last_seen", 0) or 0) < now() - HEARTBEAT_SECONDS:
        return None
    return server


def handle_joincode_create(h, acc, body):
    s = h.store
    try:
        sid = int(body.get("server", 0) or 0)
    except (TypeError, ValueError):
        sid = 0
    server = s.db["servers"].get(str(sid))
    if not server:
        h.fail(404, "That match is not registered with this Frontborne service.")
        return
    if int(server.get("owner", 0) or 0) != int(acc["id"]):
        h.fail(403, "Only the host can make a join code for that match.")
        return
    for old, rec in list(s.db["joincodes"].items()):
        if int(rec.get("server", 0) or 0) == sid:
            s.db["joincodes"].pop(old, None)
    code = new_code(s)
    rec = {
        "code": code, "server": sid, "owner": int(acc["id"]),
        "created": now(), "expires": now() + JOINCODE_SECONDS,
        "listed": bool(server.get("listed", False)),
    }
    s.db["joincodes"][code] = rec
    s.save()
    h.send_json(200, {"ok": True, "code": code, "server": sid,
                      "expires": rec["expires"], "listed": rec["listed"]})


def _lookup_code(h, raw):
    s = h.store
    code = normalize_code(raw)
    if len(code) < 4:
        h.fail(400, "Type the join code the host gave you (4 to 6 letters or digits).")
        return None, None
    rec = s.db["joincodes"].get(code)
    if not rec:
        h.fail(404, "That join code is not right. Check the letters and digits.")
        return None, None
    if int(rec.get("expires", 0) or 0) <= now():
        s.db["joincodes"].pop(code, None)
        s.save()
        h.fail(410, "That join code has run out. Ask the host for a new one.")
        return None, None
    return code, rec


def handle_joincode_redeem(h, acc, body):
    s = h.store
    code, rec = _lookup_code(h, body.get("code", ""))
    if not rec:
        return
    sid = int(rec.get("server", 0) or 0)
    server = live_server(s, sid)
    if not server:
        h.fail(410, "That match is not running any more. Ask the host to host it again.")
        return
    until = now() + RECONNECT_GRACE
    s.db["reconnects"][_reconnect_key(acc["id"], sid)] = {
        "account": int(acc["id"]), "server": sid, "code": code,
        "at": now(), "until": until,
    }
    s.save()
    h.send_json(200, {
        "ok": True, "server": server_payload(s, server),
        "ticket": s.ticket(acc, sid),
        "reconnect_until": until, "reconnect_grace": RECONNECT_GRACE,
    })


def handle_joincode_reconnect(h, acc, body):
    s = h.store
    sid = 0
    try:
        sid = int(body.get("server", 0) or 0)
    except (TypeError, ValueError):
        sid = 0
    if not sid and body.get("code"):
        rec = s.db["joincodes"].get(normalize_code(body.get("code", "")))
        if rec:
            sid = int(rec.get("server", 0) or 0)
    if not sid:
        h.fail(400, "Say which match you want to rejoin.")
        return
    rec = s.db["reconnects"].get(_reconnect_key(acc["id"], sid))
    if not rec:
        h.fail(404, "You have no match to rejoin.")
        return
    left = int(rec.get("until", 0) or 0) - now()
    if left <= 0:
        s.db["reconnects"].pop(_reconnect_key(acc["id"], sid), None)
        s.save()
        h.fail(410, "The reconnect window has closed. Join again with the join code.")
        return
    server = live_server(s, sid)
    if not server:
        h.fail(410, "That match is not running any more. Returned to the menu.")
        return
    h.send_json(200, {
        "ok": True, "server": server_payload(s, server),
        "ticket": s.ticket(acc, sid),
        "reconnect_until": int(rec.get("until", 0)), "grace_left": left,
    })


def handle_joincode_close(h, acc, body):
    s = h.store
    try:
        sid = int(body.get("server", 0) or 0)
    except (TypeError, ValueError):
        sid = 0
    server = s.db["servers"].get(str(sid))
    if not server:
        h.fail(404, "That match is not registered with this Frontborne service.")
        return
    if int(server.get("owner", 0) or 0) != int(acc["id"]):
        h.fail(403, "Only the host can close that join code.")
        return
    for code, rec in list(s.db["joincodes"].items()):
        if int(rec.get("server", 0) or 0) == sid:
            s.db["joincodes"].pop(code, None)
    for key, rec in list(s.db["reconnects"].items()):
        if int(rec.get("server", 0) or 0) == sid:
            s.db["reconnects"].pop(key, None)
    s.save()
    h.send_json(200, {"ok": True})


def install_joincode_routes():
    """Add the join code routes and handler methods to the service Handler (Round 14)."""
    import frontborne_service as svc
    handler = svc.Handler
    if getattr(handler, "_joincode_routes", False):
        return
    handler._joincode_routes = True
    handler.handle_joincode_create = handle_joincode_create
    handler.handle_joincode_redeem = handle_joincode_redeem
    handler.handle_joincode_reconnect = handle_joincode_reconnect
    handler.handle_joincode_close = handle_joincode_close
    original_route = handler.route

    def route(self, method, path, body):
        if path in ("/v1/joincode", "/v1/joincode/create", "/v1/joincode/redeem", "/v1/joincode/reconnect", "/v1/joincode/close") and method == "POST":
            acc = self.require_account()
            if acc is None:
                return
            if not self.rate_guard("joincode", acc["id"]):
                return
            if path in ("/v1/joincode", "/v1/joincode/create"):
                self.handle_joincode_create(acc, body)
            elif path == "/v1/joincode/redeem":
                self.handle_joincode_redeem(acc, body)
            elif path == "/v1/joincode/reconnect":
                self.handle_joincode_reconnect(acc, body)
            else:
                self.handle_joincode_close(acc, body)
            return
        original_route(self, method, path, body)

    handler.route = route
