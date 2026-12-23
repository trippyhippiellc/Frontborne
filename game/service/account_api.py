"""Account and session HTTP handlers for the Frontborne service.

Extracted from frontborne_service.py so the main service file stays small.
"""

import hashlib
import hmac
import secrets

import matchmaking
import progression
from store import NAME_RE, PBKDF2_ROUNDS, clean_mark, default_record, default_stats, now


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


def handle_sign_in(self, body):
    s = self.store
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    backoff_key = username.lower()
    wait = s.login_backoff(backoff_key)
    if wait > 0:
        secs = int(wait) + 1
        self.send_json(429, {"ok": False, "error": "Too many sign-in attempts. Try again in %d seconds." % secs, "code": "login_locked"},
                       extra_headers={"Retry-After": str(secs)})
        return
    acc = s.find_account(username)
    if not acc or not NAME_RE.match(username):
        s.login_failed(backoff_key)
        self.fail(401, "Wrong username or password.")
        return
    salt = bytes.fromhex(acc["salt"])
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    expected = bytes.fromhex(acc["hash"])
    if not hmac.compare_digest(actual, expected):
        s.login_failed(backoff_key)
        self.fail(401, "Wrong username or password.")
        return
    if s.is_banned(acc):
        reason = str(acc.get("ban_reason", "") or "no reason given")
        self.fail(403, "This account is banned: " + reason, "banned")
        return
    s.login_succeeded(backoff_key)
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
        # A password change invalidates old reset codes and every other signed-in session.
        acc["rev"] = int(acc.get("rev", 1)) + 1
        header = self.headers.get("Authorization", "")
        current = header[7:].strip() if header.lower().startswith("bearer ") else ""
        for tok in [t for t, sess in s.db["sessions"].items()
                    if int(sess.get("account", 0)) == int(acc["id"]) and t != current]:
            s.db["sessions"].pop(tok, None)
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
        if not self.rate_guard("social", acc["id"]) or not self.rate_guard("social_ip", self.client_ip()):
            return True
        self.handle_whisper(body, acc)
        return True
    if path == "/v1/mail":
        self.handle_mail(method, body, acc)
        return True
    if path == "/v1/mail/send" and method == "POST":
        if not self.rate_guard("social", acc["id"]) or not self.rate_guard("social_ip", self.client_ip()):
            return True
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
    if path == "/v1/report" and method == "POST":
        if not self.rate_guard("report_user", acc["id"]):
            return True
        target = s.find_account(str(body.get("code_name", body.get("name", ""))).strip())
        reason = str(body.get("reason", "")).strip()[:200]
        note = str(body.get("text", "")).strip()[:500]
        if not target or target["id"] == acc["id"]:
            self.send_json(200, {"ok": False, "text": "No soldier has that code name."})
            return True
        if not reason:
            self.fail(400, "Say why you are reporting that soldier.")
            return True
        rid = int(s.db.get("next_report", 1) or 1)
        s.db["next_report"] = rid + 1
        reports = s.db.setdefault("reports", [])
        reports.append({"id": rid, "from": int(acc["id"]), "from_name": acc["code_name"],
                        "target": int(target["id"]), "target_name": target["code_name"],
                        "reason": reason, "text": note, "time": now()})
        if len(reports) > 500:
            del reports[:-500]
        s.save()
        self.send_json(200, {"ok": True, "text": "Report sent to the staff.", "id": rid})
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
    if path == "/v1/challenges" and method == "GET":
        out = progression.challenges_payload(acc)
        out["ok"] = True
        out["now"] = now()
        self.send_json(200, out)
        return True
    if path == "/v1/challenges/claim" and method == "POST":
        if not self.rate_guard("challenge", acc["id"]) or not self.rate_guard("challenge_ip", self.client_ip()):
            return True
        ok, text, reward = progression.claim_challenge(s, acc, body.get("id", body.get("challenge", "")))
        if ok:
            self.send_json(200, {"ok": True, "text": text, "reward": reward, "me": s.me(acc)})
        else:
            self.fail(409 if "already" in text or "not complete" in text else 400, text)
        return True
    if path == "/v1/queue/quick" and method in ("POST", "GET"):
        if method == "GET":
            self.send_json(200, matchmaking.quick_queue_payload(s, acc["id"]))
            return True
        if not self.rate_guard("queue", acc["id"]) or not self.rate_guard("queue_ip", self.client_ip()):
            return True
        matchmaking.handle_quick_queue(self, acc, body)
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
        if not self.rate_guard("shop", acc["id"]) or not self.rate_guard("shop_ip", self.client_ip()):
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
                             "owned_attachments": list(acc.get("owned_attachments", [])),
                             "attachments": {code: dict(slots) for code, slots in acc.get("attachments", {}).items()},
                             "owned_camos": list(acc.get("owned_camos", [])),
                             "camos": dict(acc.get("camos", {})),
                             "owned_looks": list(acc.get("owned_looks", [])),
                             "look": str(acc.get("look", "LOOK01") or "LOOK01"),
                             "force": int(acc.get("force", 0)), "equipped_items": list(acc.get("equipped_items", [])),
                             "me": progression._account_me(s, acc)})
        return True
    if path == "/v1/loadout" and method == "POST":
        if not self.rate_guard("loadout", acc["id"]):
            return True
        weapons = body.get("weapons", body.get("loadout", body.get("slots")))
        ok, text = progression.save_loadout(s, acc, weapons, body.get("force"), body.get("equipped"), body.get("attachments"),
                                       body.get("camos"), body.get("look"))
        if ok:
            self.send_json(200, {"ok": True, "text": text, "loadout": list(acc["loadout"]),
                                 "attachments": {code: dict(slots) for code, slots in acc.get("attachments", {}).items()},
                                 "camos": dict(acc.get("camos", {})), "look": str(acc.get("look", "LOOK01") or "LOOK01"),
                                 "me": progression._account_me(s, acc)})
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
# Social and server handlers live in social_handlers.py and server_handlers.py;
# the thin methods below keep the Handler API and tests unchanged.
