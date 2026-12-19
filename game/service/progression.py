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

import challenges
import ed25519
from catalog import SLOT_CELLS, STARTER_CODES, WEAPON_BY_CODE, WEAPON_BY_ID, WEAPONS
from catalog_attachments import ATTACH_SLOTS, ATTACHMENT_BY_CODE, ATTACHMENT_BY_ID, ATTACHMENTS, compatible
from catalog_gear import FORCE_BY_CODE, FORCE_BY_ID, FORCES, ITEM_BY_CODE, ITEM_BY_ID, ITEMS, STARTER_FORCES
from store import b64u, compact, default_stats, now

MATCH_COINS = 10
WIN_BONUS = 10
FIRST_MATCH_COINS = 25
DAILY_COINS = 25
RESET_SECONDS = 15 * 60
MAX_REPORT_KEYS = 5000

# ── XP, levels and SP ──────────────────────────────────────────────────────────
# The level table is the game's own military rank table (Shared/Game/Rules.cpp kRanks),
# so the service's level and client rank_name(xp) always agree.
XP_RANK_MAX = (
    3499, 4055, 4666, 5338, 6077, 6890, 7785, 8769, 9852, 11042, 12352, 13793, 15378,
    17121, 19039, 21149, 23469, 26022, 28829, 31918, 35315, 39392, 44284, 50155, 57200,
    65654, 75798, 87972, 102580, 120110, 141145, 166388, 196680, 233029, 276649, 328993,
    391805, 467180, 557630, 666169, 796417, 952714, 1140271, 1365339, 1635420, 1959518,
    2348436, 2815137, 3375178, 4047228, 4853687, 5821438, 6982739, 8376301, 10048575,
    12055304, 14463379, 17353068, 20820696, 24981849, 29975232, 35967292, 43157765,
    51786331, 62140611, 74565747, 88233397, 103267812, 119805668, 137997309, 158008115,
    180020002, 204233077, 230867460, 300000000,
)
XP_RANK_SHORT = (
    "PVT", "PV2", "PFC", "CPL", "SGT", "SSG1", "SSG2", "SSG3", "SSG4", "SSG5", "SFC1",
    "SFC2", "SFC3", "SFC4", "SFC5", "MSG1", "MSG2", "MSG3", "MSG4", "MSG5", "2LT1", "2LT2",
    "2LT3", "2LT4", "2LT5", "1LT1", "1LT2", "1LT3", "1LT4", "1LT5", "CPT1", "CPT2", "CPT3",
    "CPT4", "CPT5", "MAJ1", "MAJ2", "MAJ3", "MAJ4", "MAJ5", "LTC1", "LTC2", "LTC3", "LTC4",
    "LTC5", "COL1", "COL2", "COL3", "COL4", "COL5", "BG1", "BG2", "BG3", "BG4", "BG5", "MG1",
    "MG2", "MG3", "MG4", "MG5", "LTG1", "LTG2", "LTG3", "LTG4", "LTG5", "GEN1", "GEN2", "GEN3",
    "GEN4", "GEN5", "GA1", "GA2", "GA3", "GA4", "GA5",
)
XP_RANK_NAME = (
    "Private", "Private 2nd Class", "Private 1st Class", "Corporal", "Sergeant", "Staff Sergeant",
    "Staff Sergeant", "Staff Sergeant", "Staff Sergeant", "Staff Sergeant", "Sergeant 1st Class",
    "Sergeant 1st Class", "Sergeant 1st Class", "Sergeant 1st Class", "Sergeant 1st Class",
    "Master Sergeant", "Master Sergeant", "Master Sergeant", "Master Sergeant", "Master Sergeant",
    "2nd Lieutenant", "2nd Lieutenant", "2nd Lieutenant", "2nd Lieutenant", "2nd Lieutenant",
    "1st Lieutenant", "1st Lieutenant", "1st Lieutenant", "1st Lieutenant", "1st Lieutenant",
    "Captain", "Captain", "Captain", "Captain", "Captain", "Major", "Major", "Major", "Major",
    "Major", "Lieutenant Colonel", "Lieutenant Colonel", "Lieutenant Colonel", "Lieutenant Colonel",
    "Lieutenant Colonel", "Colonel", "Colonel", "Colonel", "Colonel", "Colonel", "Brigadier General",
    "Brigadier General", "Brigadier General", "Brigadier General", "Brigadier General",
    "Major General", "Major General", "Major General", "Major General", "Major General",
    "Lieutenant General", "Lieutenant General", "Lieutenant General", "Lieutenant General",
    "Lieutenant General", "General", "General", "General", "General", "General",
    "General of the Army", "General of the Army", "General of the Army", "General of the Army",
    "General of the Army",
)

