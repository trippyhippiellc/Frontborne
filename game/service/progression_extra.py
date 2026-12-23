"""Shop, loadout, signed match reports and account recovery for the Frontborne service.

Split from progression.py so each service file stays small; progression.py keeps
the XP/level tables and account helpers and re-exports these functions.
"""

import base64
import datetime
import hashlib
import json
import secrets
import time

import challenges
import ed25519
import fairplay
from progression import *  # noqa: F401,F403
from catalog_attachments import PART_LIMIT, PLATFORMS, gameplay_count
from catalog_cosmetics import CAMO_BY_ID, LOOK_BY_ID, camo_by_key, look_by_key
from progression import (
    _account_me,
    _clamp_count,
    _today,
    _slot_of_cell,
    _valid_cell,
    _sync_record,
    _placement_bonus,
    RESET_SECONDS,
    XP_MATCH,
    XP_KILL,
    XP_ASSIST,
    XP_OBJECTIVE,
    XP_HEADSHOT,
    XP_WIN,
    XP_FORFEIT,
    XP_PLACEMENT_FIRST,
    XP_PLACEMENT_TOP3,
    XP_PLACEMENT_TOP10,
    XP_PLACEMENT_OTHER,
    SP_PER_XP,
    MATCH_COINS,
    WIN_BONUS,
    FIRST_MATCH_COINS,
    MAX_REPORT_KEYS,
)
from store import b64u, compact, default_stats, now

def shop_payload(store, acc):
    ensure_account(acc)
    owned = set(acc["owned"])
    items = []
    for w in WEAPONS:
        items.append({
            "id": w["id"], "code": w["code"], "name": w["name"], "model": w["model"],
            "slot": w["slot"], "klass": w["klass"], "price": w["price"],
            "starter": w["code"] in STARTER_CODES, "owned": w["code"] in owned,
            "kind": "weapon", "force": 0xFF, "tab": "",
        })
    owned_forces = set(acc.get("owned_forces", []))
    for f in FORCES:
        items.append({
            "id": f["id"], "code": f["code"], "name": f["name"], "model": "",
            "slot": "force", "klass": "Force", "price": f["price"],
            "starter": f["id"] in STARTER_FORCES, "owned": f["id"] in owned_forces,
            "kind": "force", "force": f["id"], "tab": "",
        })
    owned_items = set(acc.get("owned_items", []))
    for it in ITEMS:
        items.append({
            "id": it["id"], "code": it["code"], "name": it["name"], "model": "",
            "slot": it["kind"], "klass": it["tab"] or it["boost"], "price": it["price"],
            "starter": False, "owned": it["code"] in owned_items,
            "kind": "item", "force": it["force"], "tab": it["tab"],
        })
    owned_attach = set(acc.get("owned_attachments", []))
    for at in ATTACHMENTS:
        classes = sorted({PLATFORMS[m]["klass"] for m in at["platforms"] if m in PLATFORMS})
        items.append({
            "id": at["id"], "code": at["code"], "name": at["name"], "model": "",
            "slot": at["slot"], "klass": ", ".join(classes), "price": at["price"],
            "starter": bool(at["starter"]), "owned": at["code"] in owned_attach,
            "kind": "attachment", "force": 0xFF, "tab": at["slot"],
            "classes": classes, "platforms": list(at["platforms"]), "mods": dict(at["changes"]),
            "asset": at["asset"], "cosmetic": bool(at["cosmetic"]),
            "unlock_level": int(at["unlock_level"]), "color": at["color"],
        })
    owned_camo_set = set(acc.get("owned_camos", []))
    for c in CAMOS:
        items.append({
            "id": c["id"], "code": c["code"], "name": c["name"], "model": "",
            "slot": "camo", "klass": "Camo", "price": c["price"],
            "starter": False, "owned": c["code"] in owned_camo_set,
            "kind": "camo", "force": 0xFF, "tab": "",
            "light": c["light"], "dark": c["dark"], "unlock": unlock_payload(acc, c),
        })
    owned_look_set = set(acc.get("owned_looks", []))
    for lo in LOOKS:
        items.append({
            "id": lo["id"], "code": lo["code"], "name": lo["name"], "model": "",
            "slot": "look", "klass": "Look", "price": lo["price"],
            "starter": bool(lo.get("starter")), "owned": lo["code"] in owned_look_set,
            "kind": "look", "force": 0xFF, "tab": "",
            "colors": dict(lo["colors"]), "unlock": unlock_payload(acc, lo),
        })
    return {
        "ok": True, "coins": acc.get("coins", 0), "owned": list(acc["owned"]),
        "owned_forces": list(acc.get("owned_forces", [])),
        "owned_items": list(acc.get("owned_items", [])),
        "owned_attachments": list(acc.get("owned_attachments", [])),
        "owned_camos": list(acc.get("owned_camos", [])),
        "camos": dict(acc.get("camos", {})),
        "owned_looks": list(acc.get("owned_looks", [])),
        "look": str(acc.get("look", STARTER_LOOK) or STARTER_LOOK),
        "force": int(acc.get("force", 0)), "equipped_items": list(acc.get("equipped_items", [])),
        "attachments": {code: dict(slots) for code, slots in acc.get("attachments", {}).items()},
        "loadout": list(acc["loadout"]), "items": items, "me": _account_me(store, acc),
    }


