"""Daily and weekly challenges for the Frontborne service.

All challenge state is server-side and lives in the account record
(acc["challenges"]). The rotation is deterministic per UTC day (daily) or per
ISO week (weekly): the active challenges are the same for every account on the
same day, and no challenge repeats inside one rotation. Progress is advanced
only from signed server match reports, and rewards are paid only by claim().

Metrics come from the match report and its context:
  kills, headshots, assists, missions, wins, matches, play_seconds,
  rifle_kills, smg_kills, sniper_kills, br_matches, br_top10, br_wins,
  ranked_matches.
"""

import datetime
import hashlib
import time

# WeaponClass order in Shared/Game/Rules.hpp: Rifle, Smg, Sniper, MachineGun, ...
RIFLE_CLASSES = (0,)          # WeaponClass::Rifle
SMG_CLASSES = (1,)            # WeaponClass::Smg
SNIPER_CLASSES = (2,)         # WeaponClass::Sniper

DAILY_COUNT = 3
WEEKLY_COUNT = 3

DAILY_POOL = (
    {"id": "d_kills", "title": "Get 15 kills", "metric": "kills", "target": 15, "coins": 30, "xp": 200},
    {"id": "d_rifle", "title": "Get 20 rifle kills", "metric": "rifle_kills", "target": 20, "coins": 40, "xp": 250},
    {"id": "d_headshots", "title": "Get 5 headshots", "metric": "headshots", "target": 5, "coins": 35, "xp": 200},
    {"id": "d_wins", "title": "Win 2 matches", "metric": "wins", "target": 2, "coins": 50, "xp": 300},
    {"id": "d_matches", "title": "Play 3 matches", "metric": "matches", "target": 3, "coins": 25, "xp": 150},
    {"id": "d_br", "title": "Play 2 Battle Royale matches", "metric": "br_matches", "target": 2, "coins": 40, "xp": 250},
    {"id": "d_top10", "title": "Place top 10 in Battle Royale", "metric": "br_top10", "target": 1, "coins": 45, "xp": 250},
    {"id": "d_objectives", "title": "Complete 3 objectives", "metric": "missions", "target": 3, "coins": 35, "xp": 200},
    {"id": "d_assists", "title": "Get 5 assists", "metric": "assists", "target": 5, "coins": 30, "xp": 200},
    {"id": "d_smg", "title": "Get 25 SMG kills", "metric": "smg_kills", "target": 25, "coins": 35, "xp": 200},
    {"id": "d_time", "title": "Play for 10 minutes", "metric": "play_seconds", "target": 600, "coins": 25, "xp": 150},
    {"id": "d_ranked", "title": "Play 1 ranked match", "metric": "ranked_matches", "target": 1, "coins": 40, "xp": 250},
)

WEEKLY_POOL = (
    {"id": "w_kills", "title": "Get 100 kills", "metric": "kills", "target": 100, "coins": 150, "xp": 1200},
    {"id": "w_rifle", "title": "Get 80 rifle kills", "metric": "rifle_kills", "target": 80, "coins": 160, "xp": 1200},
    {"id": "w_headshots", "title": "Get 25 headshots", "metric": "headshots", "target": 25, "coins": 140, "xp": 1000},
    {"id": "w_wins", "title": "Win 8 matches", "metric": "wins", "target": 8, "coins": 200, "xp": 1500},
    {"id": "w_matches", "title": "Play 15 matches", "metric": "matches", "target": 15, "coins": 120, "xp": 900},
    {"id": "w_br", "title": "Play 5 Battle Royale matches", "metric": "br_matches", "target": 5, "coins": 150, "xp": 1200},
    {"id": "w_top10", "title": "Place top 10 in 3 Battle Royale matches", "metric": "br_top10", "target": 3, "coins": 180, "xp": 1200},
    {"id": "w_objectives", "title": "Complete 10 objectives", "metric": "missions", "target": 10, "coins": 150, "xp": 1000},
    {"id": "w_assists", "title": "Get 20 assists", "metric": "assists", "target": 20, "coins": 120, "xp": 900},
    {"id": "w_ranked", "title": "Play 5 ranked matches", "metric": "ranked_matches", "target": 5, "coins": 180, "xp": 1400},
)

