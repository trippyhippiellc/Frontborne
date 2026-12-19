"""Account-path endpoints for the Frontborne service (Handler mixin).

Split from frontborne_service.py so the weapon attachment and loadout handling lives in a
focused module (same pattern as ranked_handlers.py). Handler inherits these methods.
"""

import hashlib
import hmac
import secrets

import challenges
import progression
from store import NAME_RE, PBKDF2_ROUNDS, clean_mark, default_record, default_stats


class AccountHandlers:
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
        if path == "/v1/challenges" and method == "GET":
            self.send_json(200, progression.challenges_payload(acc))
            return True
        if path == "/v1/challenges/claim" and method == "POST":
            cid = str(body.get("id", "")).strip()
            if cid not in challenges.BY_ID:
                self.fail(400, "That challenge is not in the rotation.")
                return True
            ok, text, reward = progression.claim_challenge(s, acc, cid)
            if ok:
                self.send_json(200, {"ok": True, "text": text, "reward": reward, "challenges": progression.challenges_payload(acc), "me": progression._account_me(s, acc)})
            else:
                self.fail(409, text)
            return True
        if path == "/v1/queue/quick" and method in ("POST", "GET"):
            import matchmaking
            if method == "GET":
                self.send_json(200, matchmaking.quick_queue_payload(s, acc["id"]))
            else:
                matchmaking.handle_quick_queue(self, acc, body)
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