def _resolve_item(item_key):
    """Return (kind, entry) for a weapon code/id, a force code F0..F11, or a gear item code/id."""
    text = str(item_key if item_key is not None else "").strip()
    if not text:
        return None, None
    if text.upper().startswith("F") and text[1:].isdigit():
        f = FORCE_BY_ID.get(int(text[1:]))
        if f:
            return "force", f
    if text.isdigit():
        n = int(text)
        if n in WEAPON_BY_ID:
            return "weapon", WEAPON_BY_ID[n]
        if n in ITEM_BY_ID:
            return "item", ITEM_BY_ID[n]
        if n in ATTACHMENT_BY_ID:
            return "attachment", ATTACHMENT_BY_ID[n]
        if n in CAMO_BY_ID:
            return "camo", CAMO_BY_ID[n]
        if n in LOOK_BY_ID:
            return "look", LOOK_BY_ID[n]
    w = WEAPON_BY_CODE.get(text.upper()) or WEAPON_BY_CODE.get(text)
    if w:
        return "weapon", w
    it = ITEM_BY_CODE.get(text.upper()) or ITEM_BY_CODE.get(text)
    if it:
        return "item", it
    at = ATTACHMENT_BY_CODE.get(text.upper()) or ATTACHMENT_BY_CODE.get(text)
    if at:
        return "attachment", at
    cm = camo_by_key(text)
    if cm:
        return "camo", cm
    lk = look_by_key(text)
    if lk:
        return "look", lk
    return None, None


def buy(store, acc, item_key):
    ensure_account(acc)
    kind, item = _resolve_item(item_key)
    if item is None:
        return 404, "That item is not in the Frontborne shop."
    if kind == "weapon":
        code = item["code"]
        if code in acc["owned"]:
            return 409, "You already own " + item["name"] + "."
    elif kind == "force":
        code = item["code"]
        if item["id"] in acc["owned_forces"]:
            return 409, "You already own " + item["name"] + "."
    else:
        code = item["code"]
        if kind == "attachment":
            if code in acc["owned_attachments"]:
                return 409, "You already own " + item["name"] + "."
        elif kind == "camo":
            if code in acc.get("owned_camos", []):
                return 409, "You already own " + item["name"] + "."
        elif kind == "look":
            if code in acc.get("owned_looks", []):
                return 409, "You already own " + item["name"] + "."
        elif code in acc["owned_items"]:
            return 409, "You already own " + item["name"] + "."
    price = int(item["price"])
    coins = _clamp_count(acc.get("coins", 0))
    if coins < price:
        return 402, "Not enough coins for " + item["name"] + " (needs %d, you have %d)." % (price, coins)
    acc["coins"] = coins - price
    if kind == "weapon":
        acc["owned"].append(code)
    elif kind == "force":
        acc["owned_forces"].append(int(item["id"]))
    elif kind == "attachment":
        acc["owned_attachments"].append(code)
    elif kind == "camo":
        acc["owned_camos"].append(code)
    elif kind == "look":
        acc["owned_looks"].append(code)
    else:
        acc["owned_items"].append(code)
    acc["rev"] = int(acc.get("rev", 1)) + 1
    _sync_record(acc)
    store.save()
    return 200, "Bought " + item["name"] + " for %d coins." % price


