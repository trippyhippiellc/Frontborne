"""Quick Play matchmaking for the Frontborne service.

Quick Play is the unranked front door: a player picks a mode, a team size and a
view (0 = first person, 1 = third person). The service pairs two queued humans
that chose the same options on the same server; when no human is waiting, it
fills the remaining seats with bots at once, so there is no fake wait. A player
who turns bot fill off waits in the queue and the status message says so.

Ranked play is not part of Quick Play: a join with ranked=true is refused and
the player is told to use the Ranked queue.
"""

import ranked
from store import HEARTBEAT_SECONDS, now

QUEUE_TIMEOUT = 300
MATCH_ABANDON_SECONDS = 6 * 3600

QUICK_MODES = ("tdm", "sd", "dom", "ffa", "sniper", "br", "kc", "gg")
QUICK_MODE_NAMES = {
    "tdm": "Team Deathmatch",
    "sd": "Search & Destroy",
    "dom": "Domination",
    "ffa": "Free-for-All",
    "sniper": "Sniper",
    "br": "Battle Royale",
    "kc": "Kill Confirmed",
    "gg": "Gun Game",
}


def quick_max_players(mode, team_size):
    if mode == "br":
        return 16
    if mode == "ffa":
        return 8   # solo free-for-all: up to 8 free agents, bots fill
    if mode == "gg":
        return 12   # solo Gun Game: 8 to 12 seats, full 12-seat room with bots
    return max(2, 2 * (max(1, min(int(team_size or 1), 5)) + 1))


def _match_payload(match, aid):
    return {
        "id": int(match["id"]),
        "mode": match["mode"],
        "mode_name": QUICK_MODE_NAMES.get(match["mode"], match["mode"]),
        "team_size": int(match["team_size"]),
        "view": int(match["view"]),
        "ranked": bool(match.get("ranked", False)),
        "max_players": int(match["max_players"]),
        "bots": int(match["bots"]),
        "server_id": int(match.get("server_id", 0) or 0),
        "bot_fill": bool(match.get("bot_fill", False)),
        "players": [{"name": p.get("name", ""), "team": int(p.get("team", 0))} for p in match.get("players", [])],
    }


def _create_match(store, entries, bot_fill, server_id):
    db = store.db
    mid = int(db.get("quick_next_match", 1) or 1)
    db["quick_next_match"] = mid + 1
    mode = entries[0]["mode"]
    team_size = int(entries[0]["team_size"])
    max_players = quick_max_players(mode, team_size)
    players = []
    for i, entry in enumerate(entries):
        players.append({
            "account": int(entry["account"]),
            "name": entry.get("name", ""),
            "team": 0 if mode in ("br", "ffa", "gg") else (i % 2),
        })
    bots = max(0, max_players - len(players))
    match = {
        "id": mid,
        "server_id": int(server_id or 0),
        "players": players,
        "mode": mode,
        "team_size": team_size,
        "view": int(entries[0]["view"]),
        "ranked": False,
        "max_players": max_players,
        "bots": bots,
        "bot_fill": bool(bot_fill),
        "created": now(),
        "status": "assigned",
        "delivered": [],
    }
    db["quick_matches"][str(mid)] = match
    return match


def prune_quick(store):
    """Drop stale queue entries and close abandoned assigned matches. Returns True when changed."""
    db = store.db
    t = now()
    changed = False
    fresh = [e for e in db.get("quick_queue", []) if t - int(e.get("since", t) or t) <= QUEUE_TIMEOUT]
    if len(fresh) != len(db.get("quick_queue", [])):
        db["quick_queue"] = fresh
        changed = True
    for match in db.get("quick_matches", {}).values():
        if match.get("status") == "assigned" and t - int(match.get("created", t) or t) > MATCH_ABANDON_SECONDS:
            match["status"] = "abandoned"
            match["abandoned_at"] = t
            changed = True
    return changed


def quick_queue_payload(store, aid):
    db = store.db
    aid = int(aid)
    if prune_quick(store):
        store.save()
    for pos, entry in enumerate(db["quick_queue"]):
        if int(entry.get("account", 0)) == aid:
            elapsed = max(0, now() - int(entry.get("since", now()) or now()))
            return {
                "ok": True,
                "state": "searching",
                "position": pos + 1,
                "size": len(db["quick_queue"]),
                "elapsed": elapsed,
                "mode": entry["mode"],
                "team_size": int(entry["team_size"]),
                "view": int(entry["view"]),
                "ranked": False,
                "message": "Waiting for another player with the same options.",
            }
    matches = sorted(db["quick_matches"].values(), key=lambda m: int(m.get("id", 0) or 0))
    for match in matches:
        if match.get("status") != "assigned":
            continue
        if not any(int(p.get("account", 0)) == aid for p in match.get("players", [])):
            continue
        delivered = match.setdefault("delivered", [])
        if aid in [int(x) for x in delivered]:
            continue
        delivered.append(aid)
        store.save()
        msg = "Match ready. Bots fill the open seats." if match.get("bots") else "Match ready."
        return {"ok": True, "state": "matched", "match": _match_payload(match, aid), "message": msg}
    return {"ok": True, "state": "idle"}


