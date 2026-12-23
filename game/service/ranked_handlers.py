"""Ranked HTTP handlers for the Frontborne service.

The pure rating/tier/season maths lives in ranked.py; these functions own the queue,
match assignment, leaderboard/profile views and signed ranked match reports.
They are mixed into Handler through frontborne_service.py.

Ranked queues carry the mode (tdm / sd / br), the team size and the view
(0 = first person, 1 = third person). Team modes pair two humans on the same
listed server (dev-bot opt-in fills one bot on This PC); Battle Royale pairs
queued humans into one lobby and fills the remaining seats with bots. Each
match is reported once by its assigned server: team modes by winner, Battle
Royale by each player's placement.
"""

import secrets
from urllib.parse import parse_qs, urlsplit

import fairplay
import progression
import ranked
from store import HEARTBEAT_SECONDS, now

RANKED_QUEUE_TIMEOUT = 300
MATCH_ABANDON_SECONDS = 6 * 3600


def _skill_of(s, aid):
    rec = s.db.get("ranked_records", {}).get(str(int(aid)))
    if isinstance(rec, dict):
        return ranked.normalise_record(rec)["rating"]
    return ranked.START_RATING


def prune_ranked_queue(s):
    """Remove timed-out queue entries, missing/banned accounts and abandoned matches."""
    t = now()
    changed = False
    queue = s.db.get("ranked_queue", [])
    fresh = []
    for entry in queue:
        try:
            aid = int(entry.get("account", 0) or 0)
        except (TypeError, ValueError):
            changed = True
            continue
        acc = s.db["accounts"].get(str(aid))
        since = int(entry.get("since", t) or t)
        if not acc or s.is_banned(acc) or t - since > RANKED_QUEUE_TIMEOUT:
            changed = True
            continue
        fresh.append(entry)
    if changed:
        s.db["ranked_queue"] = fresh
    for matches in (s.db.get("ranked_matches", {}), s.db.get("quick_matches", {})):
        for match in matches.values():
            if match.get("status") == "assigned" and t - int(match.get("created", t) or t) > MATCH_ABANDON_SECONDS:
                match["status"] = "abandoned"
                match["abandoned_at"] = t
                changed = True
    return changed


def _ranked_record(h, aid):
    s = h.store
    key = str(int(aid))
    rec = ranked.normalise_record(s.db["ranked_records"].get(key))
    rec.setdefault("season", ranked.season_of())
    s.db["ranked_records"][key] = rec
    return rec


def ranked_record(h, aid):
    return _ranked_record(h, aid)


