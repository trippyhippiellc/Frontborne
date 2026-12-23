"""Server-side handlers for the Frontborne service: signed server requests,
registration, heartbeat/presence/profile/report dispatch, This PC servers and join tickets.

They take the handler instance as `h` and are bound back onto Handler in
frontborne_service.py.
"""
import base64
import hashlib
import hmac

import ed25519
import progression
import ranked_handlers
from store import HEARTBEAT_SECONDS, now

MAX_THISPC_PER_ACCOUNT = 16


def _int(value, default=0, low=None, high=None):
    try:
        number = int(value if value is not None else default)
    except (TypeError, ValueError):
        number = int(default)
    if low is not None and number < low:
        number = low
    if high is not None and number > high:
        number = high
    return number

# -- server endpoints --------------------------------------------------

def verify_server_request(h, path, body):
    s = h.store
    sid_s = h.headers.get("X-TVAS-Server", "")
    try:
        sid = int(sid_s)
    except ValueError:
        h.fail(401, "Missing server id.")
        return False
    server = s.db["servers"].get(str(sid))
    if not server:
        h.fail(401, "This server is not registered.")
        return False
    pubhex = server.get("pubkey", "")
    sig_text = h.headers.get("X-TVAS-Sig", "")
    t_text = h.headers.get("X-TVAS-Time", "")
    nonce = h.headers.get("X-TVAS-Nonce", "")
    try:
        pub = bytes.fromhex(pubhex)
        sig = base64.b64decode(sig_text)
        t_num = int(t_text)
    except Exception:
        h.fail(401, "Bad server signature headers.")
        return False
    if abs(now() - t_num) > 600 or len(nonce) < 8:
        h.fail(401, "Server request time or nonce is not valid.")
        return False
    # The service handler has already consumed the body stream; use a copy from the raw path.
    raw = h.server_body_cache
    sha = hashlib.sha256(raw).hexdigest()
    message = ("\n".join([h.command, path, t_text, nonce, sha])).encode("utf-8")
    if not ed25519.verify(message, sig, pub):
        h.fail(403, "Server request signature did not check out.")
        return False
    # A signed request is good once: the same nonce again is a replay.
    if s.nonce_used(sid, nonce):
        h.fail(401, "Server request nonce was already used.")
        return False
    h.server_id_authed = sid
    return True

