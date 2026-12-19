"""Registry of the six Frontborne weapon remakes: metadata, triangle budget and build_gun(id).

The geometry of each gun lives in its own module (gun_ak74.py, gun_m4a1.py, gun_mp5.py, gun_awp.py,
gun_m870.py, gun_glock23.py); the shared helpers are in remake_parts.py and remake_lib.py.

Each builder returns (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm).  Units are millimetres at
2.33 mm per native game unit, so every gun keeps its real-world length in the game (0.233 cm per
unit): AK-74 943 mm, M4A1 841 mm, MP5 680 mm, AWP 1170 mm, M870 978 mm, Glock 23 186 mm.

Axes: X forward along the barrel (muzzle at +X), Y up, Z right of the shooter.  Bore axis is
y = 0, z = 0 in the middle of the gun.  `sight_y` is the height of the iron-sight line above the
bore; front and rear sights are both built around it and the first-person preview camera sits on
it, so the sight line is at screen centre.
"""
from __future__ import annotations

from gun_ak74 import AK74_SIGHT_Y, build_ak74
from gun_awp import AWP_SIGHT_Y, build_awp
from gun_glock23 import GLOCK23_SIGHT_Y, build_glock23
from gun_m4a1 import M4A1_SIGHT_Y, build_m4a1
from gun_m870 import M870_SIGHT_Y, build_m870
from gun_mp5 import MP5_SIGHT_Y, build_mp5


# registry
# ════════════════════════════════════════════════════════════════════════════════
# registry
# ════════════════════════════════════════════════════════════════════════════════
def _parts(*names):
    return list(names)


GUNS = [
    dict(id="ak74", code="A013", name="AK-74", folder_id="ak74", builder=build_ak74, sight_y=AK74_SIGHT_Y,
         length_mm=943.0, parts=_parts("body", "rail", "barrel", "handguard", "stock", "grip", "trigger", "magazine", "bolt", "sights"),
         accent=(214, 132, 48),
         atlas=dict(title="AK-74", maker="5.45X39 - FRONTBORNE REMAKE", serial="SER FB-2300-AK74", calibre="5.45X39",
                    poly=(62, 50, 56), steel=(78, 82, 90), dark=(22, 24, 28), wood=(150, 92, 46), wood_dark=(80, 44, 22),
                    accent=(206, 122, 44), wear=1.0)),
    dict(id="m4a1", code="A006", name="M4A1", folder_id="m4a1", builder=build_m4a1, sight_y=M4A1_SIGHT_Y,
         length_mm=841.0, parts=_parts("body", "rail", "handguard", "barrel", "stock", "grip", "trigger", "magazine", "bolt", "sights"),
         accent=(212, 132, 48),
         atlas=dict(title="M4A1", maker="5.56X45 - FRONTBORNE REMAKE", serial="SER FB-2300-M4A1", calibre="5.56X45",
                    poly=(52, 55, 62), steel=(74, 78, 86), dark=(20, 22, 26), accent=(214, 132, 48), wear=1.0,
                    bands=("POLY", "STEEL", "DARK", "ACCENT"))),
    dict(id="mp5", code="A004", name="MP5", folder_id="mp5", builder=build_mp5, sight_y=MP5_SIGHT_Y,
         length_mm=680.0, parts=_parts("body", "rail", "barrel", "handguard", "stock", "grip", "trigger", "magazine", "bolt", "sights"),
         accent=(212, 132, 48),
         atlas=dict(title="MP5", maker="9X19 - FRONTBORNE REMAKE", serial="SER FB-2300-MP5", calibre="9X19",
                    poly=(48, 51, 58), steel=(72, 76, 84), dark=(20, 22, 26), accent=(214, 132, 48), wear=1.0,
                    bands=("POLY", "STEEL", "DARK", "ACCENT"))),
    dict(id="awp", code="B301", name="AWP", folder_id="awp", builder=build_awp, sight_y=AWP_SIGHT_Y,
         length_mm=1170.0, parts=_parts("body", "rail", "barrel", "handguard", "stock", "grip", "trigger", "magazine", "bolt", "sights"),
         accent=(150, 160, 92),
         atlas=dict(title="AWP", maker=".308 WIN - FRONTBORNE REMAKE", serial="SER FB-2300-AWP1", calibre=".308WIN",
                    poly=(84, 92, 60), poly_wear=(140, 146, 112), steel=(76, 80, 88), dark=(20, 22, 26),
                    accent=(150, 160, 92), wear=1.0, bands=("POLY", "STEEL", "DARK", "ACCENT"))),
    dict(id="m870", code="A022", name="Remington M870", folder_id="m870", builder=build_m870, sight_y=M870_SIGHT_Y,
         length_mm=978.0, parts=_parts("body", "rail", "barrel", "magazine", "handguard", "stock", "trigger", "bolt", "sights"),
         accent=(212, 132, 48),
         atlas=dict(title="M870", maker="12GA - FRONTBORNE REMAKE", serial="SER FB-2300-M870", calibre="12GA",
                    poly=(54, 54, 58), steel=(78, 82, 90), dark=(22, 24, 28), wood=(142, 86, 44), wood_dark=(76, 40, 20),
                    accent=(214, 132, 48), wear=1.0, bands=("POLY", "STEEL", "DARK", "WOOD", "ACCENT"))),
    dict(id="glock23", code="A002", name="Glock 23", folder_id="glock23", builder=build_glock23, sight_y=GLOCK23_SIGHT_Y,
         length_mm=186.0, parts=_parts("body", "rail", "barrel", "grip", "trigger", "magazine", "bolt", "sights"),
         accent=(214, 132, 48),
         atlas=dict(title="GLOCK 23", maker=".40 S&W - FRONTBORNE REMAKE", serial="SER FB-2300-G23", calibre=".40S&W",
                    poly=(44, 46, 52), steel=(96, 100, 108), dark=(20, 22, 26), accent=(214, 132, 48), wear=1.0,
                    bands=("POLY", "STEEL", "DARK", "ACCENT"))),
]
GUNS_BY_ID = {g["id"]: g for g in GUNS}

# Triangle budget per gun (the task asks for 8k-20k).
TRI_MIN, TRI_MAX = 8000, 20000


def build_gun(gid):
    """Build one remake.  Returns (meta, mb, muzzle_mm, eject_mm, sight_y_mm)."""
    meta = GUNS_BY_ID[gid]
    mb, muzzle, eject, sight_y = meta["builder"]()
    return meta, mb, muzzle, eject, sight_y
