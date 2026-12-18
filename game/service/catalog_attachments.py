"""Frontborne weapon attachments: 4 slots (optic, muzzle, underbarrel, magazine), 6 items each.

Original items made for Frontborne. Each modifier is a multiplier applied to the weapon's own
stat (see Shared/Game/Attachments.hpp, which mirrors this table): recoil (kick up and sideways),
spread (cone at rest and per shot), spread_move (moving cone), ads_speed (time into the sights:
higher is faster), zoom (scope power, or ADS narrowing on an unscoped gun), mag_pct (extra
magazine rounds, rounded up, at least 1), reload (reload time), sound (firing cue variant) and
reticle (scope image override). Coin prices follow catalog.py's ladder.
"""

GUN_CLASSES = ("Rifle", "Smg", "Sniper", "MachineGun", "Shotgun", "Pistol")
ATTACH_SLOTS = ("optic", "muzzle", "underbarrel", "magazine")
SLOT_INDEX = {name: i for i, name in enumerate(ATTACH_SLOTS)}


def _a(aid, code, name, slot, classes, price, color, **mods):
    return {
        "id": aid,
        "code": code,
        "name": name,
        "slot": slot,
        "classes": list(classes),
        "price": price,
        "color": color,
        "mods": {
            "recoil": 1.0, "spread": 1.0, "spread_move": 1.0, "ads_speed": 1.0, "zoom": 1.0,
            "mag_pct": 0.0, "reload": 1.0, "sound": "", "reticle": "",
            **mods,
        },
    }


_ALL = GUN_CLASSES
_RIFLES = ("Rifle", "Smg", "MachineGun", "Shotgun", "Pistol")
_LONG = ("Rifle", "Smg", "Sniper", "MachineGun")

ATTACHMENTS = [
    # ── Optic ─────────────────────────────────────────────────────────────────
    _a(7001, "AT101", "Reflex Sight", "optic", _ALL, 120, "#E8B84A", ads_speed=1.12, spread=0.94),
    _a(7002, "AT102", "Holo Sight", "optic", _RIFLES, 180, "#62C7E8", ads_speed=0.94, spread=0.90, zoom=1.10),
    _a(7003, "AT103", "Quick Dot", "optic", ("Pistol", "Smg", "Rifle"), 140, "#8FE36A", ads_speed=1.25, spread=0.96),
    _a(7004, "AT104", "Scout Scope", "optic", ("Sniper",), 220, "#E86A5A", zoom=1.25, ads_speed=0.90, spread=0.96,
       reticle="scope_msg90dmr.tga"),
    _a(7005, "AT105", "Long-Range Scope", "optic", ("Sniper",), 280, "#C88AFF", zoom=1.5, ads_speed=0.80, spread=0.94,
       reticle="scope_m200.tga"),
    _a(7006, "AT106", "Canted Rail", "optic", _ALL, 110, "#F0D070", ads_speed=1.08, spread=0.92, zoom=1.05),
    # ── Muzzle ────────────────────────────────────────────────────────────────
    _a(7011, "AT201", "Compensator", "muzzle", _ALL, 160, "#E8B84A", recoil=0.85, spread=0.96, sound="sharp"),
    _a(7012, "AT202", "Muzzle Brake", "muzzle", _LONG, 140, "#E07A4A", recoil=0.80, spread=1.06, sound="sharp"),
    _a(7013, "AT203", "Flash Hider", "muzzle", _ALL, 100, "#7A8FA8", recoil=0.93, spread=0.97, sound="muted"),
    _a(7014, "AT204", "Suppressor", "muzzle", ("Rifle", "Smg", "Sniper", "Pistol"), 240, "#4A6A58", recoil=0.90, spread=0.95,
       sound="suppressed"),
    _a(7015, "AT205", "Heavy Barrel", "muzzle", ("Rifle", "Sniper", "MachineGun"), 170, "#B86A3A", recoil=1.12, spread=0.85,
       sound="heavy"),
    _a(7016, "AT206", "Breacher Choke", "muzzle", ("Shotgun",), 130, "#A85A4A", spread=0.84, recoil=1.10, sound="heavy"),
    # ── Underbarrel ───────────────────────────────────────────────────────────
    _a(7021, "AT301", "Vertical Grip", "underbarrel", _ALL, 120, "#8FA36A", recoil=0.88, spread_move=0.90),
    _a(7022, "AT302", "Angled Grip", "underbarrel", _ALL, 130, "#62C7E8", ads_speed=1.15, spread=0.93),
    _a(7023, "AT303", "Stubby Grip", "underbarrel", _ALL, 110, "#E8B84A", spread=0.90, ads_speed=1.08),
    _a(7024, "AT304", "Bipod", "underbarrel", ("Sniper", "MachineGun"), 140, "#7A8FA8", recoil=0.84, spread=0.90, spread_move=1.12),
    _a(7025, "AT305", "Laser Sight", "underbarrel", ("Pistol", "Smg", "Rifle"), 120, "#E85A5A", spread=0.87, ads_speed=1.10),
    _a(7026, "AT306", "Foregrip Rail", "underbarrel", _ALL, 80, "#B0B0A0", recoil=0.93, spread=0.96),
    # ── Magazine ──────────────────────────────────────────────────────────────
    _a(7031, "AT401", "Extended Mag", "magazine", _ALL, 120, "#E8B84A", mag_pct=0.25, reload=1.10),
    _a(7032, "AT402", "Fast Mag", "magazine", _ALL, 130, "#62C7E8", reload=0.80),
    _a(7033, "AT403", "Drum Mag", "magazine", ("Rifle", "Smg", "MachineGun"), 220, "#A85A4A", mag_pct=0.60, reload=1.25,
       spread_move=1.05),
    _a(7034, "AT404", "Light Mag", "magazine", _ALL, 110, "#8FE36A", reload=0.88, ads_speed=1.05),
    _a(7035, "AT405", "Quickdraw Mag", "magazine", ("Pistol", "Smg", "Rifle"), 140, "#C88AFF", reload=0.82, ads_speed=1.08),
    _a(7036, "AT406", "Match Mag", "magazine", ("Sniper",), 150, "#F0D070", mag_pct=0.20, reload=1.05, spread=0.95),
]

ATTACHMENT_BY_CODE = {a["code"]: a for a in ATTACHMENTS}
ATTACHMENT_BY_ID = {a["id"]: a for a in ATTACHMENTS}


def compatible(attach, weapon):
    """Whether this attachment fits the weapon (its class is in the item's list)."""
    return weapon is not None and weapon.get("klass") in attach["classes"]