def ranked_profile_json(h, aid):
    rec = _ranked_record(h, aid)
    tier, division, label = ranked.tier_for(rec["rating"])
    season = ranked.season_info()
    nxt = ranked.next_tier_info(rec["rating"])
    history = []
    for item in reversed(rec.get("history", [])[-20:]):
        history.append({
            "match": int(item.get("match", 0) or 0),
            "result": str(item.get("result", "")),
            "delta": int(item.get("delta", 0) or 0),
            "rating": int(item.get("rating", rec["rating"]) or rec["rating"]),
            "opponent": int(item.get("opponent", 0) or 0),
            "time": int(item.get("time", 0) or 0),
            "mode": str(item.get("mode", "tdm")),
            "place": int(item.get("place", 0) or 0),
            "total": int(item.get("total", 0) or 0),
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
        "next_tier": nxt["next"],
        "next_label": nxt["next_label"],
        "to_next": nxt["to_next"],
        "season": int(rec.get("season", season["season"])),
        "season_name": season["name"],
        "season_days_left": season["days_left"],
        "history": history,
    }


def ranked_leaderboard_rows(h):
    s = h.store
    rows = []
    for key, raw in s.db["ranked_records"].items():
        rec = ranked.normalise_record(raw)
        if rec["matches"] <= 0:
            continue
        acc = s.db["accounts"].get(str(key))
        if not acc or s.is_banned(acc):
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
    for i, row in enumerate(rows):
        row["rank"] = i + 1
    return rows


def ranked_leaderboard_json(h, page=1, per_page=50):
    rows = ranked_leaderboard_rows(h)
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = int(per_page)
    except (TypeError, ValueError):
        per_page = 50
    per_page = max(1, min(per_page, 100))
    total = len(rows)
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, pages))
    start = (page - 1) * per_page
    season = ranked.season_info()
    return {
        "leaderboard": rows[start:start + per_page],
        "page": page,
        "per_page": per_page,
        "pages": pages,
        "total": total,
        "season": season["season"],
        "season_name": season["name"],
        "season_days_left": season["days_left"],
    }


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
    mode = str(match.get("mode", "tdm"))
    return {
        "id": int(match["id"]),
        "host": int(aid) == int(match.get("host_account", 0)),
        "room_title": match.get("room_title", ""),
        "room_password": match.get("room_password", ""),
        "bots": int(match.get("bots", 0) or 0),
        "dev_bots": bool(match.get("dev_bots", False)),
        "mode": mode,
        "mode_name": ranked.MODE_NAMES.get(mode, "Team Deathmatch"),
        "team_size": int(match.get("team_size", 1) or 1),
        "view": int(match.get("view", 0) or 0),
        "max_players": int(match.get("max_players", 2) or 2),
        "server": srv,
        "players": [{"name": p.get("name", ""), "team": int(p.get("team", 0))} for p in match.get("players", [])],
    }


def _ranked_max_players(mode, team_size):
    if mode == "br":
        return 16
    return max(2, 2 * max(1, min(int(team_size or 1), 5)))


def ranked_create_match(h, entries, dev_bots, mode="tdm", team_size=1, view=0):
    """Create one assigned ranked match for the queued entries (humans first, bots fill the rest)."""
    s = h.store
    mid = int(s.db.get("ranked_next_match", 1) or 1)
    s.db["ranked_next_match"] = mid + 1
    players = []
    for i, entry in enumerate(entries):
        players.append({
            "account": int(entry["account"]),
            "name": entry.get("name", ""),
            "team": 0 if mode == "br" else (i % 2),
        })
    max_players = _ranked_max_players(mode, team_size)
    bots = max(0, max_players - len(players))
    title = "Ranked #%d" % mid
    if mode == "sd":
        title = "Ranked S&D #%d" % mid
    elif mode == "br":
        title = "Ranked BR #%d" % mid
    match = {
        "id": mid,
        "server_id": int(entries[0].get("server_id", 0) or 0) if entries else 0,
        "players": players,
        "host_account": players[0]["account"] if players else 0,
        "room_title": title,
        "room_password": secrets.token_hex(4),
        "bots": bots,
        "dev_bots": bool(dev_bots and len(players) == 1),
        "mode": mode,
        "team_size": int(team_size or 1),
        "view": int(view or 0),
        "max_players": max_players,
        "created": now(),
        "status": "assigned",
        "delivered": [],
    }
    s.db["ranked_matches"][str(mid)] = match
    return match


