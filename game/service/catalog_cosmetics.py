"""Frontborne weapon camos and operator looks (patches 1060-1099).

Original cosmetics made for Frontborne. The table mirrors Shared/Game/Cosmetics.hpp: the same
ids, codes, names, colours, coin prices and unlock text. A camo is a procedural recolour done in
the model shader at draw time (two colours and a pattern id, no textures); an operator look
recolours the soldier's uniform parts by class (helmet, jacket, vest, trousers, gloves, accent).

Every cosmetic can be earned by playing: each has one simple condition taken from the
progression data the service already keeps (rank/level, kills, wins, headshots). A condition met
is granted for free by the service (progression.ensure_account). A cosmetic not yet earned can
be bought with coins in the existing shop flow. The starter look (LOOK01) is always owned.
"""


def _c(cid, code, name, price, metric, target, text, light, dark):
    return {
        "id": cid, "code": code, "name": name, "price": price,
        "unlock": {"metric": metric, "target": target, "text": text},
        "light": light, "dark": dark,
    }


def _l(lid, code, name, price, metric, target, text, helmet, jacket, vest, trousers, gloves, accent, starter=False):
    return {
        "id": lid, "code": code, "name": name, "price": price, "starter": starter,
        "unlock": {"metric": metric, "target": target, "text": text},
        "colors": {
            "helmet": helmet, "jacket": jacket, "vest": vest,
            "trousers": trousers, "gloves": gloves, "accent": accent,
        },
    }


# light/dark: the two camo colours (light patches, dark ground). Pattern ids equal the list order.
CAMOS = [
    _c(8001, "CAM01", "Urban Slate", 150, "level", 4, "Reach SGT", "#6B7380", "#2E343E"),
    _c(8002, "CAM02", "Desert Dust", 150, "kills", 50, "50 kills", "#C2A878", "#8A6E48"),
    _c(8003, "CAM03", "Arctic White", 200, "level", 10, "Reach SFC1", "#DCE3EA", "#A9B4C0"),
    _c(8004, "CAM04", "Jungle Green", 200, "kills", 150, "150 kills", "#5E7A4A", "#2C3D28"),
    _c(8005, "CAM05", "Signal Orange", 250, "wins", 5, "5 wins", "#E8721C", "#23272E"),
    _c(8006, "CAM06", "Blackout", 250, "headshots", 25, "25 headshots", "#32363D", "#0E1013"),
]

LOOKS = [
    _l(8101, "LOOK01", "Frontborne Night", 0, "", 0, "Starter",
       "#2B3038", "#39424E", "#232830", "#2E3640", "#1D2127", "#F47920", starter=True),
    _l(8102, "LOOK02", "Ranger Olive", 200, "level", 4, "Reach SGT",
       "#4A5236", "#65704A", "#3F4630", "#525C3E", "#2F3426", "#D9A441"),
    _l(8103, "LOOK03", "Desert Recon", 200, "kills", 100, "100 kills",
       "#B49E76", "#C9B48C", "#8C7A58", "#B29C74", "#6E5E44", "#E07A2A"),
    _l(8104, "LOOK04", "Naval Slate", 250, "wins", 3, "3 wins",
       "#34495E", "#4A6076", "#263646", "#3C5064", "#1F2B38", "#6FB7E8"),
    _l(8105, "LOOK05", "Arctic Ops", 300, "level", 10, "Reach SFC1",
       "#C9D2DA", "#DDE4EA", "#8E9AA6", "#B8C2CC", "#5E6A76", "#3C8FD6"),
    _l(8106, "LOOK06", "Crimson Guard", 300, "wins", 10, "10 wins",
       "#3A2B2B", "#5A2E2E", "#2B1F1F", "#3F2A2A", "#1E1616", "#E0483A"),
    # Soldier look v3 (patches 2180-2219): full body models in force_900.sff (game/docs/SOLDIERS.md).
    # No play condition: they are bought with coins in the shop like any other item.
    _l(8107, "LOOK07", "Standard V3", 900, "", 0, "Buy in shop",
       "#7A8260", "#BCAA82", "#5E6648", "#6A7648", "#463E32", "#9E9A78"),
    _l(8108, "LOOK08", "Recon V3", 1000, "", 0, "Buy in shop",
       "#BEAE86", "#828656", "#9A8862", "#726A4A", "#68583E", "#CEBC94"),
    _l(8109, "LOOK09", "Heavy V3", 1500, "", 0, "Buy in shop",
       "#5E6650", "#444C38", "#363A30", "#626A52", "#2E2E2C", "#4A585E"),
    _l(8110, "LOOK10", "Urban V3", 1200, "", 0, "Buy in shop",
       "#485060", "#28303E", "#242832", "#1E2028", "#22242A", "#8294AC"),
]

CAMO_BY_CODE = {c["code"]: c for c in CAMOS}
CAMO_BY_ID = {c["id"]: c for c in CAMOS}
LOOK_BY_CODE = {l["code"]: l for l in LOOKS}
LOOK_BY_ID = {l["id"]: l for l in LOOKS}
STARTER_LOOK = "LOOK01"
LOOK_KEYS = ("helmet", "jacket", "vest", "trousers", "gloves", "accent")


def camo_by_key(key):
    """A camo by code ("CAM01", any case) or numeric id (8001)."""
    text = str(key if key is not None else "").strip()
    if not text:
        return None
    if text.isdigit():
        return CAMO_BY_ID.get(int(text))
    return CAMO_BY_CODE.get(text.upper()) or CAMO_BY_CODE.get(text)


def look_by_key(key):
    """An operator look by code ("LOOK01", any case) or numeric id (8101)."""
    text = str(key if key is not None else "").strip()
    if not text:
        return None
    if text.isdigit():
        return LOOK_BY_ID.get(int(text))
    return LOOK_BY_CODE.get(text.upper()) or LOOK_BY_CODE.get(text)


def metric_value(acc, metric):
    """The account's value for an unlock metric: rank index (level), kills, wins, headshots, matches."""
    if not metric:
        return 0
    try:
        if metric == "level":
            import progression
            return progression.xp_level(acc.get("xp", 0))
        stats = acc.get("stats") if isinstance(acc.get("stats"), dict) else {}
        return max(0, int(stats.get(metric, 0) or 0))
    except (TypeError, ValueError):
        return 0


def unlock_met(acc, item):
    """Whether the account has met this cosmetic's play condition."""
    unlock = item.get("unlock") or {}
    metric = str(unlock.get("metric", "") or "")
    target = int(unlock.get("target", 0) or 0)
    if not metric or target <= 0:
        # No play condition: only the starter look is free. The soldier look v3 looks
        # (LOOK07..LOOK10) have no play condition and are bought with coins in the shop.
        return bool(item.get("starter"))
    return metric_value(acc, metric) >= target


def unlock_payload(acc, item):
    unlock = item.get("unlock") or {}
    return {
        "metric": str(unlock.get("metric", "") or ""),
        "target": int(unlock.get("target", 0) or 0),
        "text": str(unlock.get("text", "") or ""),
        "met": unlock_met(acc, item),
    }
