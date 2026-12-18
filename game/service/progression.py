"""Account progression for the Frontborne service: stats, coins, loadout and shop.

Moved out of the old TVAS stub: match stats and coins are applied only from a signed
game-server report, a loadout may carry only owned weapons in fitting cells, and a shop
purchase is checked and saved under the service's lock so racing requests cannot double-buy
or make the balance negative. Password-reset tokens are Ed25519-signed with the service key.
"""

import base64
import datetime
import json
import secrets
import time

import ed25519
from catalog import SLOT_CELLS, STARTER_CODES, WEAPON_BY_CODE, WEAPON_BY_ID, WEAPONS
from store import b64u, compact, default_stats, now

MATCH_COINS = 10
WIN_BONUS = 10
FIRST_MATCH_COINS = 25
DAILY_COINS = 25
RESET_SECONDS = 15 * 60
MAX_REPORT_KEYS = 5000


def _clamp_count(value, limit=10_000_000):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 0
    return max(0, min(n, limit))


def _today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def _slot_of_cell(cell):
    return "primary" if cell == 0 else "secondary" if cell == 1 else "melee" if cell == 2 else "throw"


def _valid_cell(code, cell):
    item = WEAPON_BY_CODE.get(code)
    if not item:
        return False
    return cell in SLOT_CELLS.get(item["slot"], [])


def _sync_record(acc):
    record = acc.setdefault("record", {})
    weapons = record.setdefault("weapons", {})
    for code in acc["owned"]:
        entry = weapons.get(code)
        if not isinstance(entry, dict):
            weapons[code] = {"exp": 0, "dur": 100}
    record["loadout"] = list(acc["loadout"])


def ensure_account(acc):
    """Bring an account up to date with the progression fields (safe on old data files)."""
    if not isinstance(acc, dict):
        return acc
    record = acc.setdefault("record", {})
    record.setdefault("weapons", {})
    record.setdefault("forces", {})
    record.setdefault("force", 0)
    record.setdefault("items", [])
    record.setdefault("equipped", [])
    record.setdefault("sprays", [])
    record.setdefault("spray", 0)
    record.setdefault("horror", [])
    record.setdefault("boxes", [])
    record.setdefault("bags", {})
    record.setdefault("gifts", [])
    record.setdefault("name_colour", 0)
    record.setdefault("clan_colour", 0)
    record.setdefault("fake_rank", 255)
    record.setdefault("card", "")

    stats = acc.setdefault("stats", default_stats())
    for key in ("kills", "deaths", "wins", "losses", "draws", "headshots", "matches", "forfeits",
                "team_kills", "missions", "attended", "rounds", "survived", "shots", "hits", "play_seconds"):
        stats[key] = _clamp_count(stats.get(key, 0))

    acc["coins"] = _clamp_count(acc.get("coins", 0))
    acc.setdefault("daily_claim", "")
    acc.setdefault("first_match_day", "")

    owned = []
    raw_owned = acc.get("owned")
    if isinstance(raw_owned, list):
        candidates = [str(c) for c in raw_owned]
    else:
        # Older accounts: anything already in record.weapons, plus the starter kit.
        candidates = [str(c) for c in record.get("weapons", {}).keys()]
    for code in candidates + list(STARTER_CODES):
        item = WEAPON_BY_CODE.get(code)
        if item and code not in owned:
            owned.append(code)
    # Weapons recorded only in the old record map stay owned too.
    for code in record.get("weapons", {}):
        code = str(code)
        if code in WEAPON_BY_CODE and code not in owned:
            owned.append(code)
    acc["owned"] = owned

    raw_loadout = record.get("loadout")
    if not isinstance(raw_loadout, list) or not raw_loadout:
        raw_loadout = ["A006", "A002", "K001", "A010", "", ""]
    loadout = [str(raw_loadout[i]) if i < len(raw_loadout) and raw_loadout[i] else "" for i in range(6)]
    for i, code in enumerate(loadout):
        if code and (code not in owned or not _valid_cell(code, i)):
            loadout[i] = ""
    throw_seen = set()
    for i in range(3, 6):
        if loadout[i]:
            if loadout[i] in throw_seen:
                loadout[i] = ""
            else:
                throw_seen.add(loadout[i])
    if not any(loadout):
        loadout = ["A006", "A002", "K001", "A010", "", ""]
    acc["loadout"] = loadout
    _sync_record(acc)
    return acc