# XP rules per match (all from the signed report).
XP_MATCH = 100
XP_KILL = 25
XP_ASSIST = 15
XP_OBJECTIVE = 40
XP_HEADSHOT = 5
XP_WIN = 150
XP_FORFEIT = 25
XP_PLACEMENT_FIRST = 300
XP_PLACEMENT_TOP3 = 150
XP_PLACEMENT_TOP10 = 75
XP_PLACEMENT_OTHER = 25
SP_PER_XP = 10            # 1 SP for every 10 XP earned in a match
SP_LEVEL_UP = 100         # extra SP for each level gained
CRATE_EVERY_LEVELS = 5    # a crate for every 5th level reached


def xp_level(xp):
    """Level index 0..74 for an XP total, the same rule as the game's rank_for_xp."""
    try:
        value = max(0, int(xp))
    except (TypeError, ValueError):
        value = 0
    for i, top in enumerate(XP_RANK_MAX):
        if value <= top:
            return i
    return len(XP_RANK_MAX) - 1


def xp_level_floor(level):
    level = max(0, min(int(level), len(XP_RANK_MAX) - 1))
    return 0 if level <= 0 else XP_RANK_MAX[level - 1] + 1


def xp_level_ceiling(level):
    level = max(0, min(int(level), len(XP_RANK_MAX) - 1))
    return XP_RANK_MAX[level]