BY_ID = {c["id"]: c for c in DAILY_POOL + WEEKLY_POOL}
KIND_OF = {c["id"]: "daily" for c in DAILY_POOL}
KIND_OF.update({c["id"]: "weekly" for c in WEEKLY_POOL})


def _day_str(when=None):
    d = datetime.datetime.fromtimestamp(float(when), datetime.timezone.utc).date() if when is not None else datetime.datetime.now(datetime.timezone.utc).date()
    return d.isoformat()


def _week_str(when=None):
    d = datetime.datetime.fromtimestamp(float(when), datetime.timezone.utc).date() if when is not None else datetime.datetime.now(datetime.timezone.utc).date()
    year, week, _ = d.isocalendar()
    return "%04d-W%02d" % (year, week)


def period(kind, when=None):
    return _day_str(when) if kind == "daily" else _week_str(when)


def _pick(kind, per, pool, count):
    # Deterministic, distinct picks: sort by a hash of kind|period|id and take the first N.
    ordered = sorted(pool, key=lambda c: hashlib.sha256(("%s|%s|%s" % (kind, per, c["id"])).encode("utf-8")).hexdigest())
    return [c["id"] for c in ordered[:count]]


def rotation(kind, when=None):
    per = period(kind, when)
    if kind == "daily":
        return per, _pick("daily", per, DAILY_POOL, DAILY_COUNT)
    return per, _pick("weekly", per, WEEKLY_POOL, WEEKLY_COUNT)


def _ends_in(seconds_until_next_day):
    return max(0, int(seconds_until_next_day))


