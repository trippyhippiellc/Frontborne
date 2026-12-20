"""Registry of the six Frontborne weapon remakes: metadata, triangle budget and build_gun(id).

Each builder returns (MeshBuilder, muzzle_mm, eject_mm, sight_y_mm).  Units are millimetres at
2.33 mm per native game unit, so every gun keeps its real-world length in the game (0.233 cm per
unit): AK-74 943 mm, M4A1 841 mm, MP5 680 mm, AWP 1170 mm, M870 978 mm, Glock 23 186 mm.

Axes: X forward along the barrel (muzzle at +X), Y up, Z right of the shooter.  The bore axis is
y = 0, z = 0.  `sight_y` is the height of the iron-sight line above the bore; front and rear
sights are both built on it, and the first-person preview camera sits on it.
"""
from __future__ import annotations

from gun_ak74 import AK74_SIGHT_Y, build_ak74
from gun_awp import AWP_SIGHT_Y, build_awp
from gun_glock23 import GLOCK23_SIGHT_Y, build_glock23
from gun_m4a1 import M4A1_SIGHT_Y, build_m4a1
from gun_m870 import M870_SIGHT_Y, build_m870
from gun_mp5 import MP5_SIGHT_Y, build_mp5


def _parts(*names):
    return list(names)


ALL_LONG = ("body", "rail", "barrel", "handguard", "stock", "grip", "trigger", "magazine", "bolt", "sights")

