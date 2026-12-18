"""Ranked HTTP handlers for the Frontborne service.

The pure rating/tier maths lives in ranked.py; these functions own the queue,
match assignment, leaderboard/profile views and signed ranked match reports.
They are mixed into Handler through frontborne_service.py.
"""

import secrets

import progression
import ranked
from store import HEARTBEAT_SECONDS, now


# -- ranked ------------------------------------------------------------
def ranked_record(h, aid):
    s = h.store
    key = str(int(aid))
    rec = ranked.normalise_record(s.db["ranked_records"].get(key))
    s.db["ranked_records"][key] = rec
    return rec
def ranked_profile_json(h, aid):
    s = h.store
    rec = ranked_record(h, aid)
    tier, division, label = ranked.tier_for(rec["rating"])
    history = []
    for h in reversed(rec.get("history", [])[-20:]):
        history.append({
            "match": int(h.get("match", 0) or 0),
            "result": str(h.get("result", "")),
            "delta": int(h.get("delta", 0) or 0),
            "rating": int(h.get("rating", rec["rating"]) or rec["rating"]),
            "opponent": int(h.get("opponent", 0) or 0),
            "time": int(h.get("time", 0) or 0),
        })
    return {
        "rating": rec["rating"],
        "best": rec["best"],
        "wins": rec["wins"],
        "losses": rec["losses"],
        "draws": rec["draws"],
        "matches": rec["matches"],
        "tier": tier,
        "division": division,
        "label": label,
        "history": history,
    }
def ranked_leaderboard_json(h):
    s = h.store
    rows = []
    for key, raw in s.db["ranked_records"].items():
        rec = ranked.normalise_record(raw)
        if rec["matches"] <= 0:
            continue
        acc = s.db["accounts"].get(str(key))
        if not acc:
            continue
        tier, _, label = ranked.tier_for(rec["rating"])
        rows.append({
            "account": int(key),
            "name": acc.get("code_name", ""),
            "rating": rec["rating"],
            "wins": rec["wins"],
            "losses": rec["losses"],
            "draws": rec["draws"],
            "label": label,
            "tier": tier,
        })
    rows.sort(key=lambda r: (-r["rating"], -r["wins"], r["losses"], r["name"].lower(), r["account"]))
    rows = rows[:100]
    for i, row in enumerate(rows):
        row["rank"] = i + 1
    return rows
def ranked_server_online(h, sid):
    s = h.store
    server = s.db["servers"].get(str(sid))
    if not server:
        return None
    if int(server.get("last_seen", 0) or 0) < now() - HEARTBEAT_SECONDS:
        return None
    return server
def ranked_match_payload(h, match, aid):
    s = h.store
    sid = int(match.get("server_id", 0) or 0)
    if sid > 0:
        server = s.db["servers"].get(str(sid), {})
        srv = {
            "id": sid,
            "name": server.get("name", "Frontborne Server"),
            "address": server.get("address", "127.0.0.1"),
            "port": int(server.get("port", 27240) or 27240),
            "local": False,
        }
    else:
        srv = {"id": 0, "name": "This PC", "address": "127.0.0.1", "port": 27240, "local": True}
    return {
        "id": int(match["id"]),
        "host": int(aid) == int(match.get("host_account", 0)),
        "room_title": match.get("room_title", ""),
        "room_password": match.get("room_password", ""),
        "bots": int(match.get("bots", 0) or 0),
        "dev_bots": bool(match.get("dev_bots", False)),
        "server": srv,
        "players": [{"name": p.get("name", ""), "team": int(p.get("team", 0))} for p in match.get("players", [])],
    }
def ranked_create_match(h, first, second, dev_bots):
    s = h.store
    mid = int(s.db.get("ranked_next_match", 1) or 1)
    s.db["ranked_next_match"] = mid + 1
    players = [{
        "account": int(first["account"]),
        "name": first.get("name", ""),
        "team": 0,
    }]
    bots = 1 if dev_bots else 0
    if second is not None:
        players.append({
            "account": int(second["account"]),
            "name": second.get("name", ""),
            "team": 1,
        })
        bots = 0
    match = {
        "id": mid,
        "server_id": int(first.get("server_id", 0) or 0),
        "players": players,
        "host_account": players[0]["account"],
        "room_title": "Ranked #%d" % mid,
        "room_password": secrets.token_hex(4),
        "bots": bots,
        "dev_bots": bool(dev_bots),
        "created": now(),
        "status": "assigned",
        "delivered": [],
    }
    s.db["ranked_matches"][str(mid)] = match
    return match