def save_loadout(store, acc, weapons, force=None, equipped=None, attachments=None, camos=None, look=None):
    ensure_account(acc)
    if weapons is not None:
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
        text = str(force).strip()
        if text.upper().startswith("F"):
            text = text[1:]
        try:
            fid = int(text)
        except (TypeError, ValueError):
            return False, "That force is not in the Frontborne roster."
        if fid not in FORCE_BY_ID:
            return False, "That force is not in the Frontborne roster."
        if fid not in acc["owned_forces"]:
            return False, "You do not own " + FORCE_BY_ID[fid]["name"] + "."
        acc["force"] = fid
    if equipped is not None:
        if not isinstance(equipped, list):
            return False, "Equipped gear must be a list."
        if len(equipped) > 16:
            return False, "Too many gear pieces equipped."
        chosen = []
        slots = set()
        for raw_code in equipped:
            code = str(raw_code or "").strip()
            if not code:
                continue
            it = ITEM_BY_CODE.get(code.upper()) or ITEM_BY_CODE.get(code)
            if not it:
                return False, "That gear is not in the Frontborne roster."
            if it["kind"] != "part":
                return False, it["name"] + " is not a wearable part."
            if it["code"] not in acc["owned_items"]:
                return False, "You do not own " + it["name"] + "."
            if it["force"] != acc["force"] and it["force"] != 0xFF:
                return False, it["name"] + " does not fit this force."
            if it["slot"] in slots:
                return False, "Only one " + it["tab"] + " part can be worn at a time."
            slots.add(it["slot"])
            chosen.append(it["code"])
        acc["equipped_items"] = chosen
    if attachments is not None:
        if not isinstance(attachments, dict):
            return False, "Attachments must be an object keyed by weapon code."
        owned = set(acc["owned"])
        owned_attach = set(acc.get("owned_attachments", []))
        chosen_kits = {code: dict(slots) for code, slots in acc.get("attachments", {}).items()}
        for wcode, slots in attachments.items():
            weapon = WEAPON_BY_CODE.get(str(wcode).upper()) or WEAPON_BY_CODE.get(str(wcode))
            if weapon is None:
                return False, "That weapon is not in the Frontborne roster."
            if weapon["code"] not in owned:
                return False, "You do not own " + weapon["name"] + "."
            if not isinstance(slots, dict):
                return False, "A weapon's attachments must be an object keyed by slot."
            kit = dict(chosen_kits.get(weapon["code"], {}))
            for slot, raw_code in slots.items():
                if slot not in ATTACH_SLOTS:
                    return False, "There is no " + str(slot) + " attachment slot."
                acode = str(raw_code or "").strip()
                if not acode:
                    kit.pop(slot, None)
                    continue
                item = ATTACHMENT_BY_CODE.get(acode.upper()) or ATTACHMENT_BY_CODE.get(acode)
                if item is None:
                    return False, "That attachment is not in the Frontborne catalog."
                if item["code"] not in owned_attach:
                    return False, "You do not own " + item["name"] + "."
                if item["slot"] != slot:
                    return False, item["name"] + " is not a " + slot + " attachment."
                if not compatible(item, weapon):
                    return False, item["name"] + " does not fit the " + weapon["name"] + "."
                kit[slot] = item["code"]
            if gameplay_count(kit) > PART_LIMIT:
                return False, "A kit can carry at most %d gameplay parts (cosmetics do not count)." % PART_LIMIT
            if kit:
                chosen_kits[weapon["code"]] = kit
            else:
                chosen_kits.pop(weapon["code"], None)
        acc["attachments"] = chosen_kits
    if camos is not None:
        if not isinstance(camos, dict):
            return False, "Camos must be an object keyed by weapon code."
        owned = set(acc["owned"])
        owned_camos = set(acc.get("owned_camos", []))
        chosen_camos = dict(acc.get("camos", {}))
        for wcode, raw_code in camos.items():
            weapon = WEAPON_BY_CODE.get(str(wcode).upper()) or WEAPON_BY_CODE.get(str(wcode))
            if weapon is None:
                return False, "That weapon is not in the Frontborne roster."
            if weapon["code"] not in owned:
                return False, "You do not own " + weapon["name"] + "."
            ccode = str(raw_code or "").strip()
            if not ccode or ccode.upper() in ("NONE", "CAM00"):
                chosen_camos.pop(weapon["code"], None)
                continue
            item = camo_by_key(ccode)
            if item is None:
                return False, "That camo is not in the Frontborne catalog."
            if item["code"] not in owned_camos:
                return False, "You do not own " + item["name"] + "."
            chosen_camos[weapon["code"]] = item["code"]
        acc["camos"] = chosen_camos
    if look is not None:
        item = look_by_key(look)
        if item is None:
            return False, "That operator look is not in the Frontborne catalog."
        if item["code"] not in acc.get("owned_looks", []):
            return False, "You do not own " + item["name"] + "."
        acc["look"] = item["code"]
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