def quick_queue_join(store, acc, body):
    """Returns (status, error text or payload)."""
    if store.is_banned(acc):
        return 403, "This account is banned from matchmaking."
    aid = int(acc["id"])
    mode = str(body.get("mode", "tdm") or "tdm").strip().lower()
    if mode == "training":
        return 400, "Training is a solo range: it has no service room, no queue and no recorded result."
    if mode not in QUICK_MODES:
        return 400, "That quick play mode is not known."
    try:
        team_size = int(body.get("team_size", 1) or 1)
    except (TypeError, ValueError):
        team_size = 0
    if team_size < 1 or team_size > 5:
        return 400, "Team size must be 1 to 5."
    if mode == "ffa" and team_size != 1:
        return 400, "Free-for-All is solo only: team size must be 1."
    if mode == "gg" and team_size != 1:
        return 400, "Gun Game is solo only: team size must be 1."
    if mode == "dom" and team_size < 2:
        return 400, "Domination is a team mode: team size must be 2 to 5."
    if mode == "kc" and team_size < 2:
        return 400, "Kill Confirmed is a team mode: team size must be 2 to 5."
    try:
        view = int(body.get("view", 0) or 0)
    except (TypeError, ValueError):
        view = -1
    if view not in (0, 1):
        return 400, "View must be 0 (first person) or 1 (third person)."
    if bool(body.get("ranked", False)):
        return 409, "Quick Play is unranked. Use the Ranked queue for rated matches."
    try:
        sid = int(body.get("server_id", 0) or 0)
    except (TypeError, ValueError):
        sid = 0
    if sid < 0:
        return 400, "That server id is not valid."
    bot_fill = bool(body.get("bot_fill", True))
    db = store.db
    if sid > 0:
        server = db["servers"].get(str(sid))
        if not server or int(server.get("last_seen", 0) or 0) < now() - HEARTBEAT_SECONDS:
            return 409, "That quick play server is offline or not registered."
    prune_quick(store)
    # Drop this account's old queue entry, then look for a waiting human with the same options.
    db["quick_queue"] = [e for e in db["quick_queue"] if int(e.get("account", 0)) != aid]
    partner = None
    for entry in db["quick_queue"]:
        if (entry["mode"] == mode and int(entry["team_size"]) == team_size
                and int(entry["view"]) == view and int(entry.get("server_id", 0) or 0) == sid):
            partner = entry
            break
    if partner is not None:
        db["quick_queue"].remove(partner)
        mine = {"account": aid, "name": acc.get("code_name", ""), "mode": mode, "team_size": team_size, "view": view, "server_id": sid, "since": now()}
        _create_match(store, [partner, mine], False, sid)
        store.save()
        return 200, quick_queue_payload(store, aid)
    if bot_fill:
        mine = {"account": aid, "name": acc.get("code_name", ""), "mode": mode, "team_size": team_size, "view": view, "server_id": sid, "since": now()}
        _create_match(store, [mine], True, sid)
        store.save()
        return 200, quick_queue_payload(store, aid)
    db["quick_queue"].append({
        "account": aid, "name": acc.get("code_name", ""), "mode": mode, "team_size": team_size,
        "view": view, "server_id": sid, "since": now(),
    })
    store.save()
    return 200, quick_queue_payload(store, aid)


def quick_queue_cancel(store, acc):
    aid = int(acc["id"])
    prune_quick(store)
    store.db["quick_queue"] = [e for e in store.db["quick_queue"] if int(e.get("account", 0)) != aid]
    store.save()
    return {"ok": True, "state": "idle"}


def handle_quick_queue(h, acc, body):
    s = h.store
    op = str(body.get("op", "status")).strip().lower()
    if op == "join":
        status, result = quick_queue_join(s, acc, body)
        if status != 200:
            h.fail(status, result)
        else:
            h.send_json(200, result)
        return
    if op == "cancel":
        h.send_json(200, quick_queue_cancel(s, acc))
        return
    if op == "status":
        h.send_json(200, quick_queue_payload(s, acc["id"]))
        return
    h.fail(400, "That quick play queue action is not known.")
