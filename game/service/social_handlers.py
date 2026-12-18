"""Social endpoints (friends, whisper, mail, invites) for the Frontborne service (Handler mixin)."""

from store import now


class SocialHandlers:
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