def ranked_matchmake(h):
    s = h.store
    changed = prune_ranked_queue(s)
    queue = s.db["ranked_queue"]
    if not queue:
        if changed:
            s.save()
        return
    queue.sort(key=lambda e: (int(e.get("since", 0) or 0), int(e.get("account", 0) or 0)))
    allowed_bots = bool(getattr(s, "ranked_dev_bots", False))
    remaining = []
    by_key = {}
    if changed:
        s.db["ranked_queue"] = list(queue)
    for entry in queue:
        sid = int(entry.get("server_id", 0) or 0)
        mode = str(entry.get("mode", "tdm") or "tdm")
        if mode not in ranked.RANKED_MODES:
            mode = "tdm"
        try:
            team_size = max(1, min(5, int(entry.get("team_size", 1) or 1)))
        except (TypeError, ValueError):
            team_size = 1
        try:
            view = 1 if int(entry.get("view", 0) or 0) else 0
        except (TypeError, ValueError):
            view = 0
        if mode == "br":
            team_size = 1
            view = 0
        wants_bots = bool(entry.get("dev_bots", False))
        if wants_bots:
            if allowed_bots and (sid == 0 or ranked_server_online(h, sid)):
                entry["mode"] = mode
                entry["team_size"] = team_size
                entry["view"] = view
                ranked_create_match(h, [entry], True, mode, team_size, view)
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
        entry["mode"] = mode
        entry["team_size"] = team_size
        entry["view"] = view
        by_key.setdefault((sid, mode, team_size, view), []).append(entry)
    for (sid, mode, team_size, view), entries in by_key.items():
        # Skill-based pairing: closest ratings play first; arrival order breaks ties.
        entries.sort(key=lambda e: (_skill_of(s, e.get("account", 0)), int(e.get("since", 0) or 0),
                                    int(e.get("account", 0) or 0)))
        if mode == "br":
            # Battle Royale: a lobby opens as soon as two humans are queued; bots fill the rest.
            while len(entries) >= 2:
                group = entries[:16]
                del entries[:16]
                ranked_create_match(h, group, False, mode, team_size, view)
                changed = True
        else:
            while len(entries) >= 2:
                first = entries.pop(0)
                second = entries.pop(0)
                ranked_create_match(h, [first, second], False, mode, team_size, view)
                changed = True
        remaining.extend(entries)
    changed = changed or len(remaining) != len(queue)
    s.db["ranked_queue"] = remaining
    if changed:
        s.save()


def ranked_queue_payload(h, aid):
    s = h.store
    if prune_ranked_queue(s):
        s.save()
    aid = int(aid)
    for pos, entry in enumerate(s.db["ranked_queue"]):
        if int(entry.get("account", 0)) == aid:
            sid = int(entry.get("server_id", 0) or 0)
            bots = bool(entry.get("dev_bots", False))
            mode = str(entry.get("mode", "tdm") or "tdm")
            elapsed = max(0, now() - int(entry.get("since", now()) or now()))
            msg = "Waiting for another ranked player."
            if mode == "br":
                msg = "Waiting for ranked Battle Royale players. Bots fill the lobby when the match starts."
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
                "mode": mode,
                "team_size": int(entry.get("team_size", 1) or 1),
                "view": int(entry.get("view", 0) or 0),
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
    query = parse_qs(urlsplit(getattr(h, "path", "")).query)
    page = query.get("page", ["1"])[0]
    per_page = query.get("per_page", query.get("limit", ["50"]))[0]
    body = ranked_leaderboard_json(h, page, per_page)
    body["ok"] = True
    body["time"] = now()
    h.send_json(200, body)