def next_reset(kind, when=None):
    """Seconds until the daily (UTC midnight) or weekly (Monday 00:00 UTC) reset."""
    now_ts = time.time() if when is None else float(when)
    d = datetime.datetime.fromtimestamp(now_ts, datetime.timezone.utc)
    if kind == "daily":
        nxt = (d + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        days = 7 - d.weekday()
        nxt = (d + datetime.timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    return _ends_in((nxt - d).total_seconds())


def _state(acc):
    raw = acc.get("challenges")
    if not isinstance(raw, dict):
        raw = {}
        acc["challenges"] = raw
    for kind in ("daily", "weekly"):
        per, _ = rotation(kind)
        slot = raw.get(kind)
        if not isinstance(slot, dict) or slot.get("period") != per:
            raw[kind] = {"period": per, "progress": {}, "claimed": []}
    return raw


def ensure(acc):
    return _state(acc)


def payload(acc, when=None):
    """The account's current daily and weekly challenges with progress and claim state."""
    state = _state(acc)
    out = {"daily": [], "weekly": []}
    for kind in ("daily", "weekly"):
        per, ids = rotation(kind, when)
        slot = state[kind]
        progress = slot.get("progress", {}) if isinstance(slot.get("progress"), dict) else {}
        claimed = slot.get("claimed", []) if isinstance(slot.get("claimed"), list) else []
        for cid in ids:
            c = BY_ID.get(cid)
            if not c:
                continue
            try:
                have = max(0, min(int(progress.get(cid, 0) or 0), int(c["target"])))
            except (TypeError, ValueError):
                have = 0
            entry = {
                "id": c["id"],
                "kind": kind,
                "title": c["title"],
                "metric": c["metric"],
                "target": int(c["target"]),
                "progress": have,
                "complete": have >= int(c["target"]),
                "claimed": cid in claimed,
                "reward": {"coins": int(c["coins"]), "xp": int(c["xp"]), "sp": 0},
                "period": per,
            }
            out[kind].append(entry)
    return out


def advance(acc, deltas, when=None):
    """Add metric deltas to the active challenges. Returns the ids that became complete."""
    if not deltas:
        return []
    state = _state(acc)
    done = []
    for kind in ("daily", "weekly"):
        per, ids = rotation(kind, when)
        slot = state[kind]
        progress = slot.setdefault("progress", {})
        claimed = slot.setdefault("claimed", [])
        for cid in ids:
            c = BY_ID.get(cid)
            if not c:
                continue
            add = int(deltas.get(c["metric"], 0) or 0)
            if add <= 0:
                continue
            before = int(progress.get(cid, 0) or 0)
            after = min(int(c["target"]), before + add)
            progress[cid] = after
            if before < int(c["target"]) and after >= int(c["target"]) and cid not in claimed:
                done.append(cid)
    return done


def metric_deltas(report_player, body, won, place, ranked_mode=None):
    """Build the per-metric increments for one player from a signed match report."""
    p = report_player if isinstance(report_player, dict) else {}
    b = body if isinstance(body, dict) else {}
    d = {
        "kills": _count(p.get("kills")),
        "headshots": _count(p.get("headshots")),
        "assists": _count(p.get("assists")),
        "missions": _count(p.get("missions")),
        "wins": 1 if won else 0,
        "matches": 1,
        "play_seconds": _count(b.get("seconds"), 6 * 3600),
    }
    ck = p.get("class_kills")
    if isinstance(ck, list):
        d["rifle_kills"] = sum(_count(ck[i]) for i in RIFLE_CLASSES if i < len(ck))
        d["smg_kills"] = sum(_count(ck[i]) for i in SMG_CLASSES if i < len(ck))
        d["sniper_kills"] = sum(_count(ck[i]) for i in SNIPER_CLASSES if i < len(ck))
    try:
        mode = int(b.get("mode", -1))
    except (TypeError, ValueError):
        mode = -1
    is_br = ranked_mode == "br" or mode in (12, 13) or bool(b.get("battle_royale"))
    if is_br:
        d["br_matches"] = 1
        if place is not None:
            try:
                if int(place) <= 10:
                    d["br_top10"] = 1
                if int(place) == 1:
                    d["br_wins"] = 1
            except (TypeError, ValueError):
                pass
    if ranked_mode:
        d["ranked_matches"] = 1
    return d


def _count(value, limit=10_000_000):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 0
    return max(0, min(n, limit))


def claim(store, acc, cid, grant_xp):
    """Claim one completed challenge. grant_xp(acc, xp) applies XP and level rewards."""
    cid = str(cid or "").strip()
    c = BY_ID.get(cid)
    if not c:
        return False, "That challenge is not in the rotation.", None
    kind = KIND_OF[cid]
    state = _state(acc)
    per, ids = rotation(kind)
    if cid not in ids:
        return False, "That challenge is not active right now.", None
    slot = state[kind]
    claimed = slot.setdefault("claimed", [])
    if cid in claimed:
        return False, "That challenge reward was already claimed.", None
    progress = slot.get("progress", {})
    have = int(progress.get(cid, 0) or 0) if isinstance(progress, dict) else 0
    if have < int(c["target"]):
        return False, "That challenge is not complete yet.", None
    claimed.append(cid)
    coins = int(c["coins"])
    acc["coins"] = _count(acc.get("coins", 0)) + coins
    grant = grant_xp(acc, int(c["xp"])) if grant_xp else {"xp": int(c["xp"]), "sp": 0, "levels_gained": 0}
    reward = {"coins": coins, "xp": int(grant.get("xp", c["xp"])), "sp": int(grant.get("sp", 0)), "levels_gained": int(grant.get("levels_gained", 0))}
    acc["rev"] = int(acc.get("rev", 1)) + 1
    store.save()
    return True, "Challenge claimed: +%d coins, +%d XP." % (coins, int(c["xp"])), reward
