"""Social handlers for the Frontborne service: friends, whispers, mail, invites, clans.

These functions were moved out of frontborne_service.py; they take the handler
instance as `h` and are bound back onto Handler in frontborne_service.py.
"""
import datetime

from store import CLAN_RE, clean_mark, now


def _blocked(store, first_id, second_id):
    """True when either account has blocked the other."""
    first = store.db["relations"].get(str(first_id), {}) or {}
    second = store.db["relations"].get(str(second_id), {}) or {}
    return first.get(str(second_id)) == "blocked" or second.get(str(first_id)) == "blocked"


def muted(acc):
    try:
        return int(acc.get("muted_until", 0) or 0) > now()
    except (TypeError, ValueError):
        return False


def _mute_text(acc):
    left = max(1, int(acc.get("muted_until", 0) or 0) - now())
    return "You are muted for another %d seconds." % left

def handle_friends(h, method, body, acc):
    s = h.store
    aid = acc["id"]
    rels = s.db["relations"].setdefault(str(aid), {})
    if method == "GET":
        h.send_json(200, s.friend_entries(acc))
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
            h.send_json(200, {**s.friend_entries(acc), "ok": False, "text": "No soldier has that code name."})
            return
        tid = target["id"]
        orel = other_rels(tid)
        if rels.get(str(tid)) == "blocked" or orel.get(str(aid)) == "blocked":
            h.send_json(200, {**s.friend_entries(acc), "ok": False, "text": "That soldier cannot be added."})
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
        elif _blocked(s, aid, target["id"]):
            ok, reply_text = False, "That soldier cannot be added."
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
    h.send_json(200, out)

def handle_whisper(h, body, acc):
    s = h.store
    target = s.find_account(str(body.get("to", "")).strip())
    text = str(body.get("text", "")).strip()[:240]
    if not target or target["id"] == acc["id"]:
        h.send_json(200, {"ok": False, "text": "No soldier has that code name."})
        return
    if not text:
        h.send_json(200, {"ok": False, "text": "Write a message first."})
        return
    if muted(acc):
        h.send_json(200, {"ok": False, "text": _mute_text(acc)})
        return
    if _blocked(s, acc["id"], target["id"]):
        h.send_json(200, {"ok": False, "text": "That soldier cannot be messaged."})
        return
    if s.online(target["id"]):
        s.add_event(target["id"], "whisper", {"from": acc["code_name"], "text": text, "role": 0})
        s.save()
        h.send_json(200, {"ok": True, "to": target["code_name"], "text": "Whisper sent to " + target["code_name"] + "."})
    else:
        h.add_mail(target, acc, text, system=False)
        s.save()
        h.send_json(200, {"ok": True, "to": target["code_name"], "text": target["code_name"] + " is away: left in their inbox."})

def add_mail(h, target, sender, text, system=False):
    s = h.store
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

def mailbox_for(h, acc):
    s = h.store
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

def handle_mail(h, method, body, acc):
    s = h.store
    if method == "GET":
        h.send_json(200, h.mailbox_for(acc))
        return
    op = str(body.get("op", "")).strip().lower()
    try:
        mid = int(body.get("id", 0) or 0)
    except (TypeError, ValueError):
        out = h.mailbox_for(acc)
        out.update({"ok": False, "text": "That mail id is not valid."})
        h.send_json(200, out)
        return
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
        out = h.mailbox_for(acc)
        out.update({"ok": False, "text": "That inbox action is not known."})
        h.send_json(200, out)
        return
    s.save()
    out = h.mailbox_for(acc)
    out.update({"ok": True, "text": "", "me": s.me(acc)})
    h.send_json(200, out)

def handle_mail_send(h, body, acc):
    s = h.store
    target = s.find_account(str(body.get("to", "")).strip())
    text = str(body.get("text", "")).strip()[:500]
    if not target:
        h.send_json(200, {"ok": False, "text": "No soldier has that code name."})
        return
    if target["id"] == acc["id"]:
        h.send_json(200, {"ok": False, "text": "You cannot send a message to yourself."})
        return
    if not text:
        h.send_json(200, {"ok": False, "text": "Write a message first."})
        return
    if muted(acc):
        h.send_json(200, {"ok": False, "text": _mute_text(acc)})
        return
    if _blocked(s, acc["id"], target["id"]):
        h.send_json(200, {"ok": False, "text": "That soldier cannot be messaged."})
        return
    h.add_mail(target, acc, text)
    s.save()
    h.send_json(200, {"ok": True, "text": "Message sent to " + target["code_name"] + "."})

# -- social: invites ---------------------------------------------------

def handle_invite(h, body, acc):
    s = h.store
    target = s.find_account(str(body.get("code_name", "")).strip())
    if not target or target["id"] == acc["id"]:
        h.send_json(200, {"ok": False, "text": "No soldier has that code name."})
        return
    if not s.online(target["id"]):
        h.send_json(200, {"ok": False, "text": target["code_name"] + " is not online."})
        return
    if target.get("invites", True) is False:
        h.send_json(200, {"ok": False, "text": target["code_name"] + " does not take invitations."})
        return
    if _blocked(s, acc["id"], target["id"]):
        h.send_json(200, {"ok": False, "text": "That soldier cannot be invited."})
        return
    try:
        sid = int(body.get("server", 0) or 0)
    except (TypeError, ValueError):
        sid = 0
    server = s.db["servers"].get(str(sid))
    if not server:
        h.send_json(200, {"ok": False, "text": "That server is not registered."})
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
    h.send_json(200, {"ok": True, "text": "Invitation sent to " + target["code_name"] + "."})

def handle_join_friend(h, body, acc):
    s = h.store
    target = s.find_account(str(body.get("code_name", "")).strip())
    if not target or not s.online(target["id"]):
        h.send_json(200, {"ok": False, "text": "That friend is not online."})
        return
    pres = s.account_presence(target["id"])
    sid = int(pres.get("server", 0) or 0)
    server = s.db["servers"].get(str(sid))
    if not server or not int(pres.get("room", 0) or 0):
        h.send_json(200, {"ok": False, "text": "That friend is not in a room now."})
        return
    h.send_json(200, {
        "ok": True,
        "friend": target["code_name"],
        "server": s.listed_server(server),
        "channel": int(pres.get("channel", 0) or 0),
        "room": int(pres.get("room", 0) or 0),
    })

# -- social: clans -----------------------------------------------------

def handle_clan(h, method, body, acc):
    s = h.store
    aid = acc["id"]
    if method == "GET":
        h.send_json(200, s.clan_state(acc))
        return
    op = str(body.get("op", "")).strip().lower()
    cid, clan = s.account_clan(aid)
    ok, text = True, ""

    def reply():
        s.save()
        h.send_json(200, {"ok": ok, "text": text, "state": s.clan_state(acc), "me": s.me(acc)})

    def my_rank():
        if clan is None:
            return 0
        m = clan["members"].get(str(aid), {"rank": 0})
        return int(m["rank"] if isinstance(m, dict) else m)

    def target_account():
        return s.find_account(str(body.get("code_name", "")).strip())

    if op == "create":
        if clan is not None:
            h.fail(400, "You are already in a clan.")
            return
        name = str(body.get("name", "")).strip()
        if not CLAN_RE.match(name):
            h.fail(400, "Clan name must be 2 to 12 letters, digits, spaces, '_' or '-'.")
            return
        if any(c["name"].lower() == name.lower() for c in s.db["clans"].values()):
            h.fail(409, "A clan with that name already exists.")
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
        elif muted(acc):
            ok, text = False, _mute_text(acc)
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
        h.send_json(200, reply_fail)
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
