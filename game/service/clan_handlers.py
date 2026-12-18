"""Clan endpoints for the Frontborne service (Handler mixin)."""

import datetime

from store import CLAN_RE, clean_mark, now


class ClanHandlers:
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