def _account_me(store, acc):
    value = store.me(acc)
    value["owned"] = list(acc["owned"])
    value["loadout"] = list(acc["loadout"])
    value["daily"] = daily_payload(acc)
    return value


def daily_payload(acc):
    ensure_account(acc)
    claimed = acc.get("daily_claim", "") == _today()
    return {"amount": DAILY_COINS, "available": not claimed, "claimed": claimed, "coins": acc.get("coins", 0)}


def rewards_payload(acc):
    ensure_account(acc)
    daily = daily_payload(acc)
    out = {
        "now": now(), "day_ends": 0, "minutes": 0, "play": [], "play_claimed": 0,
        "week": [], "week_at": 0, "signed_today": daily["claimed"], "quests": [],
        "all_quests_sp": 0, "all_quests_box": 0, "all_claimed": False,
        "boxes": [], "events": [], "tables": [],
        "daily": daily,
    }
    return out


def claim_daily(store, acc):
    ensure_account(acc)
    if acc.get("daily_claim", "") == _today():
        return False, "The daily reward was already claimed today."
    acc["daily_claim"] = _today()
    acc["coins"] = _clamp_count(acc.get("coins", 0)) + DAILY_COINS
    acc["rev"] = int(acc.get("rev", 1)) + 1
    store.save()
    return True, "Daily reward claimed: %d coins." % DAILY_COINS


def shop_payload(store, acc):
    ensure_account(acc)
    owned = set(acc["owned"])
    items = []
    for w in WEAPONS:
        items.append({
            "id": w["id"], "code": w["code"], "name": w["name"], "model": w["model"],
            "slot": w["slot"], "klass": w["klass"], "price": w["price"],
            "starter": w["code"] in STARTER_CODES, "owned": w["code"] in owned,
        })
    return {
        "ok": True, "coins": acc.get("coins", 0), "owned": list(acc["owned"]),
        "loadout": list(acc["loadout"]), "items": items, "me": _account_me(store, acc),
    }


def buy(store, acc, item_key):
    ensure_account(acc)
    item = None
    if isinstance(item_key, int):
        item = WEAPON_BY_ID.get(item_key)
    else:
        text = str(item_key or "").strip()
        if text.isdigit():
            item = WEAPON_BY_ID.get(int(text))
        if item is None:
            item = WEAPON_BY_CODE.get(text.upper()) or WEAPON_BY_CODE.get(text)
    if item is None:
        return 404, "That item is not in the Frontborne shop."
    code = item["code"]
    if code in acc["owned"]:
        return 409, "You already own " + item["name"] + "."
    price = int(item["price"])
    coins = _clamp_count(acc.get("coins", 0))
    if coins < price:
        return 402, "Not enough coins for " + item["name"] + " (needs %d, you have %d)." % (price, coins)
    acc["coins"] = coins - price
    acc["owned"].append(code)
    acc["rev"] = int(acc.get("rev", 1)) + 1
    _sync_record(acc)
    store.save()
    return 200, "Bought " + item["name"] + " for %d coins." % price


def save_loadout(store, acc, weapons, force=None):
    ensure_account(acc)
    if not isinstance(weapons, list):
        return False, "A loadout must be a list of six weapon slots."
    if len(weapons) > 6:
        return False, "A loadout has six slots."
    raw = ["" if w is None else str(w).strip() for w in weapons]
    raw += [""] * (6 - len(raw))
    owned = set(acc["owned"])
    seen_throw = set()
    for cell, code in enumerate(raw):
        if not code:
            continue
        item = WEAPON_BY_CODE.get(code)
        if item is None:
            return False, "That weapon is not in the Frontborne roster."
        if code not in owned:
            return False, "You do not own " + item["name"] + "."
        if not _valid_cell(code, cell):
            slot = _slot_of_cell(cell)
            return False, item["name"] + " does not go in the " + slot + " slot."
        if item["slot"] == "throw":
            if code in seen_throw:
                return False, "A throwable cannot be carried twice."
            seen_throw.add(code)
    acc["loadout"] = raw
    if force is not None:
        try:
            f = int(force)
        except (TypeError, ValueError):
            f = None
        if f is not None and 0 <= f <= 255:
            acc["record"]["force"] = f
    acc["rev"] = int(acc.get("rev", 1)) + 1
    _sync_record(acc)
    store.save()
    return True, "Loadout saved."