def ranked_matchmake(h):
    s = h.store
    queue = s.db["ranked_queue"]
    if not queue:
        return
    queue.sort(key=lambda e: (int(e.get("since", 0) or 0), int(e.get("account", 0) or 0)))
    allowed_bots = bool(getattr(s, "ranked_dev_bots", False))
    remaining = []
    by_server = {}
    changed = False
    for entry in queue:
        sid = int(entry.get("server_id", 0) or 0)
        wants_bots = bool(entry.get("dev_bots", False))
        if wants_bots:
            if allowed_bots and (sid == 0 or ranked_server_online(h, sid)):
                ranked_create_match(h, entry, None, True)
                changed = True
                continue
            remaining.append(entry)
            continue
        if sid <= 0:
            remaining.append(entry)
            continue
        if ranked_server_online(h, sid) is None:
            remaining.append(entry)
            continue
        by_server.setdefault(sid, []).append(entry)
    for sid, entries in by_server.items():
        entries.sort(key=lambda e: (int(e.get("since", 0) or 0), int(e.get("account", 0) or 0)))
        while len(entries) >= 2:
            first = entries.pop(0)
            second = entries.pop(0)
            ranked_create_match(h, first, second, False)
            changed = True
        remaining.extend(entries)
    changed = changed or len(remaining) != len(queue)
    s.db["ranked_queue"] = remaining
    if changed:
        s.save()
def ranked_queue_payload(h, aid):
    s = h.store
    aid = int(aid)
    for pos, entry in enumerate(s.db["ranked_queue"]):
        if int(entry.get("account", 0)) == aid:
            sid = int(entry.get("server_id", 0) or 0)
            bots = bool(entry.get("dev_bots", False))
            elapsed = max(0, now() - int(entry.get("since", now()) or now()))
            msg = "Searching for a ranked opponent."
            waiting_server = False
            if sid <= 0 and not bots:
                waiting_server = True
                msg = "Waiting for a listed dedicated server to be picked; none is selected yet."
            elif bots and not getattr(s, "ranked_dev_bots", False):
                msg = "Dev bot fill is off on this service; waiting for another player."
            elif sid > 0 and ranked_server_online(h, sid) is None:
                waiting_server = True
                msg = "Waiting for the ranked server to come back online."
            return {
                "ok": True,
                "state": "searching",
                "position": pos + 1,
                "size": len(s.db["ranked_queue"]),
                "elapsed": elapsed,
                "server_id": sid,
                "dev_bots": bots,
                "waiting_for_server": waiting_server,
                "message": msg,
            }
    # Not queued: an assigned match waiting to be delivered to this player?
    matches = sorted(s.db["ranked_matches"].values(), key=lambda m: int(m.get("id", 0) or 0))
    for match in matches:
        if match.get("status") != "assigned":
            continue
        players = match.get("players", [])
        if not any(int(p.get("account", 0)) == aid for p in players):
            continue
        delivered = match.setdefault("delivered", [])
        if aid in [int(x) for x in delivered]:
            continue
        delivered.append(aid)
        s.save()
        return {"ok": True, "state": "matched", "match": ranked_match_payload(h, match, aid)}
    return {"ok": True, "state": "idle"}
def handle_ranked_profile(h, acc):
    h.send_json(200, {"ok": True, "profile": ranked_profile_json(h, acc["id"])})
def handle_ranked_leaderboard(h):
    h.send_json(200, {"ok": True, "leaderboard": ranked_leaderboard_json(h), "time": now()})
def handle_ranked_queue(h, acc, body):
    s = h.store
    op = str(body.get("op", "status")).strip().lower()
    aid = int(acc["id"])
    if op == "join":
        try:
            sid = int(body.get("server_id", 0) or 0)
        except (TypeError, ValueError):
            sid = -1
        if sid < 0:
            h.fail(400, "That ranked server id is not valid.")
            return
        dev_bots = bool(body.get("dev_bots", False))
        if dev_bots and not getattr(s, "ranked_dev_bots", False):
            h.fail(403, "Dev bot filling is not enabled on this service.")
            return
        if sid > 0 and ranked_server_online(h, sid) is None:
            h.fail(409, "That ranked server is offline or not registered.")
            return
        s.db["ranked_queue"] = [e for e in s.db["ranked_queue"] if int(e.get("account", 0)) != aid]
        s.db["ranked_queue"].append({
            "account": aid,
            "name": acc.get("code_name", ""),
            "since": now(),
            "server_id": sid,
            "dev_bots": dev_bots,
        })
        s.save()
        ranked_matchmake(h)
        h.send_json(200, ranked_queue_payload(h, aid))
        return
    if op == "cancel":
        s.db["ranked_queue"] = [e for e in s.db["ranked_queue"] if int(e.get("account", 0)) != aid]
        s.save()
        h.send_json(200, {"ok": True, "state": "idle"})
        return
    if op == "status":
        ranked_matchmake(h)
        h.send_json(200, ranked_queue_payload(h, aid))
        return
    h.fail(400, "That ranked queue action is not known.")