def grant_xp(acc, amount):
    """Add XP to an account and pay level-up rewards (SP each level, a crate every 5 levels)."""
    try:
        amount = max(0, min(int(amount), 10_000_000))
    except (TypeError, ValueError):
        amount = 0
    before_xp = _clamp_count(acc.get("xp", 0))
    before_level = xp_level(before_xp)
    acc["xp"] = min(before_xp + amount, XP_RANK_MAX[-1])
    after_level = xp_level(acc["xp"])
    levels = max(0, after_level - before_level)
    sp_bonus = levels * SP_LEVEL_UP
    crates = max(0, after_level // CRATE_EVERY_LEVELS - before_level // CRATE_EVERY_LEVELS)
    if sp_bonus:
        acc["sp"] = _clamp_count(acc.get("sp", 0)) + sp_bonus
    if crates:
        acc["crates"] = _clamp_count(acc.get("crates", 0)) + crates
    return {
        "xp": amount,
        "sp_bonus": sp_bonus,
        "levels_gained": levels,
        "level": after_level,
        "rank": XP_RANK_SHORT[after_level],
        "crates": crates,
    }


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
    # Character forces and gear the way the game server reads them (Server/Source/Accounts.cpp).
    record["forces"] = {str(fid): 0 for fid in acc.get("owned_forces", [])}
    record["force"] = int(acc.get("force", 0))
    items = []
    equipped = []
    for code in acc.get("owned_items", []):
        it = ITEM_BY_CODE.get(code)
        if not it:
            continue
        items.append({"id": int(it["id"]), "exp": 0, "uses": 0 if it["kind"] == "part" else 1})
    for code in acc.get("equipped_items", []):
        it = ITEM_BY_CODE.get(code)
        if it and it["kind"] == "part":
            equipped.append(int(it["id"]))
    record["items"] = items
    record["equipped"] = equipped
    record["owned_attachments"] = list(acc.get("owned_attachments", []))
    record["attachments"] = {code: dict(slots) for code, slots in acc.get("attachments", {}).items() if slots}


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
                "team_kills", "missions", "attended", "rounds", "survived", "shots", "hits", "play_seconds",
                "assists"):
        stats[key] = _clamp_count(stats.get(key, 0))

    acc["coins"] = _clamp_count(acc.get("coins", 0))
    acc["xp"] = _clamp_count(acc.get("xp", 0), XP_RANK_MAX[-1])
    acc["sp"] = _clamp_count(acc.get("sp", 0))
    acc["crates"] = _clamp_count(acc.get("crates", 0))
    acc.setdefault("daily_claim", "")
    acc.setdefault("first_match_day", "")
    challenges.ensure(acc)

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

    owned_forces = []
    for fid in (acc.get("owned_forces") if isinstance(acc.get("owned_forces"), list) else []) + list(STARTER_FORCES):
        try:
            fid = int(fid)
        except (TypeError, ValueError):
            continue
        if fid in FORCE_BY_ID and fid not in owned_forces:
            owned_forces.append(fid)
    for key in (record.get("forces") or {}):
        try:
            fid = int(key)
        except (TypeError, ValueError):
            continue
        if fid in FORCE_BY_ID and fid not in owned_forces:
            owned_forces.append(fid)
    acc["owned_forces"] = owned_forces

    owned_items = []
    for code in (acc.get("owned_items") if isinstance(acc.get("owned_items"), list) else []):
        code = str(code)
        if code in ITEM_BY_CODE and code not in owned_items:
            owned_items.append(code)
    for it in (record.get("items") or []):
        if isinstance(it, dict):
            t = ITEM_BY_ID.get(int(it.get("id", 0) or 0))
            if t and t["code"] not in owned_items:
                owned_items.append(t["code"])
    acc["owned_items"] = owned_items

    try:
        acc["force"] = int(acc.get("force", record.get("force", 0)) or 0)
    except (TypeError, ValueError):
        acc["force"] = 0
    if acc["force"] not in owned_forces:
        acc["force"] = owned_forces[0] if owned_forces else 0

    equipped = []
    for code in (acc.get("equipped_items") if isinstance(acc.get("equipped_items"), list) else []):
        it = ITEM_BY_CODE.get(str(code))
        if it and it["kind"] == "part" and it["code"] in owned_items and it["force"] == acc["force"] and it["code"] not in equipped:
            equipped.append(it["code"])
    if not equipped:
        for eid in (record.get("equipped") or []):
            try:
                it = ITEM_BY_ID.get(int(eid))
            except (TypeError, ValueError):
                it = None
            if it and it["kind"] == "part" and it["code"] in owned_items and it["force"] == acc["force"] and it["code"] not in equipped:
                equipped.append(it["code"])
    acc["equipped_items"] = equipped

    owned_attach = []
    for code in (acc.get("owned_attachments") if isinstance(acc.get("owned_attachments"), list) else []):
        code = str(code)
        if code in ATTACHMENT_BY_CODE and code not in owned_attach:
            owned_attach.append(code)
    acc["owned_attachments"] = owned_attach
    chosen = {}
    raw_attach = acc.get("attachments") if isinstance(acc.get("attachments"), dict) else {}
    for wcode, slots in raw_attach.items():
        weapon = WEAPON_BY_CODE.get(str(wcode))
        if not weapon or not isinstance(slots, dict):
            continue
        clean = {}
        for slot, acode in slots.items():
            if slot not in ATTACH_SLOTS:
                continue
            item = ATTACHMENT_BY_CODE.get(str(acode))
            if not item or item["code"] not in owned_attach:
                continue
            if item["slot"] != slot or not compatible(item, weapon):
                continue
            clean[slot] = item["code"]
        if clean:
            chosen[weapon["code"]] = clean
    acc["attachments"] = chosen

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
    value["owned_forces"] = list(acc.get("owned_forces", []))
    value["owned_items"] = list(acc.get("owned_items", []))
    value["force"] = int(acc.get("force", 0))
    value["equipped_items"] = list(acc.get("equipped_items", []))
    value["owned_attachments"] = list(acc.get("owned_attachments", []))
    value["attachments"] = {code: dict(slots) for code, slots in acc.get("attachments", {}).items()}
    value["daily"] = daily_payload(acc)
    level = xp_level(acc.get("xp", 0))
    value["level"] = level
    value["rank"] = XP_RANK_SHORT[level]
    value["rank_name"] = XP_RANK_NAME[level]
    value["xp_next"] = xp_level_ceiling(level)
    value["crates"] = _clamp_count(acc.get("crates", 0))
    value["challenges"] = challenges.payload(acc)
    return value


def daily_payload(acc):
    ensure_account(acc)
    claimed = acc.get("daily_claim", "") == _today()
    return {"amount": DAILY_COINS, "available": not claimed, "claimed": claimed, "coins": acc.get("coins", 0)}


def rewards_payload(acc):
    ensure_account(acc)
    daily = daily_payload(acc)
    ch = challenges.payload(acc)
    quests = []
    for entry in ch["daily"] + ch["weekly"]:
        quests.append({
            "id": entry["id"], "kind": entry["kind"], "title": entry["title"],
            "metric": entry["metric"], "progress": entry["progress"], "target": entry["target"],
            "complete": entry["complete"], "claimed": entry["claimed"], "reward": entry["reward"],
            "period": entry["period"],
        })
    out = {
        "now": now(), "day_ends": challenges.next_reset("daily"), "minutes": 0, "play": [], "play_claimed": 0,
        "week": [], "week_at": 0, "signed_today": daily["claimed"], "quests": quests,
        "challenges": ch, "week_ends": challenges.next_reset("weekly"),
        "all_quests_sp": sum(int(q["reward"].get("sp", 0)) for q in quests),
        "all_quests_box": 0,
        "all_claimed": bool(quests) and all(q["claimed"] for q in quests),
        "boxes": [], "events": [], "tables": [],
        "daily": daily,
    }
    return out