def _report_key(body):
    try:
        mid = int(body.get("match_id", 0) or 0)
    except (TypeError, ValueError):
        mid = 0
    if mid > 0:
        return "m:%d" % mid
    try:
        rid = int(body.get("ranked_match", 0) or 0)
    except (TypeError, ValueError):
        rid = 0
    if rid > 0:
        return "r:%d" % rid
    return ""


def apply_report(store, body):
    """Apply one signed server match report (stats, match coins, first-match-of-day bonus).

    Returns the per-account rewards list for the server's MatchRewards reply. A report key
    already handled is ignored, so a retried report cannot pay twice.
    """
    key = _report_key(body)
    if not key or not isinstance(body, dict):
        return []
    reports = store.db.setdefault("match_reports", {})
    if key in reports:
        return []
    players = body.get("players")
    if not isinstance(players, list) or not players:
        reports[key] = now()
        return []
    today = _today()
    seconds = _clamp_count(body.get("seconds", 0), 6 * 3600)
    try:
        winner = int(body.get("winner", 2))
    except (TypeError, ValueError):
        winner = 2
    rewards = []
    for p in players:
        if not isinstance(p, dict):
            continue
        try:
            aid = int(p.get("account", 0) or 0)
        except (TypeError, ValueError):
            continue
        if aid <= 0:
            continue
        acc = store.db["accounts"].get(str(aid))
        if not acc:
            continue
        ensure_account(acc)
        st = acc["stats"]
        forfeit = bool(p.get("forfeit"))
        if "won" in p:
            won = bool(p.get("won"))
        else:
            try:
                won = winner in (0, 1) and int(p.get("team", -1)) == winner
            except (TypeError, ValueError):
                won = False
        if forfeit:
            won = False
        st["matches"] += 1
        if won:
            st["wins"] += 1
        else:
            st["losses"] += 1
        if forfeit:
            st["forfeits"] += 1
        else:
            kills = _clamp_count(p.get("kills", 0))
            deaths = _clamp_count(p.get("deaths", 0))
            headshots = _clamp_count(p.get("headshots", 0))
            shots = _clamp_count(p.get("shots", 0))
            hits = min(_clamp_count(p.get("hits", 0)), shots)
            st["kills"] += kills
            st["deaths"] += deaths
            st["headshots"] += headshots
            st["shots"] += shots
            st["hits"] += hits
            st["rounds"] += _clamp_count(p.get("rounds", 0))
            st["survived"] += _clamp_count(p.get("survived", 0))
            st["missions"] += _clamp_count(p.get("missions", 0))
            st["team_kills"] += _clamp_count(p.get("team_kills", 0))
        st["play_seconds"] += seconds
        base = MATCH_COINS + (WIN_BONUS if won else 0)
        first = acc.get("first_match_day", "") != today
        if first:
            acc["first_match_day"] = today
        total = base + (FIRST_MATCH_COINS if first else 0)
        acc["coins"] = _clamp_count(acc.get("coins", 0)) + total
        acc["rev"] = int(acc.get("rev", 1)) + 1
        rewards.append({
            "account": aid, "won": won, "xp": 0, "sp": 0,
            "coins": total, "match_coins": base, "first_match": first,
            "ranked_up": False, "bags": 0, "dropped": 255, "sp_pct": 100, "xp_pct": 100,
            "special": 0, "set": 0, "clan_points": 0, "xp_capped": False, "levels_left": 25,
            "st": {
                "matches": st["matches"], "wins": st["wins"], "losses": st["losses"],
                "kills": st["kills"], "deaths": st["deaths"], "play_seconds": st["play_seconds"],
            },
        })
    reports[key] = now()
    if len(reports) > MAX_REPORT_KEYS:
        for old in sorted(reports, key=lambda k: reports[k])[:len(reports) - MAX_REPORT_KEYS]:
            reports.pop(old, None)
    store.save()
    return rewards