def handle_ranked_queue(h, acc, body):
    s = h.store
    op = str(body.get("op", "status")).strip().lower()
    aid = int(acc["id"])
    if op == "join":
        if s.is_banned(acc):
            h.fail(403, "This account is banned from matchmaking.", "banned")
            return
        try:
            sid = int(body.get("server_id", 0) or 0)
        except (TypeError, ValueError):
            sid = -1
        if sid < 0:
            h.fail(400, "That ranked server id is not valid.")
            return
        mode = str(body.get("mode", "tdm") or "tdm").strip().lower()
        if mode not in ranked.RANKED_MODES:
            h.fail(400, "That ranked mode is not known. Use tdm, sd or br.")
            return
        try:
            team_size = int(body.get("team_size", 1) or 1)
        except (TypeError, ValueError):
            team_size = 0
        if team_size < 1 or team_size > 5:
            h.fail(400, "Ranked team size must be 1 to 5.")
            return
        try:
            view = int(body.get("view", 0) or 0)
        except (TypeError, ValueError):
            view = -1
        if view not in (0, 1):
            h.fail(400, "View must be 0 (first person) or 1 (third person).")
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
            "mode": mode,
            "team_size": team_size,
            "view": view,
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
        fairplay.validate_report(s, body, sid)
    except fairplay.ReportError as e:
        h.fail(e.status, e.message, e.code)
        return
    try:
        rid = int(body.get("ranked_match", 0) or 0)
    except (TypeError, ValueError):
        rid = 0
    if rid <= 0:
        rewards = progression.apply_report(s, body, server_id=sid, digest=fairplay.report_digest(body))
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
    mode = str(match.get("mode", "tdm") or "tdm")
    try:
        winner = int(body.get("winner", 2))
    except (TypeError, ValueError):
        winner = 2
    results = {}
    places = {}
    # Banned accounts are skipped: no rating change, no rewards, no history update.
    banned = set()
    for aid in assigned:
        acc = s.db["accounts"].get(str(aid))
        if not acc or s.is_banned(acc):
            banned.add(aid)
    active = [aid for aid in assigned if aid not in banned]
    if mode == "br":
        total_players = max(1, int(match.get("max_players", 16) or 16), len(assigned))
        for p in match.get("players", []):
            aid = int(p["account"])
            try:
                place = int(reported[aid].get("place", 0) or 0)
            except (TypeError, ValueError):
                place = 0
            if place < 0 or place > max(total_players, fairplay.MAX_BR_PLAYERS):
                h.fail(400, "The reported Battle Royale placement is not possible.", "invalid_placement")
                return
            if place <= 0:
                place = 1 if reported[aid].get("won") else total_players
            places[aid] = place
            results[aid] = ("win" if place == 1 else "loss", ranked.placement_score(place, max(total_players, 16)))
    else:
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
    recs = {aid: _ranked_record(h, aid) for aid in active}
    opponents = {}
    deltas = {}
    for p in match.get("players", []):
        aid = int(p["account"])
        if aid not in recs:
            continue
        others = [recs[o]["rating"] for o in active if o != aid]
        opp = float(sum(others)) / len(others) if others else float(ranked.BOT_RATING)
        opponents[aid] = opp
        deltas[aid] = ranked.rating_delta(recs[aid]["rating"], opp, results[aid][1])
    at = now()
    season_no = ranked.season_of(at)
    for p in match.get("players", []):
        aid = int(p["account"])
        if aid not in recs:
            continue
        rec = recs[aid]
        result, _score = results[aid]
        old = rec["rating"]
        new = max(ranked.MIN_RATING, old + deltas[aid])
        rec["rating"] = new
        rec["best"] = max(int(rec.get("best", old)), new)
        rec["season"] = season_no
        if result == "win":
            rec["wins"] += 1
        elif result == "loss":
            rec["losses"] += 1
        else:
            rec["draws"] += 1
        rec["matches"] += 1
        entry = {
            "match": rid,
            "result": result,
            "delta": new - old,
            "rating": new,
            "opponent": int(round(opponents[aid])),
            "time": at,
            "mode": mode,
        }
        if mode == "br":
            entry["place"] = places.get(aid, 0)
            entry["total"] = max(1, int(match.get("max_players", 16) or 16), len(assigned))
        rec["history"].append(entry)
        rec["history"] = rec["history"][-50:]
        s.db["ranked_records"][str(aid)] = rec
    match["status"] = "completed"
    match["completed"] = at
    match["winner"] = winner
    match["result"] = {str(aid): results[aid][0] for aid in active}
    if mode == "br":
        match["places"] = {str(aid): places.get(aid, 0) for aid in active}
    rewards = progression.apply_report(s, body, ranked_mode=mode, server_id=sid, digest=fairplay.report_digest(body))
    s.save()
    h.send_json(200, {"ok": True, "ranked": True, "match": rid, "mode": mode, "rewards": rewards})