def handle_ranked_report(h, body, sid):
    s = h.store
    try:
        rid = int(body.get("ranked_match", 0) or 0)
    except (TypeError, ValueError):
        rid = 0
    if rid <= 0:
        rewards = progression.apply_report(s, body)
        h.send_json(200, {"ok": True, "rewards": rewards})
        return
    match = s.db["ranked_matches"].get(str(rid))
    if not match:
        h.fail(404, "That ranked match does not exist.")
        return
    if match.get("status") != "assigned":
        h.fail(409, "That ranked result was already reported.")
        return
    assigned = [int(p["account"]) for p in match.get("players", [])]
    if int(match.get("server_id", -1)) != int(sid):
        # A dev-bot match on This PC has no dedicated server id: accept a local server
        # registered to the assigned player, and only for a dev-bot match.
        server = s.db["servers"].get(str(sid), {})
        local_ok = (int(match.get("server_id", -1)) == 0 and bool(match.get("dev_bots"))
                    and bool(server.get("this_pc")) and len(assigned) == 1
                    and int(server.get("owner", 0) or 0) == assigned[0])
        if not local_ok:
            h.fail(403, "That ranked match was assigned to another server.")
            return
    rep_players = body.get("players")
    if not isinstance(rep_players, list):
        h.fail(400, "The ranked report has no players.")
        return
    reported = {}
    for p in rep_players:
        if not isinstance(p, dict):
            continue
        try:
            aid = int(p.get("account", 0) or 0)
        except (TypeError, ValueError):
            continue
        if aid:
            reported[aid] = p
    if any(aid not in reported for aid in assigned) or any(aid not in assigned for aid in reported):
        h.fail(400, "The ranked report does not match the players assigned to this match.")
        return
    try:
        winner = int(body.get("winner", 2))
    except (TypeError, ValueError):
        winner = 2
    results = {}
    for p in match.get("players", []):
        aid = int(p["account"])
        team = int(p.get("team", 0))
        if winner in (0, 1):
            if team == winner:
                results[aid] = ("win", 1.0)
            else:
                results[aid] = ("loss", 0.0)
        else:
            results[aid] = ("draw", 0.5)
    recs = {aid: ranked_record(h, aid) for aid in assigned}
    opponents = {}
    deltas = {}
    for p in match.get("players", []):
        aid = int(p["account"])
        others = [recs[o]["rating"] for o in assigned if o != aid]
        opp = float(sum(others)) / len(others) if others else float(ranked.BOT_RATING)
        opponents[aid] = opp
        deltas[aid] = ranked.rating_delta(recs[aid]["rating"], opp, results[aid][1])
    at = now()
    for p in match.get("players", []):
        aid = int(p["account"])
        rec = recs[aid]
        result, score = results[aid]
        old = rec["rating"]
        new = max(ranked.MIN_RATING, old + deltas[aid])
        rec["rating"] = new
        rec["best"] = max(int(rec.get("best", old)), new)
        if result == "win":
            rec["wins"] += 1
        elif result == "loss":
            rec["losses"] += 1
        else:
            rec["draws"] += 1
        rec["matches"] += 1
        rec["history"].append({
            "match": rid,
            "result": result,
            "delta": new - old,
            "rating": new,
            "opponent": int(round(opponents[aid])),
            "time": at,
        })
        rec["history"] = rec["history"][-50:]
        s.db["ranked_records"][str(aid)] = rec
    match["status"] = "completed"
    match["completed"] = at
    match["winner"] = winner
    match["result"] = {str(aid): results[aid][0] for aid in assigned}
    rewards = progression.apply_report(s, body)
    s.save()
    h.send_json(200, {"ok": True, "ranked": True, "match": rid, "rewards": rewards})