def handle_server_redeem(h, body):
    s = h.store
    code = str(body.get("code", "")).strip()
    pubkey = str(body.get("pubkey", "")).strip().lower()
    if not s.register_code or not hmac.compare_digest(code, str(s.register_code)):
        h.fail(403, "That registration code is not right.")
        return
    try:
        if len(bytes.fromhex(pubkey)) != 32:
            raise ValueError
    except ValueError:
        h.fail(400, "The server public key is not valid.")
        return
    # Reuse the registration when the same key asks again.
    for server in s.db["servers"].values():
        if server.get("pubkey") == pubkey and server.get("code_registered"):
            h.send_json(200, {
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
    h.send_json(200, {"server_id": sid, "name": server["name"], "owner": server["owner_name"]})

def handle_server(h, path, body):
    s = h.store
    sid = h.server_id_authed
    server = s.db["servers"].get(str(sid))
    if not server:
        h.fail(401, "This server is not registered.")
        return
    if not h.rate_guard("server", sid):
        return
    if path == "/v1/server/report" and not h.rate_guard("report", sid):
        return
    ip = h.client_address[0] if h.client_address else ""
    if path == "/v1/server/heartbeat":
        server["last_seen"] = now()
        server["name"] = str(body.get("name", server.get("name", "Frontborne Server")))[:48]
        server["motd"] = str(body.get("motd", ""))[:200]
        server["region"] = str(body.get("region", ""))[:24]
        server["description"] = str(body.get("description", server.get("description", "")))[:200]
        server["port"] = _int(body.get("port", server.get("port", 27240)), 27240, 1, 65535)
        addr = str(body.get("public_address", "") or "").strip()[:128]
        server["address"] = addr or ip or "127.0.0.1"
        server["players"] = _int(body.get("players", 0), 0, 0, 1024)
        server["slots"] = _int(body.get("slots", 0), 0, 0, 1024)
        server["locked"] = bool(body.get("locked", False))
        server["listed"] = bool(body.get("listed", True))
        server["min_rank"] = _int(body.get("min_rank", 0), 0, 0, 100000)
        server["manifest"] = str(body.get("manifest", ""))[:80]
        server["pack_bytes"] = _int(body.get("pack_bytes", 0), 0, 0, 10 ** 12)
        server["build"] = _int(body.get("build", 0), 0, 0, 10 ** 9)
        server["map"] = str(body.get("map", server.get("map", "")))[:32]
        server["mode"] = str(body.get("mode", server.get("mode", "")))[:24]
        server["state"] = str(body.get("state", server.get("state", "")))[:12]
        code = "".join(ch for ch in str(body.get("join_code", server.get("join_code", ""))).upper() if ch.isalnum())[:8]
        if code:
            server["join_code"] = code
        listed = bool(server["listed"])
        why = "" if listed else "listed is off"
        s.save()
        h.send_json(200, {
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
        h.send_json(200, {"ok": True})
        return
    if path == "/v1/server/profile":
        try:
            aid = int(body.get("account", 0) or 0)
        except (TypeError, ValueError):
            aid = 0
        acc = s.db["accounts"].get(str(aid))
        if not acc:
            h.fail(404, "That account does not exist on this Frontborne service.")
            return
        h.send_json(200, progression.me_for_server(s, acc))
        return
    if path == "/v1/server/report":
        ranked_handlers.handle_ranked_report(h, body, sid)
        return
    if path == "/v1/server/tvshop":
        h.send_json(404, {"error": "The Frontborne service has no shop configuration."})
        return
    if path == "/v1/server/reach-jobs":
        h.send_json(200, {"jobs": []})
        return
    if path in ("/v1/server/reach-results", "/v1/server/report-player", "/v1/server/sale", "/v1/server/sellback"):
        h.send_json(200, {"ok": True})
        return
    h.send_json(200, {"ok": True})

# -- client extras -----------------------------------------------------

def handle_thispc(h, acc, body):
    s = h.store
    pubkey = str(body.get("pubkey", "")).strip().lower()
    try:
        if len(bytes.fromhex(pubkey)) != 32:
            raise ValueError
    except ValueError:
        h.fail(400, "The local server public key is not valid.")
        return
    aid = int(acc["id"])
    # The same This PC key signs in again: reuse its id instead of making a new server record.
    for existing in s.db["servers"].values():
        if existing.get("this_pc") and int(existing.get("owner", 0) or 0) == aid and existing.get("pubkey") == pubkey:
            existing["name"] = acc["code_name"] + "'s server"
            existing["owner_name"] = acc["code_name"]
            h.send_json(200, {"server_id": int(existing["id"]), "ok": True})
            return
    mine = [srv for srv in s.db["servers"].values()
            if srv.get("this_pc") and int(srv.get("owner", 0) or 0) == aid]
    if len(mine) >= MAX_THISPC_PER_ACCOUNT:
        cutoff = now() - HEARTBEAT_SECONDS
        stale = [srv for srv in mine if int(srv.get("last_seen", 0) or 0) < cutoff]
        if stale:
            stale.sort(key=lambda srv: int(srv.get("last_seen", 0) or 0))
            for srv in stale[:max(1, len(mine) - MAX_THISPC_PER_ACCOUNT + 1)]:
                s.db["servers"].pop(str(srv["id"]), None)
        mine = [srv for srv in s.db["servers"].values()
                if srv.get("this_pc") and int(srv.get("owner", 0) or 0) == aid]
    if len(mine) >= MAX_THISPC_PER_ACCOUNT:
        h.fail(409, "Too many local servers are registered for this account. Stop a few old ones first.")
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
    h.send_json(200, {"server_id": sid, "ok": True})

def handle_ticket(h, acc, body):
    s = h.store
    try:
        sid = int(body.get("server", 0) or 0)
    except (TypeError, ValueError):
        sid = 0
    server = s.db["servers"].get(str(sid))
    if not server:
        h.fail(404, "That server is not registered with this Frontborne service.")
        return
    h.send_json(200, {"ticket": s.ticket(acc, sid), "blocked_packs": []})