def me_for_server(store, acc):
    """The profile a signed server reads: me() plus owned/loadout/daily for progression."""
    return _account_me(store, acc)


# ── Signed password-reset tokens (printed by the host's CLI) ──────────────────

def make_reset_token(store, acc, ttl=RESET_SECONDS):
    payload = {
        "v": 1,
        "aid": acc["id"],
        "username": acc["username"],
        "rev": int(acc.get("rev", 1)),
        "exp": now() + int(ttl),
        "nonce": secrets.token_hex(8),
    }
    body = compact(payload)
    sig = store.sign_bytes(body)
    return b64u(body) + "." + b64u(sig)


def check_reset_token(store, token):
    text = str(token or "").strip()
    parts = text.split(".")
    if len(parts) != 2:
        return None, "The reset code is not valid."
    try:
        body = base64.urlsafe_b64decode(parts[0] + "=" * (-len(parts[0]) % 4))
        sig = base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4))
        if not ed25519.verify(body, sig, store.pub):
            return None, "The reset code is not valid."
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        return None, "The reset code is not valid."
    if not isinstance(payload, dict) or int(payload.get("exp", 0) or 0) < now():
        return None, "The reset code has run out. Ask the host for a new one."
    return payload, ""


def reset_password(store, username, token, new_password):
    payload, why = check_reset_token(store, token)
    if payload is None:
        return False, why
    acc = store.find_account(username)
    if not acc or int(acc.get("id", 0)) != int(payload.get("aid", 0) or 0) or str(acc.get("username", "")).lower() != str(payload.get("username", "")).lower():
        return False, "The reset code does not match that account."
    if int(acc.get("rev", 1)) != int(payload.get("rev", 0) or 0):
        return False, "The reset code is no longer valid. Ask the host for a new one."
    if len(new_password) < 6 or len(new_password) > 128:
        return False, "Password must be at least 6 characters."
    import hashlib
    from store import PBKDF2_ROUNDS
    salt = secrets.token_bytes(16)
    acc["salt"] = salt.hex()
    acc["hash"] = hashlib.pbkdf2_hmac("sha256", new_password.encode("utf-8"), salt, PBKDF2_ROUNDS).hex()
    acc["rev"] = int(acc.get("rev", 1)) + 1
    # Every old sign-in for this account is ended by a reset.
    for tok in [t for t, s in store.db["sessions"].items() if int(s.get("account", 0)) == int(acc["id"])]:
        store.db["sessions"].pop(tok, None)
    store.save()
    return True, "Password changed. Sign in with the new password."


def delete_account(store, acc, password):
    import hashlib
    import hmac
    from store import PBKDF2_ROUNDS
    salt = bytes.fromhex(acc["salt"])
    actual = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt, PBKDF2_ROUNDS)
    if not hmac.compare_digest(actual, bytes.fromhex(acc["hash"])):
        return False, "The password is not right."
    aid = int(acc["id"])
    db = store.db
    db["accounts"].pop(str(aid), None)
    for tok in [t for t, s in db["sessions"].items() if int(s.get("account", 0)) == aid]:
        db["sessions"].pop(tok, None)
    db["relations"].pop(str(aid), None)
    for rel in db["relations"].values():
        if isinstance(rel, dict):
            rel.pop(str(aid), None)
    db["presence"].pop(str(aid), None)
    db["ranked_records"].pop(str(aid), None)
    db["ranked_queue"] = [e for e in db.get("ranked_queue", []) if int(e.get("account", 0)) != aid]
    db["events"] = [e for e in db.get("events", []) if int(e.get("to", 0)) != aid]
    db["mail"] = [m for m in db.get("mail", []) if int(m.get("to", 0)) != aid]
    for cid in list(db.get("clans", {}).keys()):
        clan = db["clans"][cid]
        if int(clan.get("master", 0)) == aid:
            db["clans"].pop(cid, None)
            continue
        clan.get("members", {}).pop(str(aid), None)
        clan.get("applicants", {}).pop(str(aid), None)
        clan.get("invites", {}).pop(str(aid), None)
    store.save()
    return True, "Account deleted."
