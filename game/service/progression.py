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
import fairplay
from catalog import SLOT_CELLS, STARTER_CODES, WEAPON_BY_CODE, WEAPON_BY_ID, WEAPONS
from catalog_attachments import (ATTACH_SLOTS, ATTACHMENT_BY_CODE, ATTACHMENT_BY_ID, ATTACHMENTS, PART_LIMIT, PLATFORMS,
                               STARTER_ATTACHMENTS, compatible, gameplay_count, normalize_kit)
from catalog_cosmetics import (CAMO_BY_CODE, CAMO_BY_ID, CAMOS, LOOK_BY_CODE, LOOK_BY_ID, LOOKS, STARTER_LOOK,
                               camo_by_key, look_by_key, unlock_met, unlock_payload)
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
    before_xp = _clamp_count(acc.get("xp", 0), XP_RANK_MAX[-1])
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
    record["camos"] = {code: camo for code, camo in acc.get("camos", {}).items() if camo}
    record["look"] = str(acc.get("look", STARTER_LOOK) or STARTER_LOOK)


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
    # Starter parts (the standard receiver and ammo, starter reticle and skin) are owned by every
    # account, so a fresh profile already has a working Gunsmith kit.
    for code in STARTER_ATTACHMENTS:
        if code not in owned_attach:
            owned_attach.append(code)
    acc["owned_attachments"] = owned_attach
    chosen = {}
    raw_attach = acc.get("attachments") if isinstance(acc.get("attachments"), dict) else {}
    for wcode, slots in raw_attach.items():
        weapon = WEAPON_BY_CODE.get(str(wcode))
        if not weapon or not isinstance(slots, dict):
            continue
        clean = normalize_kit(weapon, slots, owned_attach)
        if clean:
            chosen[weapon["code"]] = clean
    acc["attachments"] = chosen

    # Weapon camos and operator looks (patches 1060-1099): earned by playing, or bought for coins.
    owned_camos = []
    for code in (acc.get("owned_camos") if isinstance(acc.get("owned_camos"), list) else []):
        code = str(code)
        item = camo_by_key(code)
        if item and item["code"] not in owned_camos:
            owned_camos.append(item["code"])
    for item in CAMOS:
        if item["code"] not in owned_camos and unlock_met(acc, item):
            owned_camos.append(item["code"])
    acc["owned_camos"] = owned_camos
    owned_looks = []
    for code in (acc.get("owned_looks") if isinstance(acc.get("owned_looks"), list) else []):
        code = str(code)
        item = look_by_key(code)
        if item and item["code"] not in owned_looks:
            owned_looks.append(item["code"])
    for item in LOOKS:
        if item["code"] not in owned_looks and (item.get("starter") or unlock_met(acc, item)):
            owned_looks.append(item["code"])
    acc["owned_looks"] = owned_looks
    chosen_camos = {}
    raw_camos = acc.get("camos") if isinstance(acc.get("camos"), dict) else {}
    for wcode, ccode in raw_camos.items():
        weapon = WEAPON_BY_CODE.get(str(wcode).upper()) or WEAPON_BY_CODE.get(str(wcode))
        item = camo_by_key(ccode)
        if not weapon or not item or weapon["code"] not in owned:
            continue
        if item["code"] not in owned_camos:
            continue
        chosen_camos[weapon["code"]] = item["code"]
    acc["camos"] = chosen_camos
    chosen_look = look_by_key(acc.get("look", STARTER_LOOK))
    if not chosen_look or chosen_look["code"] not in owned_looks:
        chosen_look = LOOK_BY_CODE[STARTER_LOOK]
    acc["look"] = chosen_look["code"]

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
    value["owned_camos"] = list(acc.get("owned_camos", []))
    value["camos"] = dict(acc.get("camos", {}))
    value["owned_looks"] = list(acc.get("owned_looks", []))
    value["look"] = str(acc.get("look", STARTER_LOOK) or STARTER_LOOK)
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

# -- moved to progression_extra.py (small files for upload; same API) ----
def shop_payload(store, acc):
    import progression_extra
    return progression_extra.shop_payload(store, acc)


def buy(store, acc, item_key):
    import progression_extra
    return progression_extra.buy(store, acc, item_key)


def save_loadout(store, acc, weapons, force=None, equipped=None, attachments=None, camos=None, look=None):
    import progression_extra
    return progression_extra.save_loadout(store, acc, weapons, force, equipped, attachments, camos, look)


def apply_report(store, body, ranked_mode=None, server_id=None, digest=None):
    import progression_extra
    return progression_extra.apply_report(store, body, ranked_mode, server_id, digest)


def me_for_server(store, acc):
    import progression_extra
    return progression_extra.me_for_server(store, acc)


def make_reset_token(store, acc, ttl=RESET_SECONDS):
    import progression_extra
    return progression_extra.make_reset_token(store, acc, ttl)


def check_reset_token(store, token):
    import progression_extra
    return progression_extra.check_reset_token(store, token)


def reset_password(store, username, token, new_password):
    import progression_extra
    return progression_extra.reset_password(store, username, token, new_password)


def delete_account(store, acc, password):
    import progression_extra
    return progression_extra.delete_account(store, acc, password)