GUNS = [
    dict(id="ak74", code="A013", name="AK-74", folder_id="ak74", builder=build_ak74, sight_y=AK74_SIGHT_Y,
         length_mm=943.0, parts=_parts(*ALL_LONG), receiver_center=(-18.0, 2.0, 0.0), fp_eye_x=-249.0,
         accent=(214, 132, 48),
         atlas=dict(title="AK-74", maker="5.45X39 - FRONTBORNE REMAKE", serial="SER FB-1800-AK74",
                    calibre="5.45X39", cal_line="CAL. 5.45X39  30 RD", selector="S  A  1",
                    selector2="SAFE  AUTO  SEMI", warning="FRONTBORNE ARMORY - READ MANUAL",
                    poly=(76, 56, 64), poly_wear=(134, 112, 120), steel=(80, 84, 92), dark=(22, 24, 28),
                    wood=(138, 80, 38), wood_dark=(62, 32, 16), rubber=(28, 28, 30), accent=(214, 132, 48),
                    wear=1.25, bands=("POLY", "STEEL", "DARK", "WOOD", "RUBBER", "ACCENT"))),
    dict(id="m4a1", code="A006", name="M4A1", folder_id="m4a1", builder=build_m4a1, sight_y=M4A1_SIGHT_Y,
         length_mm=841.0, parts=_parts(*ALL_LONG), receiver_center=(0.0, 10.0, 0.0), fp_eye_x=-386.0,
         accent=(214, 132, 48),
         atlas=dict(title="M4A1", maker="5.56X45 - FRONTBORNE REMAKE", serial="SER FB-1800-M4A1",
                    calibre="5.56X45", cal_line="CAL. 5.56X45  30 RD", selector="S  1  A",
                    selector2="SAFE  SEMI  AUTO", warning="FRONTBORNE ARMORY - READ MANUAL",
                    poly=(50, 54, 61), poly_wear=(130, 134, 142), steel=(76, 81, 90), dark=(21, 23, 27),
                    wood=(120, 74, 40), wood_dark=(60, 34, 18), rubber=(26, 27, 30), accent=(214, 132, 48),
                    wear=1.20, stipple=True, bands=("POLY", "STEEL", "DARK", "RUBBER", "ACCENT"))),
    dict(id="mp5", code="A004", name="MP5", folder_id="mp5", builder=build_mp5, sight_y=MP5_SIGHT_Y,
         length_mm=680.0, parts=_parts(*ALL_LONG), receiver_center=(-18.0, 0.0, 0.0), fp_eye_x=-258.0,
         accent=(214, 132, 48),
         atlas=dict(title="MP5", maker="9X19 - FRONTBORNE REMAKE", serial="SER FB-1800-MP5",
                    calibre="9X19", cal_line="CAL. 9X19  30 RD", selector="S  E  F",
                    selector2="SAFE  SEMI  AUTO", warning="FRONTBORNE ARMORY - READ MANUAL",
                    poly=(43, 47, 54), poly_wear=(120, 126, 134), steel=(68, 73, 82), dark=(20, 22, 26),
                    wood=(120, 74, 40), wood_dark=(60, 34, 18), rubber=(25, 26, 29), accent=(214, 132, 48),
                    wear=1.15, stipple=True, bands=("POLY", "STEEL", "DARK", "RUBBER", "ACCENT"))),
    dict(id="awp", code="B301", name="AWP", folder_id="awp", builder=build_awp, sight_y=AWP_SIGHT_Y,
         length_mm=1170.0, parts=_parts(*ALL_LONG), receiver_center=(-5.0, 6.0, 0.0), fp_eye_x=-589.0,
         accent=(154, 164, 94),
         atlas=dict(title="AWP", maker=".308 WIN - FRONTBORNE REMAKE", serial="SER FB-1800-AWP1",
                    calibre=".308 WIN", cal_line="CAL. .308 WIN  5 RD", selector="S  F",
                    selector2="SAFE  FIRE   BOLT", warning="FRONTBORNE ARMORY - READ MANUAL",
                    poly=(82, 91, 60), poly_wear=(146, 152, 118), steel=(76, 81, 90), dark=(20, 22, 26),
                    wood=(120, 74, 40), wood_dark=(60, 34, 18), rubber=(27, 28, 31), glass=(28, 62, 88),
                    accent=(154, 164, 94), wear=1.15, bands=("POLY", "STEEL", "DARK", "RUBBER", "GLASS", "ACCENT"))),
    dict(id="m870", code="A022", name="Remington M870", folder_id="m870", builder=build_m870, sight_y=M870_SIGHT_Y,
         length_mm=978.0, parts=_parts("body", "rail", "barrel", "magazine", "handguard", "stock", "grip",
                                        "trigger", "bolt", "sights"), receiver_center=(-42.0, 2.0, 0.0), fp_eye_x=-464.0,
         accent=(214, 132, 48),
         atlas=dict(title="REMINGTON M870", maker="12 GAUGE - FRONTBORNE REMAKE", serial="SER FB-1800-M870",
                    calibre="12 GA", cal_line="CAL. 12 GA  6+1 RD", selector="S  F",
                    selector2="SAFE  FIRE   PUMP", warning="FRONTBORNE ARMORY - READ MANUAL",
                    poly=(53, 54, 58), poly_wear=(128, 132, 140), steel=(82, 87, 96), dark=(22, 24, 28),
                    wood=(128, 68, 32), wood_dark=(56, 28, 14), rubber=(27, 27, 30), accent=(214, 132, 48),
                    wear=1.25, bands=("POLY", "STEEL", "DARK", "WOOD", "RUBBER", "ACCENT"))),
    dict(id="glock23", code="A002", name="Glock 23", folder_id="glock23", builder=build_glock23, sight_y=GLOCK23_SIGHT_Y,
         length_mm=186.0, parts=_parts("body", "rail", "barrel", "grip", "trigger", "magazine", "bolt", "sights"),
         receiver_center=(-10.0, -2.0, 0.0), fp_eye_x=-360.0, accent=(214, 132, 48),
         atlas=dict(title="GLOCK 23", maker=".40 S&W - FRONTBORNE REMAKE", serial="SER FB-1800-G23",
                    calibre=".40 S&W", cal_line="CAL. .40 S&W  13 RD", selector="1  2",
                    selector2="FIRE   SAFE", warning="FRONTBORNE ARMORY - READ MANUAL",
                    poly=(46, 48, 55), poly_wear=(116, 120, 128), steel=(92, 97, 106), dark=(21, 23, 27),
                    wood=(120, 74, 40), wood_dark=(60, 34, 18), rubber=(26, 27, 29), accent=(214, 132, 48),
                    wear=1.10, stipple=True, bands=("POLY", "STEEL", "DARK", "RUBBER", "ACCENT"))),
]
GUNS_BY_ID = {g["id"]: g for g in GUNS}

# Triangle budget per gun (the task asks for 8k-20k).
TRI_MIN, TRI_MAX = 8000, 20000


def build_gun(gid):
    """Build one remake.  Returns (meta, mb, muzzle_mm, eject_mm, sight_y_mm)."""
    meta = GUNS_BY_ID[gid]
    mb, muzzle, eject, sight_y = meta["builder"]()
    return meta, mb, muzzle, eject, sight_y