def challenges_payload(acc):
    ensure_account(acc)
    out = challenges.payload(acc)
    out["day_ends"] = challenges.next_reset("daily")
    out["week_ends"] = challenges.next_reset("weekly")
    return out


def claim_challenge(store, acc, challenge_id):
    ensure_account(acc)
    ok, text, reward = challenges.claim(store, acc, challenge_id, grant_xp)
    return ok, text, reward


def _placement_bonus(place):
    if place is None:
        return 0
    if place == 1:
        return XP_PLACEMENT_FIRST
    if place <= 3:
        return XP_PLACEMENT_TOP3
    if place <= 10:
        return XP_PLACEMENT_TOP10
    return XP_PLACEMENT_OTHER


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
        items.append({
            "id": at["id"], "code": at["code"], "name": at["name"], "model": "",
            "slot": at["slot"], "klass": ", ".join(at["classes"]), "price": at["price"],
            "starter": False, "owned": at["code"] in owned_attach,
            "kind": "attachment", "force": 0xFF, "tab": at["slot"],
            "classes": list(at["classes"]), "mods": dict(at["mods"]), "color": at["color"],
        })
    return {
        "ok": True, "coins": acc.get("coins", 0), "owned": list(acc["owned"]),
        "owned_forces": list(acc.get("owned_forces", [])),
        "owned_items": list(acc.get("owned_items", [])),
        "owned_attachments": list(acc.get("owned_attachments", [])),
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
    w = WEAPON_BY_CODE.get(text.upper()) or WEAPON_BY_CODE.get(text)
    if w:
        return "weapon", w
    it = ITEM_BY_CODE.get(text.upper()) or ITEM_BY_CODE.get(text)
    if it:
        return "item", it
    at = ATTACHMENT_BY_CODE.get(text.upper()) or ATTACHMENT_BY_CODE.get(text)
    if at:
        return "attachment", at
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
    else:
        acc["owned_items"].append(code)
    acc["rev"] = int(acc.get("rev", 1)) + 1
    _sync_record(acc)
    store.save()
    return 200, "Bought " + item["name"] + " for %d coins." % price


def save_loadout(store, acc, weapons, force=None, equipped=None, attachments=None):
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
            if kit:
                chosen_kits[weapon["code"]] = kit
            else:
                chosen_kits.pop(weapon["code"], None)
        acc["attachments"] = chosen_kits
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


def apply_report(store, body, ranked_mode=None):
    """Apply one signed server match report (stats, XP, SP, coins, first-match bonus, challenges).

    Returns the per-account rewards list for the server's MatchRewards reply. A report key
    already handled is ignored, so a retried report cannot pay twice. ranked_mode is the
    ranked queue mode ("tdm", "sd", "br") when the report is a ranked match result.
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
        kills = assists = headshots = place = 0
        if forfeit:
            st["forfeits"] += 1
        else:
            kills = _clamp_count(p.get("kills", 0))
            deaths = _clamp_count(p.get("deaths", 0))
            headshots = _clamp_count(p.get("headshots", 0))
            shots = _clamp_count(p.get("shots", 0))
            hits = min(_clamp_count(p.get("hits", 0)), shots)
            assists = _clamp_count(p.get("assists", 0))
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
            st["rounds"] += _clamp_count(p.get("rounds", 0))
            st["survived"] += _clamp_count(p.get("survived", 0))
            st["missions"] += _clamp_count(p.get("missions", 0))
            st["team_kills"] += _clamp_count(p.get("team_kills", 0))
        st["play_seconds"] += seconds
        # XP and SP: kills, assists, objectives, headshots, a win and (for BR) placement.
        try:
            mode_num = int(body.get("mode", -1))
        except (TypeError, ValueError):
            mode_num = -1
        is_br = ranked_mode == "br" or mode_num == 13 or bool(body.get("battle_royale"))
        if forfeit:
            xp = XP_FORFEIT
        else:
            xp = (XP_MATCH + min(kills, 100) * XP_KILL + min(assists, 100) * XP_ASSIST
                  + min(_clamp_count(p.get("missions", 0)), 100) * XP_OBJECTIVE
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