def apply_report(store, body, ranked_mode=None, server_id=None, digest=None):
    """Apply one signed server match report (stats, XP, SP, coins, first-match bonus, challenges).

    Returns the per-account rewards list for the server's MatchRewards reply. A report key
    already handled is ignored, so a retried report cannot pay twice. ranked_mode is the
    ranked queue mode ("tdm", "sd", "br") when the report is a ranked match result.
    Banned accounts are skipped: they get no stats, coins or rewards from a report.
    """
    if not isinstance(body, dict):
        return []
    key = _report_key(body)
    if not key:
        return []
    reports = store.db.setdefault("match_reports", {})
    if key in reports:
        return []
    players = body.get("players")
    if not isinstance(players, list) or not players:
        reports[key] = fairplay.claim_entry(body, server_id, digest)
        return []
    today = _today()
    seconds = _clamp_count(body.get("seconds", 0), 6 * 3600)
    digest = digest or fairplay.report_digest(body)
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
        if not acc or store.is_banned(acc):
            continue
        ensure_account(acc)
        st = acc["stats"]
        clean_counts = fairplay.clamp_counts(p, seconds)
        p = dict(p, **clean_counts)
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
        kills = assists = headshots = place = 0
        if forfeit:
            st["forfeits"] += 1
        else:
            kills = clean_counts["kills"]
            deaths = clean_counts["deaths"]
            headshots = clean_counts["headshots"]
            shots = clean_counts["shots"]
            hits = clean_counts["hits"]
            assists = clean_counts["assists"]
            try:
                raw_place = int(p.get("place", 0) or 0)
            except (TypeError, ValueError):
                raw_place = 0
            place = raw_place if raw_place > 0 else 0
            st["kills"] += kills
            st["deaths"] += deaths
            st["headshots"] += headshots
            st["shots"] += shots
            st["hits"] += hits
            st["assists"] += assists
            st["rounds"] += clean_counts["rounds"]
            st["survived"] += clean_counts["survived"]
            st["missions"] += clean_counts["missions"]
            st["team_kills"] += clean_counts["team_kills"]
        st["play_seconds"] += seconds
        # XP and SP: kills, assists, objectives, headshots, a win and (for BR) placement.
        try:
            mode_num = int(body.get("mode", -1))
        except (TypeError, ValueError):
            mode_num = -1
        is_br = ranked_mode == "br" or mode_num in (12, 13) or bool(body.get("battle_royale"))
        if forfeit:
            xp = XP_FORFEIT
        else:
            xp = (XP_MATCH + min(kills, 100) * XP_KILL + min(assists, 100) * XP_ASSIST
                  + min(clean_counts["missions"], 100) * XP_OBJECTIVE
                  + min(headshots, kills) * XP_HEADSHOT + (XP_WIN if won else 0))
            if is_br and place:
                xp += _placement_bonus(place)
        sp_match = xp // SP_PER_XP
        grant = grant_xp(acc, xp)
        sp_total = sp_match + int(grant["sp_bonus"])
        if sp_match:
            acc["sp"] = _clamp_count(acc.get("sp", 0)) + sp_match
        # Daily and weekly challenge progress from this match.
        deltas = challenges.metric_deltas(p, body, won, place if place else None, ranked_mode)
        done = challenges.advance(acc, deltas)
        base = MATCH_COINS + (WIN_BONUS if won else 0)
        first = acc.get("first_match_day", "") != today
        if first:
            acc["first_match_day"] = today
        total = base + (FIRST_MATCH_COINS if first else 0)
        acc["coins"] = _clamp_count(acc.get("coins", 0)) + total
        acc["rev"] = int(acc.get("rev", 1)) + 1
        rewards.append({
            "account": aid, "won": won, "xp": int(grant["xp"]), "sp": sp_total,
            "level": int(grant["level"]), "rank": grant["rank"],
            "levels_gained": int(grant["levels_gained"]), "sp_bonus": int(grant["sp_bonus"]),
            "crates": int(grant["crates"]), "level_up": int(grant["levels_gained"]) > 0,
            "place": place if is_br else 0,
            "challenges_done": done,
            "coins": total, "match_coins": base, "first_match": first,
            "ranked_up": False, "bags": 0, "dropped": 255, "sp_pct": 100, "xp_pct": 100,
            "special": 0, "set": 0, "clan_points": 0, "xp_capped": False, "levels_left": 25,
            "st": {
                "matches": st["matches"], "wins": st["wins"], "losses": st["losses"],
                "kills": st["kills"], "deaths": st["deaths"], "assists": st["assists"],
                "play_seconds": st["play_seconds"],
            },
        })
    reports[key] = fairplay.claim_entry(body, server_id, digest)
    if len(reports) > MAX_REPORT_KEYS:
        for old in sorted(reports, key=lambda k: fairplay.entry_time(reports[k]))[:len(reports) - MAX_REPORT_KEYS]:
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
    db["quick_queue"] = [e for e in db.get("quick_queue", []) if int(e.get("account", 0)) != aid]
    # Pending assigned matches that included this account can no longer be completed.
    for matches in (db.get("ranked_matches", {}), db.get("quick_matches", {})):
        for match in matches.values():
            if match.get("status") == "assigned" and any(int(p.get("account", 0)) == aid for p in match.get("players", [])):
                match["status"] = "abandoned"
                match["abandoned_at"] = now()
    # Hosted servers owned by the account, their join codes and reconnect windows go too.
    owned_servers = [sid for sid, server in db.get("servers", {}).items()
                     if int(server.get("owner", 0) or 0) == aid and not server.get("code_registered")]
    for sid in owned_servers:
        db["servers"].pop(sid, None)
    owned_ids = set(int(sid) for sid in owned_servers if str(sid).isdigit())
    db["joincodes"] = {code: rec for code, rec in db.get("joincodes", {}).items()
                        if int(rec.get("server", 0) or 0) not in owned_ids and int(rec.get("owner", 0) or 0) != aid}
    db["reconnects"] = {key: rec for key, rec in db.get("reconnects", {}).items()
                        if int(rec.get("server", 0) or 0) not in owned_ids and int(rec.get("account", 0) or 0) != aid}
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
